from typing import Literal

from pydantic import BaseModel, Field


DIMENSIONS = ("span_mm", "depth_mm", "crown_mm", "heel_mm")
FEATURES = (*DIMENSIONS, "mass_g")
DIMENSION_LABELS = {"span_mm": "弓宽", "depth_mm": "弓深", "crown_mm": "冠高", "heel_mm": "跟高"}


class CastInput(BaseModel):
    code: str = Field(pattern=r"^[A-Z][A-Z0-9-]{1,29}$")
    title: str = Field(min_length=2, max_length=100)
    jaw: Literal["L", "R"]
    span_mm: float = Field(gt=0, le=200)
    depth_mm: float = Field(gt=0, le=200)
    crown_mm: float = Field(gt=0, le=100)
    heel_mm: float = Field(gt=0, le=100)
    mass_g: float = Field(gt=0, le=1000)


class SlotInput(BaseModel):
    code: str = Field(pattern=r"^[A-Z][A-Z0-9-]{1,29}$")
    chest: str = Field(min_length=2, max_length=50)
    jaw: Literal["L", "R"]
    span_mm: float = Field(gt=0, le=200)
    depth_mm: float = Field(gt=0, le=200)
    crown_mm: float = Field(gt=0, le=100)
    heel_mm: float = Field(gt=0, le=100)
    mass_g: float = Field(gt=0, le=1000)
    allowance_mm: float = Field(ge=.5, le=8)


def clearances(cast, slot):
    return {name: round(slot[name] - cast[name], 2) for name in DIMENSIONS}


def dimension_blocks(cast, slot):
    """逐尺寸返回不满足缓冲要求的切面：尺寸名、名称与剩余净空。"""
    allowance = slot["allowance_mm"]
    issues = []
    for name in DIMENSIONS:
        clearance = slot[name] - cast[name]
        if clearance < allowance - 1e-9:
            issues.append({"dimension": name, "label": DIMENSION_LABELS[name],
                           "clearance": round(clearance, 2), "allowance": allowance})
    return issues


def blockers(cast, slot, *, occupied=False):
    issues = []
    if cast["jaw"] != slot["jaw"]:
        issues.append("左右牙弓不匹配")
    if occupied:
        issues.append("托槽已占用")
    if cast["mass_g"] > slot["mass_g"]:
        issues.append("复制件超过泡棉托槽的承重")
    if dimension_blocks(cast, slot):
        issues.append("切面余量低于泡棉缓冲要求")
    return issues
