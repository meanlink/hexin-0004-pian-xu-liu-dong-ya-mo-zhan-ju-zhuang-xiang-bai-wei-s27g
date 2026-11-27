"""卡尺换档后的复测与整批中位数校正。

业务口径：
- 同批至少三件复测后，四道尺寸分别取「复测读数 - 原读数」的中位数作为整批校正量，净重不校正。
- 补录复测时同一件的旧复测读数作废（superseded）并按当前有效读数重算校正。
- 新批次生效后，旧批次对这批复制件的校正自然失效；已封箱（sealed）的复制件不允许再复测。
- 生效批次若有效复测件掉回三件以下，回退为 pending，期间暂停比对与封箱。
- 迟到的旧结果：对已生效批次的补录一律拒收，需另开复测批次。
"""
from statistics import median

from fastapi import HTTPException

from castfit.geometry import DIMENSIONS, blockers, dimension_blocks
from castfit.stores import require

MIN_SAMPLES = 3
BATCH_PREFIX = "CAL-"


def median_offsets(samples):
    """samples: 含每件原始读数与复测读数的行；返回各尺寸的中位校正量（净重不校正）。"""
    if not samples:
        return {name: 0.0 for name in DIMENSIONS}
    return {
        name: round(median(item["remeasure"][name] - item["cast"][name] for item in samples), 4)
        for name in DIMENSIONS
    }


def _active_readings(db, batch_code):
    return db.all(
        """SELECT r.*, c.code AS cast_code FROM remeasure_readings r
           INNER JOIN teaching_casts c ON c.code=r.cast_code
           WHERE r.batch_code=%s AND r.superseded=0 ORDER BY r.cast_code""",
        (batch_code,))


def _attach_casts(db, readings):
    samples = []
    for reading in readings:
        cast = require(db, "teaching_casts", reading["cast_code"])
        samples.append({"cast": cast, "remeasure": reading})
    return samples


def batch_snapshot(db, batch_code, *, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    batch = db.one(f"SELECT * FROM remeasure_batches WHERE code=%s{suffix}", (batch_code,))
    if not batch:
        raise HTTPException(404, f"复测批次 {batch_code} 无记录")
    readings = _active_readings(db, batch_code)
    samples = _attach_casts(db, readings)
    return batch, samples, median_offsets(samples)


def calibration_index(db):
    """每个复制件当前应套用的校正（同件只取最近一次复测批次），单次扫描构建。"""
    casts = {row["code"]: row for row in db.all("SELECT * FROM teaching_casts")}
    batches = db.all("SELECT * FROM remeasure_batches ORDER BY created_at, code")
    index = {}
    for batch in batches:
        readings = _active_readings(db, batch["code"])
        samples = [{"cast": casts[reading["cast_code"]], "remeasure": reading}
                   for reading in readings if reading["cast_code"] in casts]
        entry = {"batch": batch, "offsets": median_offsets(samples),
                 "sample_size": len(samples), "effective": len(samples) >= MIN_SAMPLES}
        for sample in samples:
            index[sample["cast"]["code"]] = entry
    return index


def calibrations(db):
    """按批次汇总，供复测页展示状态、样本数和四道校正量。"""
    batches = db.all("SELECT * FROM remeasure_batches ORDER BY created_at DESC, code DESC")
    result = []
    for batch in batches:
        _, samples, offsets = batch_snapshot(db, batch["code"])
        sample_size = len(samples)
        result.append({
            "code": batch["code"],
            "reason": batch["reason"],
            "state": batch["state"],
            "sample_size": sample_size,
            "offsets": offsets,
            "casts": [item["cast"]["code"] for item in samples],
            "effective": sample_size >= MIN_SAMPLES,
        })
    return result


def effective_cast(db, cast, index=None):
    """复制件在当前校正口径下的有效读数行（净重照旧），并带校正元数据。"""
    index = calibration_index(db) if index is None else index
    row = dict(cast)
    entry = index.get(cast["code"])
    if entry is None:
        row["calibration"] = None
        return row
    batch = entry["batch"]
    row["calibration"] = {
        "batch": batch["code"],
        "state": batch["state"],
        "offsets": entry["offsets"],
        "sample_size": entry["sample_size"],
        "effective": entry["effective"],
    }
    if batch["state"] == "effective" and entry["effective"]:
        for name in DIMENSIONS:
            row[name] = round(cast[name] + entry["offsets"][name], 3)
    return row


def blocked_cast_codes(db):
    """一批查询返回所有被未生效复测批次挂住的复制件编号。"""
    counts = db.all(
        """SELECT b.code AS code, b.state AS state, COUNT(r.id) AS n
           FROM remeasure_batches b
           LEFT JOIN remeasure_readings r
             ON r.batch_code=b.code AND r.superseded=0
           GROUP BY b.code, b.state""")
    blocked_batches = {row["code"] for row in counts
                       if row["state"] == "pending" or row["n"] < MIN_SAMPLES}
    links = db.all(
        "SELECT DISTINCT cast_code, batch_code FROM remeasure_readings WHERE superseded=0")
    return {row["cast_code"] for row in links if row["batch_code"] in blocked_batches}


def pending_batches_for(db, cast_code):
    """该复制件涉及的、尚未生效（含已生效但样本掉回阈值下）的复测批次。"""
    rows = db.all(
        """SELECT DISTINCT b.* FROM remeasure_batches b
           INNER JOIN remeasure_readings r ON r.batch_code=b.code
           WHERE r.cast_code=%s AND r.superseded=0 ORDER BY b.code""",
        (cast_code,))
    blocked = []
    for batch in rows:
        sample_size = db.one(
            "SELECT COUNT(*) AS n FROM remeasure_readings WHERE batch_code=%s AND superseded=0",
            (batch["code"],))["n"]
        if batch["state"] == "pending" or sample_size < MIN_SAMPLES:
            blocked.append({"code": batch["code"], "reason": batch["reason"]})
    return blocked


def guard_comparison_open(db, cast_code, blocked=None):
    """校正生效前暂停比对与封箱。"""
    if blocked is not None:
        if cast_code in blocked:
            raise HTTPException(409, f"复制件 {cast_code} 的复测校正尚未生效，暂停比对和封箱")
        return
    pending = pending_batches_for(db, cast_code)
    if pending:
        raise HTTPException(
            409, f"复制件 {cast_code} 的复测批次 {pending[0]['code']} 校正尚未生效，暂停比对和封箱")


def revalidate_seal(db, cast, slot, *, occupied):
    """用最新有效读数重验待封签，返回逐尺寸卡点与整体拦截原因。"""
    issues = blockers(cast, slot, occupied=occupied)
    return {
        "blockers": issues,
        "dimension_blocks": dimension_blocks(cast, slot),
        "clearances": {name: round(slot[name] - cast[name], 2) for name in DIMENSIONS},
    }
