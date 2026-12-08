import os
import sqlite3
from flask import g, current_app
import config

# open one database connection per request
def get_db():
    if "db" not in g:
        db_path = current_app.config.get("DATABASE", config.DATABASE)
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db

# close the connection when the request ends
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()

# create all tables from schema.sql
def init_db():
    db = get_db()
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, "r") as f:
        sql = f.read()
    db.executescript(sql)

# run a select query
def query(sql, params=(), one=False):
    db = get_db()
    cur = db.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    if one:
        if rows:
            return rows[0]
        return None
    return rows

# run insert, update, or delete and return the new row id
def execute(sql, params=()):
    db = get_db()
    cur = db.execute(sql, params)
    db.commit()
    last_id = cur.lastrowid
    cur.close()
    return last_id