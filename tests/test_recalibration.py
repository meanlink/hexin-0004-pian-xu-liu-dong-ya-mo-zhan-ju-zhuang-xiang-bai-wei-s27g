"""复测校正业务规则的内存测试（仅用标准库，通过 -I 运行）。

运行：python3 -I tests/test_recalibration.py
"""
import sys
import types
from contextlib import contextmanager
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))


# ---------- 第三方依赖与 infra 桩 ----------
class HTTPException(Exception):
    def __init__(self, status_code, detail):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class APIRouter:
    def __init__(self, *a, **k):
        pass

    def _route(self, *a, **k):
        def deco(fn):
            return fn
        return deco

    get = post = include_router = _route


def Depends(*a, **k):
    return None


def access(*roles):
    def deco(fn):
        return fn
    return deco


def Field(*a, **k):
    return None


class BaseModel:
    def __init__(self, **data):
        for key, value in data.items():
            setattr(self, key, value)

    def model_dump(self, exclude=()):
        return {k: v for k, v in self.__dict__.items() if k not in exclude}


fastapi = types.ModuleType("fastapi")
fastapi.APIRouter = APIRouter
fastapi.Depends = Depends
fastapi.HTTPException = HTTPException
pydantic = types.ModuleType("pydantic")
pydantic.BaseModel = BaseModel
pydantic.Field = Field
sys.modules.update({"fastapi": fastapi, "pydantic": pydantic})

infra = types.ModuleType("infra")
infra_auth = types.ModuleType("infra.auth")
infra_auth.access = access
infra_db = types.ModuleType("infra.db")
infra_queue = types.ModuleType("infra.queue")
infra_queue.enqueue = lambda kind, payload: "job-1"
sys.modules.update({"infra": infra, "infra.auth": infra_auth,
                    "infra.db": infra_db, "infra.queue": infra_queue})


