import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dragonboat.db")

VALID_POSITIONS = ("鼓手", "舵手", "划手", "替补")
VALID_STATUSES = ("在队", "休假", "退队")
VALID_TIME_SLOTS = ("早训", "晚训")


def validate_enum(value, valid, field_name):
    if value not in valid:
        raise ValueError(f"{field_name} 必须是 {valid} 之一，当前值: {value}")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nickname TEXT NOT NULL,
            phone TEXT NOT NULL,
            position TEXT NOT NULL CHECK(position IN ('鼓手','舵手','划手','替补')),
            status TEXT NOT NULL DEFAULT '在队' CHECK(status IN ('在队','休假','退队')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS trainings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            train_date TEXT NOT NULL,
            time_slot TEXT NOT NULL CHECK(time_slot IN ('早训','晚训')),
            duration_min INTEGER NOT NULL CHECK(duration_min > 0),
            location TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id INTEGER NOT NULL,
            training_id INTEGER NOT NULL,
            checkin_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (member_id) REFERENCES members(id),
            FOREIGN KEY (training_id) REFERENCES trainings(id),
            UNIQUE(member_id, training_id)
        )
    """)
    conn.commit()
    conn.close()


def add_member(nickname, phone, position, status="在队"):
    validate_enum(position, VALID_POSITIONS, "位置")
    validate_enum(status, VALID_STATUSES, "状态")
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "INSERT INTO members (nickname, phone, position, status) VALUES (?,?,?,?)",
            (nickname, phone, position, status),
        )
        conn.commit()
        return c.lastrowid
    finally:
        conn.close()


def list_members():
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("SELECT * FROM members ORDER BY id")
        return [dict(row) for row in c.fetchall()]
    finally:
        conn.close()


def update_member(member_id, nickname, phone, position, status):
    validate_enum(position, VALID_POSITIONS, "位置")
    validate_enum(status, VALID_STATUSES, "状态")
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "UPDATE members SET nickname=?, phone=?, position=?, status=? WHERE id=?",
            (nickname, phone, position, status, member_id),
        )
        conn.commit()
        return c.rowcount
    finally:
        conn.close()


def delete_member(member_id):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("DELETE FROM members WHERE id=?", (member_id,))
        conn.commit()
        return c.rowcount
    finally:
        conn.close()


def add_training(train_date, time_slot, duration_min, location):
    validate_enum(time_slot, VALID_TIME_SLOTS, "时段")
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "INSERT INTO trainings (train_date, time_slot, duration_min, location) VALUES (?,?,?,?)",
            (train_date, time_slot, duration_min, location),
        )
        conn.commit()
        return c.lastrowid
    finally:
        conn.close()


def list_trainings(page=1, page_size=10):
    conn = get_conn()
    try:
        c = conn.cursor()
        offset = (page - 1) * page_size
        c.execute("SELECT COUNT(*) as total FROM trainings")
        total = c.fetchone()["total"]
        c.execute(
            "SELECT * FROM trainings ORDER BY train_date ASC, time_slot ASC LIMIT ? OFFSET ?",
            (page_size, offset),
        )
        rows = [dict(row) for row in c.fetchall()]
        return {"items": rows, "total": total, "page": page, "page_size": page_size,
                "total_pages": (total + page_size - 1) // page_size}
    finally:
        conn.close()


def update_training(training_id, train_date, time_slot, duration_min, location):
    validate_enum(time_slot, VALID_TIME_SLOTS, "时段")
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "UPDATE trainings SET train_date=?, time_slot=?, duration_min=?, location=? WHERE id=?",
            (train_date, time_slot, duration_min, location, training_id),
        )
        conn.commit()
        return c.rowcount
    finally:
        conn.close()


def delete_training(training_id):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("DELETE FROM attendance WHERE training_id=?", (training_id,))
        c.execute("DELETE FROM trainings WHERE id=?", (training_id,))
        conn.commit()
        return c.rowcount
    finally:
        conn.close()


def checkin(member_id, training_id):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute("BEGIN")
        try:
            c.execute("SELECT status FROM members WHERE id=?", (member_id,))
            row = c.fetchone()
            if not row:
                conn.rollback()
                return {"ok": False, "msg": "队员不存在"}
            if row["status"] != "在队":
                conn.rollback()
                return {"ok": False, "msg": "只有「在队」状态的队员才能签到"}
            c.execute(
                "SELECT id FROM attendance WHERE member_id=? AND training_id=?",
                (member_id, training_id),
            )
            if c.fetchone():
                conn.rollback()
                return {"ok": False, "msg": "该队员已签到此训练，不可重复签到"}
            c.execute(
                "INSERT INTO attendance (member_id, training_id) VALUES (?,?)",
                (member_id, training_id),
            )
            conn.commit()
            return {"ok": True, "msg": "签到成功"}
        except Exception:
            conn.rollback()
            raise
    finally:
        conn.close()


def cancel_checkin(member_id, training_id):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            "DELETE FROM attendance WHERE member_id=? AND training_id=?",
            (member_id, training_id),
        )
        conn.commit()
        return c.rowcount
    finally:
        conn.close()


def get_training_attendance(training_id):
    conn = get_conn()
    try:
        c = conn.cursor()
        c.execute(
            """SELECT a.*, m.nickname, m.phone, m.position, m.status
               FROM attendance a
               JOIN members m ON a.member_id = m.id
               WHERE a.training_id=?
               ORDER BY a.checkin_at""",
            (training_id,),
        )
        return [dict(row) for row in c.fetchall()]
    finally:
        conn.close()


def member_monthly_stats(member_id, year, month):
    conn = get_conn()
    try:
        c = conn.cursor()
        date_prefix = f"{year}-{month:02d}"
        c.execute(
            "SELECT COUNT(*) as total FROM trainings WHERE train_date LIKE ?",
            (date_prefix + "%",),
        )
        total_trainings = c.fetchone()["total"]
        c.execute(
            """SELECT COUNT(*) as attended FROM attendance a
               JOIN trainings t ON a.training_id = t.id
               WHERE a.member_id=? AND t.train_date LIKE ?""",
            (member_id, date_prefix + "%"),
        )
        attended = c.fetchone()["attended"]
        if total_trainings == 0:
            return {"attended": attended, "total_trainings": total_trainings,
                    "rate": None, "msg": "暂无训练记录"}
        rate = round(attended / total_trainings, 4)
        return {"attended": attended, "total_trainings": total_trainings,
                "rate": rate, "msg": None}
    finally:
        conn.close()


def position_monthly_stats(year, month):
    conn = get_conn()
    try:
        c = conn.cursor()
        date_prefix = f"{year}-{month:02d}"
        c.execute(
            """SELECT m.position, COUNT(*) as count
               FROM attendance a
               JOIN members m ON a.member_id = m.id
               JOIN trainings t ON a.training_id = t.id
               WHERE t.train_date LIKE ?
               GROUP BY m.position
               ORDER BY m.position""",
            (date_prefix + "%",),
        )
        rows = [dict(row) for row in c.fetchall()]
        result = {}
        for pos in ("鼓手", "舵手", "划手", "替补"):
            result[pos] = 0
        for row in rows:
            result[row["position"]] = row["count"]
        return result
    finally:
        conn.close()
