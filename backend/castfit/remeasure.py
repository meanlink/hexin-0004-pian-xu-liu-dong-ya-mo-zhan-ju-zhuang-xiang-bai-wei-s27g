from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from castfit.geometry import DIMENSIONS
from castfit.recalibration import (
    BATCH_PREFIX,
    MIN_SAMPLES,
    batch_snapshot,
    calibrations,
)
from castfit.stores import insert, require
from infra.auth import access
from infra.db import tx

router = APIRouter(prefix="/recalibration")


class BatchInput(BaseModel):
    reason: str = Field(min_length=2, max_length=200)


class ReadingInput(BaseModel):
    cast_code: str = Field(pattern=r"^[A-Z][A-Z0-9-]{1,29}$")
    span_mm: float = Field(gt=0, le=200)
    depth_mm: float = Field(gt=0, le=200)
    crown_mm: float = Field(gt=0, le=100)
    heel_mm: float = Field(gt=0, le=100)


def _recompute_state(db, batch_code):
    count = db.one(
        "SELECT COUNT(*) AS n FROM remeasure_readings WHERE batch_code=%s AND superseded=0",
        (batch_code,))["n"]
    state = "effective" if count >= MIN_SAMPLES else "pending"
    db.execute(
        "UPDATE remeasure_batches SET state=%s, updated_at=CURRENT_TIMESTAMP WHERE code=%s",
        (state, batch_code))
    return state


@router.get("")
def list_batches(user=Depends(access())):
    with tx() as db:
        return calibrations(db)


@router.post("/batches", status_code=201)
def create_batch(body: BatchInput, user=Depends(access("operator", "admin"))):
    with tx() as db:
        total = db.one("SELECT COUNT(*) AS n FROM remeasure_batches")["n"]
        code = f"{BATCH_PREFIX}{total + 1:03d}"
        insert(db, "remeasure_batches", ("code", "reason", "state"),
               {"code": code, "reason": body.reason, "state": "pending"})
        return require(db, "remeasure_batches", code)


@router.post("/batches/{code}/readings", status_code=201)
def add_reading(code: str, body: ReadingInput, user=Depends(access("operator", "admin"))):
    with tx() as db:
        batch = require(db, "remeasure_batches", code, lock=True)
        if batch["state"] == "effective":
            # 已生效批次不再接收迟到结果，补录需另开批次，旧结果一律作废处理。
            raise HTTPException(409, f"复测批次 {code} 已生效，迟到的旧复测结果作废，请另开复测批次")
        cast = require(db, "teaching_casts", body.cast_code, lock=True)
        seal = db.one("SELECT * FROM fill_seals WHERE cast_code=%s FOR UPDATE",
                      (body.cast_code,))
        if seal and seal["state"] == "sealed":
            # 已经办成的封箱照常交接，不允许再复测改动其读数。
            raise HTTPException(409, f"复制件 {body.cast_code} 已封箱并照常交接，不再受理复测")

        previous = db.one(
            "SELECT id FROM remeasure_readings WHERE batch_code=%s AND cast_code=%s AND superseded=0 FOR UPDATE",
            (code, body.cast_code))
        if previous:
            # 补录复测：旧复测读数作废留痕，随后按新读数重算整批校正。
            db.execute("UPDATE remeasure_readings SET superseded=1 WHERE id=%s", (previous["id"],))
        seq = db.one(
            "SELECT COUNT(*) AS n FROM remeasure_readings WHERE batch_code=%s", (code,))["n"]
        reading_id = f"{code}-{body.cast_code}-R{seq + 1:02d}"
        insert(db, "remeasure_readings",
               ("id", "batch_code", "cast_code", *DIMENSIONS, "superseded"),
               {"id": reading_id, "batch_code": code, "cast_code": body.cast_code,
                **body.model_dump(exclude={"cast_code"}), "superseded": 0})

        state = _recompute_state(db, code)
        _, samples, offsets = batch_snapshot(db, code)
        return {"batch": code, "state": state, "sample_size": len(samples),
                "offsets": offsets, "superseded": previous["id"] if previous else None}
