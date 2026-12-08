"""SQLite logging. Feeds Overview, Conversations and Analytics with real numbers."""
import json
import sqlite3
import threading
import time
from datetime import datetime, timedelta

from .config import DB_PATH

_lock = threading.Lock()


def _conn():
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init():
    with _lock, _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS conversations(
              id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, lang TEXT, created_at REAL NOT NULL, user_id INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS messages(
              id INTEGER PRIMARY KEY AUTOINCREMENT, conv_id INTEGER NOT NULL, role TEXT NOT NULL,
              content TEXT NOT NULL, sources TEXT, latency_ms INTEGER, error INTEGER DEFAULT 0, created_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS users(
              id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
              pw_hash TEXT NOT NULL, created_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS documents(
              user_id INTEGER NOT NULL DEFAULT 0, name TEXT NOT NULL, type TEXT, size INTEGER, status TEXT,
              chunks INTEGER DEFAULT 0, error TEXT, added_at REAL NOT NULL, PRIMARY KEY(user_id, name));
            """
        )
        # migrate databases created before per-user isolation (everything goes to user 0)
        cols = [r[1] for r in c.execute("PRAGMA table_info(conversations)")]
        if "user_id" not in cols:
            c.execute("ALTER TABLE conversations ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0")
        dcols = [r[1] for r in c.execute("PRAGMA table_info(documents)")]
        if "user_id" not in dcols:
            c.executescript("""ALTER TABLE documents RENAME TO documents_old;
              CREATE TABLE documents(user_id INTEGER NOT NULL DEFAULT 0, name TEXT NOT NULL, type TEXT, size INTEGER, status TEXT,
                chunks INTEGER DEFAULT 0, error TEXT, added_at REAL NOT NULL, PRIMARY KEY(user_id, name));
              INSERT INTO documents(user_id,name,type,size,status,chunks,error,added_at)
                SELECT 0,name,type,size,status,chunks,error,added_at FROM documents_old;
              DROP TABLE documents_old;""")


def create_conversation(title, lang, uid=0):
    with _lock, _conn() as c:
        return c.execute("INSERT INTO conversations(title,lang,created_at,user_id) VALUES(?,?,?,?)",
                         (title[:80], lang, time.time(), uid)).lastrowid


def owns_conversation(uid, conv_id):
    with _conn() as c:
        return c.execute("SELECT 1 FROM conversations WHERE id=? AND user_id=?", (conv_id, uid)).fetchone() is not None


def add_message(conv_id, role, content, sources=None, latency_ms=None, error=False):
    with _lock, _conn() as c:
        c.execute("INSERT INTO messages(conv_id,role,content,sources,latency_ms,error,created_at) VALUES(?,?,?,?,?,?,?)",
                  (conv_id, role, content, json.dumps(sources) if sources is not None else None,
                   latency_ms, 1 if error else 0, time.time()))


def history(conv_id):
    with _conn() as c:
        rows = c.execute("SELECT role,content FROM messages WHERE conv_id=? AND error=0 ORDER BY id", (conv_id,)).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in rows]


def _ago(ts):
    s = max(0, time.time() - ts)
    if s < 3600:
        return f"{max(1, int(s // 60))}m"
    if s < 86400:
        return f"{int(s // 3600)}h"
    return f"{int(s // 86400)}d"


def list_conversations(uid=0):
    with _conn() as c:
        rows = c.execute(
            "SELECT c.id,c.title,c.created_at,(SELECT COUNT(*) FROM messages m WHERE m.conv_id=c.id) n "
            "FROM conversations c WHERE c.user_id=? ORDER BY c.id DESC LIMIT 200", (uid,)).fetchall()
    return [{"id": r["id"], "t": {"en": r["title"], "ar": r["title"]}, "n": r["n"], "d": _ago(r["created_at"])} for r in rows]


def get_conversation(conv_id, uid=0):
    if not owns_conversation(uid, conv_id):
        return None
    with _conn() as c:
        rows = c.execute("SELECT role,content,sources FROM messages WHERE conv_id=? ORDER BY id", (conv_id,)).fetchall()
    out = []
    for r in rows:
        if r["role"] == "user":
            out.append({"r": "user", "text": r["content"]})
        else:
            out.append({"r": "ai", "text": r["content"], "sources": json.loads(r["sources"] or "[]")})
    return out


def delete_conversation(conv_id, uid=0):
    if not owns_conversation(uid, conv_id):
        return False
    with _lock, _conn() as c:
        c.execute("DELETE FROM messages WHERE conv_id=?", (conv_id,))
        c.execute("DELETE FROM conversations WHERE id=? AND user_id=?", (conv_id, uid))
    return True


# ---- documents ----
def upsert_document(uid, name, typ, size, status, chunks=0, error=None):
    with _lock, _conn() as c:
        c.execute("INSERT INTO documents(user_id,name,type,size,status,chunks,error,added_at) VALUES(?,?,?,?,?,?,?,?) "
                  "ON CONFLICT(user_id,name) DO UPDATE SET type=?,size=?,status=?,chunks=?,error=?,added_at=?",
                  (uid, name, typ, size, status, chunks, error, time.time(), typ, size, status, chunks, error, time.time()))


def list_documents(uid=0):
    with _conn() as c:
        rows = c.execute("SELECT * FROM documents WHERE user_id=? ORDER BY added_at DESC", (uid,)).fetchall()
    def sz(b):
        return f"{b/1e6:.1f} MB" if b >= 1e6 else f"{max(1, round(b/1e3))} KB"
    return [{"n": r["name"], "t": (r["type"] or "").upper(), "d": datetime.fromtimestamp(r["added_at"]).strftime("%Y-%m-%d"),
             "st": r["status"], "sz": sz(r["size"] or 0), "chunks": r["chunks"], "err": r["error"]} for r in rows]


def delete_document(uid, name):
    with _lock, _conn() as c:
        c.execute("DELETE FROM documents WHERE user_id=? AND name=?", (uid, name))


# ---- analytics ----
def stats(uid=0):
    now = datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start30 = today - timedelta(days=29)
    with _conn() as c:
        total_convs = c.execute("SELECT COUNT(*) FROM conversations WHERE user_id=?", (uid,)).fetchone()[0]
        total_msgs = c.execute("SELECT COUNT(*) FROM messages m WHERE m.role='user' AND m.conv_id IN (SELECT id FROM conversations WHERE user_id=?)", (uid,)).fetchone()[0]
        avg = c.execute("SELECT AVG(latency_ms) FROM messages m WHERE m.role='assistant' AND m.error=0 AND m.latency_ms IS NOT NULL AND m.conv_id IN (SELECT id FROM conversations WHERE user_id=?)", (uid,)).fetchone()[0]
        convs = c.execute("SELECT created_at FROM conversations WHERE created_at>=? AND user_id=?", (start30.timestamp(), uid)).fetchall()
        lat = c.execute("SELECT created_at,latency_ms FROM messages m WHERE m.role='assistant' AND m.error=0 AND m.latency_ms IS NOT NULL AND m.created_at>=? AND m.conv_id IN (SELECT id FROM conversations WHERE user_id=?)",
                        (start30.timestamp(), uid)).fetchall()
        asst = c.execute("SELECT sources,error FROM messages m WHERE m.role='assistant' AND m.conv_id IN (SELECT id FROM conversations WHERE user_id=?)", (uid,)).fetchall()
        faq = c.execute("SELECT content, COUNT(*) n FROM messages m WHERE m.role='user' AND m.conv_id IN (SELECT id FROM conversations WHERE user_id=?) GROUP BY lower(trim(content)) ORDER BY n DESC, MAX(id) DESC LIMIT 5", (uid,)).fetchall()
        docs = c.execute("SELECT COUNT(*) FROM documents WHERE user_id=?", (uid,)).fetchone()[0]

    def day_index(ts):
        return (datetime.fromtimestamp(ts).replace(hour=0, minute=0, second=0, microsecond=0) - start30).days

    daily = [0] * 30
    for r in convs:
        i = day_index(r["created_at"])
        if 0 <= i < 30:
            daily[i] += 1
    rsum, rcnt = [0.0] * 30, [0] * 30
    for r in lat:
        i = day_index(r["created_at"])
        if 0 <= i < 30:
            rsum[i] += r["latency_ms"] / 1000
            rcnt[i] += 1
    resp = [round(rsum[i] / rcnt[i], 2) if rcnt[i] else 0 for i in range(30)][-14:]
    names_en = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    names_ar = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
    weekly = []
    for k in range(6, -1, -1):
        d = today - timedelta(days=k)
        weekly.append({"en": names_en[d.weekday()], "ar": names_ar[d.weekday()], "v": daily[29 - k]})
    with_src = sum(1 for r in asst if not r["error"] and json.loads(r["sources"] or "[]"))
    no_src = sum(1 for r in asst if not r["error"] and not json.loads(r["sources"] or "[]"))
    errs = sum(1 for r in asst if r["error"])
    outcomes = [x for x in [
        {"en": "Answered with sources", "ar": "إجابات بمصادر", "v": with_src},
        {"en": "Answered without sources", "ar": "إجابات بدون مصادر", "v": no_src},
        {"en": "Errors", "ar": "أخطاء", "v": errs}] if x["v"] > 0]
    return {
        "kpi": {"convs": total_convs, "msgs": total_msgs, "avg_s": round(avg / 1000, 2) if avg else None, "docs": docs},
        "daily": daily, "weekly": weekly, "resp": resp, "topics": outcomes,
        "faq": [{"en": r["content"], "ar": r["content"], "v": r["n"]} for r in faq],
    }


# ---- user accounts (PBKDF2-SHA256, salted) ----
import hashlib
import os as _os


def _hash(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000).hex()


def create_user(name, email, pw):
    salt = _os.urandom(16)
    try:
        with _lock, _conn() as c:
            cur = c.execute("INSERT INTO users(name,email,pw_hash,created_at) VALUES(?,?,?,?)",
                            (name, email, salt.hex() + "$" + _hash(pw, salt), time.time()))
            return {"id": cur.lastrowid, "name": name, "email": email}
    except sqlite3.IntegrityError:
        return None


def check_user(email, pw):
    with _lock, _conn() as c:
        r = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not r:
        _hash(pw, b"x" * 16)
        return None
    salt, h = r["pw_hash"].split("$")
    import hmac as _h
    return {"id": r["id"], "name": r["name"], "email": r["email"]} if _h.compare_digest(_hash(pw, bytes.fromhex(salt)), h) else None


def get_user(uid):
    with _lock, _conn() as c:
        r = c.execute("SELECT id,name,email FROM users WHERE id=?", (uid,)).fetchone()
    return dict(r) if r else None
