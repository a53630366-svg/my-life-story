import sqlite3
import os
from flask import g, current_app


def get_db():
    """요청 범위 내에서 DB 연결을 반환한다."""
    if 'db' not in g:
        g.db = sqlite3.connect(
            current_app.config['DATABASE_PATH'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    """요청 종료 시 DB 연결을 닫는다."""
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db(app):
    """앱 시작 시 DB를 초기화한다. 테이블이 없으면 생성한다."""
    db_path = app.config['DATABASE_PATH']
    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    conn = sqlite3.connect(db_path)
    schema_path = os.path.join(os.path.dirname(__file__), '..', 'database', 'schema.sql')
    with open(schema_path, 'r', encoding='utf-8') as f:
        conn.executescript(f.read())
    conn.close()

    app.teardown_appcontext(close_db)


def query_db(query, args=(), one=False):
    """SQL 쿼리를 실행하고 결과를 반환한다."""
    db = get_db()
    cur = db.execute(query, args)
    rv = cur.fetchall()
    return (rv[0] if rv else None) if one else rv


def execute_db(query, args=()):
    """INSERT/UPDATE/DELETE를 실행하고 커밋한다."""
    db = get_db()
    cur = db.execute(query, args)
    db.commit()
    return cur
