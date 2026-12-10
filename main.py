"""Memora - Stage 1: customer records, interaction history, open-issue tracking.
Every query is scoped by customer_id (data isolation by design)."""
import sqlite3
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

DB = "memora.db"
app = FastAPI(title="Memora")


@contextmanager
def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS customers(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
            role TEXT NOT NULL CHECK(role IN ('customer','agent')),
            text TEXT NOT NULL, ts TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS issues(
            id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
            title TEXT NOT NULL, status TEXT DEFAULT 'open' CHECK(status IN ('open','resolved')),
            created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS ix_msg_cust ON messages(customer_id);
        CREATE INDEX IF NOT EXISTS ix_iss_cust ON issues(customer_id, status);
        """)


init_db()


class CustomerIn(BaseModel):
    name: str
    email: str


class MessageIn(BaseModel):
    role: str = "customer"
    text: str


class IssueIn(BaseModel):
    title: str


def require_customer(con, cid: int):
    if not con.execute("SELECT 1 FROM customers WHERE id=?", (cid,)).fetchone():
        raise HTTPException(404, "customer not found")


@app.post("/customers")
def create_customer(c: CustomerIn):
    with db() as con:
        try:
            cur = con.execute("INSERT INTO customers(name,email) VALUES(?,?)", (c.name, c.email))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "email already exists")
        return {"id": cur.lastrowid, **c.model_dump()}


@app.post("/customers/{cid}/messages")
def add_message(cid: int, m: MessageIn):
    with db() as con:
        require_customer(con, cid)
        con.execute("INSERT INTO messages(customer_id,role,text) VALUES(?,?,?)", (cid, m.role, m.text))
        return {"stored": True}


@app.get("/customers/{cid}/history")
def history(cid: int, limit: int = 20):
    with db() as con:
        require_customer(con, cid)
        rows = con.execute(
            "SELECT role,text,ts FROM messages WHERE customer_id=? ORDER BY id DESC LIMIT ?",
            (cid, limit)).fetchall()
        return [dict(r) for r in reversed(rows)]


@app.post("/customers/{cid}/issues")
def open_issue(cid: int, i: IssueIn):
    with db() as con:
        require_customer(con, cid)
        cur = con.execute("INSERT INTO issues(customer_id,title) VALUES(?,?)", (cid, i.title))
        return {"id": cur.lastrowid, "status": "open"}


@app.patch("/customers/{cid}/issues/{iid}/resolve")
def resolve_issue(cid: int, iid: int):
    with db() as con:
        cur = con.execute("UPDATE issues SET status='resolved' WHERE id=? AND customer_id=?", (iid, cid))
        if cur.rowcount == 0:
            raise HTTPException(404, "issue not found for this customer")
        return {"id": iid, "status": "resolved"}


@app.get("/customers/{cid}/issues")
def list_issues(cid: int, status: str = "open"):
    with db() as con:
        require_customer(con, cid)
        rows = con.execute(
            "SELECT id,title,status,created FROM issues WHERE customer_id=? AND status=?",
            (cid, status)).fetchall()
        return [dict(r) for r in rows]
