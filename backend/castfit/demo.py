from castfit.stores import CAST_COLUMNS, SEAL_COLUMNS, SLOT_COLUMNS, find, insert


def put(db, table, columns, values):
    row = dict(zip(columns, values, strict=True))
    if not find(db, table, row["code"]):
        insert(db, table, columns, row)


def seed(db):
    for row in (
        ("E-12", "左弓拥挤示教", "L", 52, 39, 18, 14, 80),
        ("E-13", "左弓旋转示教", "L", 48, 42, 17, 15, 78),
        ("E-14", "左弓间隙复现", "L", 53, 41, 21, 13, 91),
        ("E-15", "左弓基台模型", "L", 49, 44, 19, 16, 87),
        ("E-16", "左弓扭转示教", "L", 51, 38, 17, 11, 75),
        ("E-21", "右弓透明对照", "R", 57, 42, 19, 14, 88),
        ("E-22", "右弓石膏前牙", "R", 50, 37, 17, 16, 82),
        ("E-23", "右弓后牙功能", "R", 51, 45, 18, 12, 96),
        ("E-24", "右弓支座练习", "R", 48, 43, 20, 15, 89),
    ):
        put(db, "teaching_casts", CAST_COLUMNS, row)
    for row in (
        ("L-A1", "讲具箱 A", "L", 56, 45, 22, 19, 106, 2),
        ("L-A2", "讲具箱 A", "L", 54, 46, 23, 19, 116, 1.5),
        ("L-A3", "讲具箱 A", "L", 52, 45, 19, 18, 107, 2),
        ("L-B1", "补充箱 B", "L", 60, 49, 24, 21, 110, 3),
        ("R-A4", "讲具箱 A", "R", 61, 46, 23, 18, 114, 2),
        ("R-B2", "补充箱 B", "R", 58, 50, 24, 22, 117, 2),
    ):
        put(db, "foam_slots", SLOT_COLUMNS, row)
    put(db, "fill_seals", SEAL_COLUMNS,
        ("SEAL-E-21", "E-21", "R-A4", None, "sealed", "北枝流动讲座 09:00"))
    put(db, "fill_seals", SEAL_COLUMNS,
        ("SEAL-E-14", "E-14", "L-A2", None, "staged", "东城职校 14:30"))

    # 卡尺换档后复测批次：三件复测，四道尺寸各取差值中位数，整批校正（净重不变）。
    # 三件差值均为 +1.2/+1.1/+1.0/+0.5，故中位数相同；
    # E-14 校正后在 L-A2 上弓宽、冠高两道余量不足，封签页可直接看到卡点。
    put(db, "remeasure_batches", ("code", "reason", "state"),
        ("CAL-001", "卡尺换档后批量复测", "effective"))
    readings = (
        ("CAL-001-E-12-R01", "E-12", 53.2, 40.1, 19.0, 14.5),
        ("CAL-001-E-14-R01", "E-14", 54.2, 42.1, 22.0, 13.5),
        ("CAL-001-E-16-R01", "E-16", 52.2, 39.1, 18.0, 11.5),
    )
    for reading in readings:
        reading_id = reading[0]
        if not db.one("SELECT id FROM remeasure_readings WHERE id=%s", (reading_id,)):
            insert(db, "remeasure_readings",
                   ("id", "batch_code", "cast_code", "span_mm", "depth_mm",
                    "crown_mm", "heel_mm", "superseded"),
                   {**dict(zip(("id", "cast_code", "span_mm", "depth_mm", "crown_mm", "heel_mm"),
                               reading)),
                    "batch_code": "CAL-001", "superseded": 0})

    return {table: db.one(f"SELECT COUNT(*) AS n FROM {table}")["n"]
            for table in ("teaching_casts", "foam_slots", "fill_seals")}