# ---------- 内存假库 ----------
class FakeDB:
    def __init__(self):
        self.tables = {name: {} for name in
                       ("teaching_casts", "foam_slots", "fill_seals",
                        "remeasure_batches", "remeasure_readings")}

    def one(self, sql, params=()):
        p = params
        if "FROM teaching_casts WHERE code=%s" in sql:
            return self.tables["teaching_casts"].get(p[0])
        if "FROM foam_slots WHERE code=%s" in sql:
            return self.tables["foam_slots"].get(p[0])
        if "FROM fill_seals WHERE code=%s" in sql:
            return self.tables["fill_seals"].get(p[0])
        if "fill_seals WHERE cast_code=%s FOR UPDATE" in sql:
            return next((r for r in self.tables["fill_seals"].values()
                         if r["cast_code"] == p[0]), None)
        if "fill_seals WHERE slot_code=%s" in sql:
            exclude = p[1] if len(p) > 1 else None
            return next((r for r in self.tables["fill_seals"].values()
                         if r["slot_code"] == p[0] and r["code"] != exclude
                         and r["state"] != "released"), None)
        if "remeasure_batches WHERE code=%s" in sql:
            return self.tables["remeasure_batches"].get(p[0])
        if "batch_code=%s AND cast_code=%s AND superseded=0 FOR UPDATE" in sql:
            return next((r for r in self.tables["remeasure_readings"].values()
                         if r["batch_code"] == p[0] and r["cast_code"] == p[1]
                         and r["superseded"] == 0), None)
        if "COUNT(*) AS n FROM remeasure_batches" in sql:
            return {"n": len(self.tables["remeasure_batches"])}
        if "COUNT(*) AS n FROM remeasure_readings WHERE batch_code=%s AND superseded=0" in sql:
            return {"n": sum(1 for r in self.tables["remeasure_readings"].values()
                             if r["batch_code"] == p[0] and r["superseded"] == 0)}
        if "COUNT(*) AS n FROM remeasure_readings WHERE batch_code=%s" in sql:
            return {"n": sum(1 for r in self.tables["remeasure_readings"].values()
                             if r["batch_code"] == p[0])}
        raise AssertionError("unhandled one(): " + sql)

    def all(self, sql, params=()):
        if "teaching_casts c LEFT JOIN" in sql:
            return [dict(r) for r in self.tables["teaching_casts"].values()]
        if "FROM teaching_casts" in sql and "WHERE jaw" in sql:
            return [dict(r) for r in self.tables["teaching_casts"].values() if r["jaw"] == params[0]]
        if "FROM teaching_casts" in sql:
            return [dict(r) for r in self.tables["teaching_casts"].values()]
        if "GROUP BY b.code" in sql:
            rows = []
            for batch in self.tables["remeasure_batches"].values():
                n = sum(1 for r in self.tables["remeasure_readings"].values()
                        if r["batch_code"] == batch["code"] and r["superseded"] == 0)
                rows.append({"code": batch["code"], "state": batch["state"], "n": n})
            return rows
        if "SELECT DISTINCT cast_code, batch_code" in sql:
            return [{"cast_code": r["cast_code"], "batch_code": r["batch_code"]}
                    for r in self.tables["remeasure_readings"].values() if r["superseded"] == 0]
        if "DISTINCT b.*" in sql:
            codes = {r["batch_code"] for r in self.tables["remeasure_readings"].values()
                     if r["cast_code"] == params[0] and r["superseded"] == 0}
            return [dict(r) for r in self.tables["remeasure_batches"].values() if r["code"] in codes]
        if "remeasure_readings r" in sql and "INNER JOIN teaching_casts" in sql:
            return [dict(r) for r in self.tables["remeasure_readings"].values()
                    if r["batch_code"] == params[0] and r["superseded"] == 0]
        if "FROM remeasure_batches" in sql:
            return [dict(r) for r in self.tables["remeasure_batches"].values()]
        if "FROM fill_seals s" in sql:
            return [dict(r) for r in self.tables["fill_seals"].values()]
        raise AssertionError("unhandled all(): " + sql)

    def execute(self, sql, params=()):
        if sql.startswith("INSERT INTO"):
            table = sql.split("INSERT INTO")[1].split("(")[0].strip()
            cols = sql.split("(")[1].split(")")[0].split(", ")
            row = dict(zip(cols, params, strict=True))
            key = row.get("code") or row.get("id")
            self.tables[table][key] = row
            return 1
        if "UPDATE remeasure_batches SET state=%s" in sql:
            self.tables["remeasure_batches"][params[1]]["state"] = params[0]
            return 1
        if "UPDATE remeasure_readings SET superseded=1 WHERE id=%s" in sql:
            self.tables["remeasure_readings"][params[0]]["superseded"] = 1
            return 1
        if "UPDATE fill_seals SET state='sealed'" in sql:
            self.tables["fill_seals"][params[0]]["state"] = "sealed"
            return 1
        if "UPDATE fill_seals SET site=%s,slot_code=%s,state='staged'" in sql:
            row = self.tables["fill_seals"][params[2]]
            row["site"], row["slot_code"], row["state"] = params[0], params[1], "staged"
            return 1
        raise AssertionError("unhandled execute(): " + sql)


CURRENT = FakeDB()


@contextmanager
def fake_tx():
    yield CURRENT


infra_db.tx = fake_tx

from castfit import remeasure, seals  # noqa: E402
from castfit.recalibration import (  # noqa: E402
    blocked_cast_codes,
    effective_cast,
    guard_comparison_open,
    median_offsets)

# ---------- 断言工具 ----------
failures = []


