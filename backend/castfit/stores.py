from fastapi import HTTPException

from castfit.geometry import FEATURES

CAST_COLUMNS = ("code", "title", "jaw", *FEATURES)
SLOT_COLUMNS = ("code", "chest", "jaw", *FEATURES, "allowance_mm")
SEAL_COLUMNS = ("code", "cast_code", "slot_code", "previous_slot", "state", "site")


def find(db, table, code, *, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    return db.one(f"SELECT * FROM {table} WHERE code=%s{suffix}", (code,))


def require(db, table, code, *, lock=False):
    item = find(db, table, code, lock=lock)
    if not item:
        raise HTTPException(404, f"编号 {code} 无记录")
    return item


def insert(db, table, columns, row):
    slots = ", ".join("%s" for _ in columns)
    db.execute(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({slots})",
               tuple(row[name] for name in columns))


def all_casts(db):
    from castfit.recalibration import calibration_index, effective_cast
    rows = db.all("""SELECT c.*, s.state AS fill_state, s.slot_code
                     FROM teaching_casts c LEFT JOIN fill_seals s ON c.code=s.cast_code
                     ORDER BY c.code""")
    index = calibration_index(db)
    return [effective_cast(db, row, index) for row in rows]


def all_slots(db):
    return db.all("""SELECT f.*, s.cast_code AS occupied_by
                     FROM foam_slots f LEFT JOIN fill_seals s ON f.code=s.slot_code
                     ORDER BY f.chest,f.code""")


def all_seals(db):
    from castfit.recalibration import effective_cast, revalidate_seal
    rows = db.all("""SELECT s.*, c.title, f.chest FROM fill_seals s
                     INNER JOIN teaching_casts c ON s.cast_code=c.code
                     LEFT JOIN foam_slots f ON s.slot_code=f.code ORDER BY s.code""")
    result = []
    for row in rows:
        row = dict(row)
        # 只重验待封签；已经办成（sealed）的封箱照常交接，不再用新读数重验。
        if row["state"] == "staged" and row["slot_code"]:
            cast = effective_cast(db, require(db, "teaching_casts", row["cast_code"]))
            slot = require(db, "foam_slots", row["slot_code"])
            occupied = db.one(
                "SELECT cast_code FROM fill_seals WHERE slot_code=%s AND code<>%s AND state<>'released'",
                (slot["code"], row["code"]))
            row["check"] = revalidate_seal(db, cast, slot, occupied=bool(occupied))
            row["calibration"] = cast.get("calibration")
        result.append(row)
    return result