def check(name, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}" + (f" -> {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def expect_409(name, fn, fragment):
    try:
        fn()
    except HTTPException as error:
        ok = error.status_code == 409 and fragment in error.detail
        check(name, ok, f"{error.status_code} {error.detail}")
        return error
    check(name, False, "未返回 409")
    return None


# ---------- 造数据 ----------
def cast(code, span, depth, crown, heel, mass=80.0, jaw="L"):
    CURRENT.tables["teaching_casts"][code] = {
        "code": code, "title": "示教 " + code, "jaw": jaw,
        "span_mm": span, "depth_mm": depth, "crown_mm": crown,
        "heel_mm": heel, "mass_g": mass}


def slot(code, span, depth, crown, heel, allowance=2.0, mass=110.0, jaw="L"):
    CURRENT.tables["foam_slots"][code] = {
        "code": code, "chest": "讲具箱 A", "jaw": jaw,
        "span_mm": span, "depth_mm": depth, "crown_mm": crown,
        "heel_mm": heel, "mass_g": mass, "allowance_mm": allowance}


cast("E-12", 52, 39, 18, 14)
cast("E-13", 48, 42, 17, 15, 78)
cast("E-14", 49, 37, 17, 13, 82)
cast("E-15", 49, 44, 19, 16, 87)
cast("E-16", 51, 38, 17, 11, 75)
slot("L-A1", 56, 45, 22, 19)
# 紧槽 L-A2：E-14 原始读数放得进，校正后只有弓深顶出缓冲
slot("L-A2", 53, 39.5, 23, 19)
slot("L-B1", 62, 50, 25, 22)


def reading(cast_code, span, depth, crown, heel):
    return remeasure.ReadingInput(cast_code=cast_code, span_mm=span, depth_mm=depth,
                                  crown_mm=crown, heel_mm=heel)


# 复测批次建立前先占槽（对应旧读数下已办成的待封签）
seals.fill(seals.FillPlan(cast_code="E-14", slot_code="L-A2", site="东城职校 14:30"))
seals.fill(seals.FillPlan(cast_code="E-16", slot_code="L-A1", site="北枝流动讲座 09:00"))


# ---------- 1. 中位数纯函数 ----------
samples = [
    {"cast": {"span_mm": 50, "depth_mm": 40, "crown_mm": 18, "heel_mm": 14},
     "remeasure": {"span_mm": 51.2, "depth_mm": 40.9, "crown_mm": 19.0, "heel_mm": 14.4}},
    {"cast": {"span_mm": 52, "depth_mm": 39, "crown_mm": 18, "heel_mm": 14},
     "remeasure": {"span_mm": 53.0, "depth_mm": 40.2, "crown_mm": 19.0, "heel_mm": 14.5}},
    {"cast": {"span_mm": 48, "depth_mm": 42, "crown_mm": 17, "heel_mm": 15},
     "remeasure": {"span_mm": 49.4, "depth_mm": 42.8, "crown_mm": 18.2, "heel_mm": 15.6}},
]
offsets = median_offsets(samples)
# 差值：span 1.2/1.0/1.4 中位 1.2；depth .9/1.2/.8 中位 .9；
# crown 1.0/1.0/1.2 中位 1.0；heel .4/.5/.6 中位 .5
check("四尺寸分别取差值中位数",
      offsets == {"span_mm": 1.2, "depth_mm": 0.9, "crown_mm": 1.0, "heel_mm": 0.5},
      str(offsets))

# ---------- 2. 未满三件不生效，门禁拦截比对与封箱 ----------
bcode = remeasure.create_batch(remeasure.BatchInput(reason="卡尺换档复测"))["code"]
remeasure.add_reading(bcode, reading("E-12", 53.1, 40.0, 19.0, 15.0))
out = remeasure.add_reading(bcode, reading("E-14", 54.0, 42.0, 22.0, 14.0))
check("两件时批次仍 pending", out["state"] == "pending" and out["sample_size"] == 2, str(out))
expect_409("未生效批次暂停比对", lambda: guard_comparison_open(CURRENT, "E-12"), "暂停比对和封箱")
expect_409("未生效批次暂停装填",
           lambda: seals.fill(seals.FillPlan(cast_code="E-12", slot_code="L-B1", site="场次 X")),
           "暂停比对和封箱")
expect_409("未生效批次暂停封箱", lambda: seals.close("SEAL-E-14"), "暂停比对和封箱")

# ---------- 3. 满三件生效，有效读数=原读数+中位数，净重不变 ----------
out = remeasure.add_reading(bcode, reading("E-13", 49.2, 43.1, 18.1, 16.0))
check("三件时批次自动生效", out["state"] == "effective" and out["sample_size"] == 3, str(out))
# 差值中位：span +1.2（+1.1/+5/+1.2）、depth +1.1（+1.0/+5/+1.1）、
# crown +1.1（+1.0/+5/+1.1）、heel +1.0（+1/+1/+1）
check("中位校正量逐尺寸计算",
      out["offsets"] == {"span_mm": 1.2, "depth_mm": 1.1, "crown_mm": 1.1, "heel_mm": 1.0},
      str(out["offsets"]))
guard_comparison_open(CURRENT, "E-12")  # 不再抛错
eff = effective_cast(CURRENT, CURRENT.tables["teaching_casts"]["E-12"])
check("有效读数按中位校正量修正", abs(eff["span_mm"] - 53.2) < 1e-9 and abs(eff["depth_mm"] - 40.1) < 1e-9,
      f"{eff['span_mm']}/{eff['depth_mm']}")
check("净重照旧不校正", eff["mass_g"] == 80.0)
check("校正元数据回传", eff["calibration"]["batch"] == bcode and eff["calibration"]["effective"] is True)
no_cal = effective_cast(CURRENT, CURRENT.tables["teaching_casts"]["E-15"])
check("未复测的件不套校正", no_cal["calibration"] is None and no_cal["span_mm"] == 49.0)

# ---------- 4. 生效批次拒收迟到结果 ----------
expect_409("生效批次迟到复测作废、需另开批次",
           lambda: remeasure.add_reading(bcode, reading("E-12", 99.0, 99.0, 30.0, 30.0)),
           "已生效")

# ---------- 5. 新批次补录：旧读数 superseded 并重算，旧批次对覆盖件失效 ----------
b2 = remeasure.create_batch(remeasure.BatchInput(reason="二次换档复测"))["code"]
remeasure.add_reading(b2, reading("E-12", 52.4, 39.5, 18.4, 14.4))
remeasure.add_reading(b2, reading("E-13", 48.4, 42.4, 17.4, 15.4))
sup = remeasure.add_reading(b2, reading("E-12", 52.6, 39.6, 18.6, 14.6))
check("补录同件复测返回作废的旧读数 id", sup["superseded"] is not None, str(sup))
old = next(r for r in CURRENT.tables["remeasure_readings"].values()
           if r["batch_code"] == b2 and r["cast_code"] == "E-12" and r["superseded"] == 1)
check("旧复测读数留痕作废", old is not None and old["superseded"] == 1)
active = [r for r in CURRENT.tables["remeasure_readings"].values()
          if r["batch_code"] == b2 and r["cast_code"] == "E-12" and r["superseded"] == 0]
check("同批同件只保留一条有效读数", len(active) == 1 and active[0]["span_mm"] == 52.6)
check("补录后样本不足回退 pending", sup["state"] == "pending", str(sup))
check("批量门禁只挂住待生效批次的件",
      blocked_cast_codes(CURRENT) == {"E-12", "E-13"}, str(blocked_cast_codes(CURRENT)))
eff12 = effective_cast(CURRENT, CURRENT.tables["teaching_casts"]["E-12"])
check("新批次待生效期间不套校正、标注待生效",
      eff12["span_mm"] == 52.0 and eff12["calibration"]["batch"] == b2
      and eff12["calibration"]["effective"] is False)
eff14 = effective_cast(CURRENT, CURRENT.tables["teaching_casts"]["E-14"])
check("仅属旧批次的件继续沿用已生效校正",
      eff14["calibration"]["batch"] == bcode and abs(eff14["depth_mm"] - 38.1) < 1e-9)

# ---------- 6. 待封签新读数重验：卡住的尺寸可定位，仍占原槽，换槽后可封 ----------
seal_code = "SEAL-E-14"
# E-14 校正后弓深 38.1，L-A2 上限 39.5-2=37.5，弓深卡住；其余三道仍合格
err = expect_409("余量不足禁止封箱且仍占原槽", lambda: seals.close(seal_code), "换到合适托槽后才可封箱")
check("报错点明卡住的尺寸是弓深", err is not None and "弓深" in err.detail and "弓宽" not in err.detail,
      err.detail if err else "")
check("卡住期间仍占原槽不释放",
      CURRENT.tables["fill_seals"][seal_code]["slot_code"] == "L-A2"
      and CURRENT.tables["fill_seals"][seal_code]["state"] == "staged")
seals.fill(seals.FillPlan(cast_code="E-14", slot_code="L-B1", site="东城职校 14:30"))
sealed = seals.close(seal_code)
check("换到宽槽后封箱成功", sealed["state"] == "sealed" and sealed["slot_code"] == "L-B1")

# ---------- 7. 已办成的封箱照常交接，不再受理复测或改槽 ----------
expect_409("已封箱件拒绝复测",
           lambda: remeasure.add_reading(b2, reading("E-14", 50.0, 45.0, 20.0, 17.0)),
           "已封箱")
expect_409("已封箱件拒绝重新装填",
           lambda: seals.fill(seals.FillPlan(cast_code="E-14", slot_code="L-A1", site="其他场次")),
           "已封箱")
check("已封箱状态保持照常交接",
      CURRENT.tables["fill_seals"][seal_code]["state"] == "sealed")

# ---------- 8. 重验通过的待封签可正常封箱 ----------
ok_row = seals.close("SEAL-E-16")
check("重验通过的待封签正常封箱", ok_row["state"] == "sealed" and ok_row["slot_code"] == "L-A1")

print()
if failures:
    print(f"{len(failures)} 项失败：{failures}")
    raise SystemExit(1)
print("全部通过")
