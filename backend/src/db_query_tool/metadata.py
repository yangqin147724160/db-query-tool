"""数据库连接解析与元数据抓取。

按 工具说明.md 的设计：
1. 用户添加 dbUrl 后连接数据库；
2. 从系统目录（information_schema / pg_views）读取表与视图信息；
3. 交给 LLM 整理成结构化 JSON；
4. 写入本地 SQLite 供后续复用（NL→SQL 时作为 context）。
"""

from __future__ import annotations

from urllib.parse import urlsplit

import psycopg2
import sqlalchemy as sa
from sqlalchemy import text

from . import nl2sql

SCHEMA_QUERY = """
SELECT table_name AS name,
       table_type,
       CASE WHEN table_type = 'VIEW' OR table_name LIKE 'sqlite_%' THEN 'view' ELSE 'table' END AS kind
FROM information_schema.tables
WHERE table_name NOT LIKE 'sqlite_%'
  AND table_schema NOT IN ('pg_catalog', 'information_schema')
ORDER BY name
"""

COLUMN_QUERY = """
SELECT table_name AS name,
       column_name AS col,
       data_type AS type,
       is_nullable = 'YES' AS nullable,
       column_default AS default,
       c.is_primary_key AS is_pk
FROM information_schema.columns c
ORDER BY table_name, ordinal_position
"""

COLUMN_QUERY_SQLITE = """
SELECT c.name AS table_name,
       p.name AS col,
       p.type AS datatype,
       (p."notnull" = 0 AND p.pk = 0) AS nullable,
       p.dflt_value AS `default`,
       p.pk > 0 AS is_pk
FROM sqlite_master c
CROSS JOIN pragma_table_info(c.name) p
WHERE c.type IN ('table', 'view')
ORDER BY c.name, p.cid
"""


def parse_db_url(db_url: str) -> tuple[str, str]:
    """解析连接串，返回 (driver, database name/ path)。

    支持 sqlite:///path 与 postgresql://user:pass@host/dbname。
    """
    scheme, _, rest = db_url.partition("://")
    if scheme == "sqlite":
        # sqlite:///./demo.db 或 sqlite:///demo.db 或绝对路径
        path = rest.lstrip("/")
        if path.startswith("./"):
            path = path[2:]
        return "sqlite", path
    if scheme in ("postgresql", "postgres"):
        parts = urlsplit(db_url)
        return "postgresql", parts.path.lstrip("/")
    raise ValueError(f"不支持的数据库类型: {scheme}")


def connect_target(db_url: str):
    """建立到目标数据库的连接，返回 DB-API 连接对象。"""
    driver, _ = parse_db_url(db_url)
    if driver == "sqlite":
        import sqlite3

        path = parse_db_url(db_url)[1]
        return sqlite3.connect(path)
    return psycopg2.connect(db_url)


def _as_rows(conn, query: str, params: dict | None = None) -> list[tuple]:
    if isinstance(conn, psycopg2.extensions.connection):
        with conn.cursor() as cur:
            cur.execute(query, params or {})
            return list(cur.fetchall())
    cur = conn.execute(query, params or ())
    return list(cur.fetchall())


def fetch_raw_metadata(db_url: str) -> list[dict]:
    """从数据库系统目录读取表/视图原始元数据（JSON 序列化安全的 dict）。"""
    driver, _ = parse_db_url(db_url)
    conn = connect_target(db_url)
    try:
        if driver == "sqlite":
            tables = _as_rows(conn, _sqlite_schema_query())
            cols = _as_rows(conn, COLUMN_QUERY_SQLITE)
        else:
            tables = _as_rows(conn, SCHEMA_QUERY)
            cols = _as_rows(conn, COLUMN_QUERY)

        tables_map: dict[str, dict] = {}
        for name, table_type, kind in tables:
            tables_map[name] = {
                "name": name,
                "kind": "view" if kind == "view" or table_type == "VIEW" else "table",
                "columns": [],
            }
        for name, col, dtype, nullable, default, is_pk in cols:
            if name not in tables_map:
                continue
            tables_map[name]["columns"].append({
                "name": col,
                "type": dtype,
                "nullable": bool(nullable),
                "default": default,
                "isPrimaryKey": bool(is_pk),
            })
        return list(tables_map.values())
    finally:
        conn.close()


def _sqlite_schema_query() -> str:
    """SQLite 中没有 information_schema，直接查 sqlite_master 表/视图清单。"""
    return (
        "SELECT name, "
        "CASE type WHEN 'view' THEN 'VIEW' ELSE 'BASE TABLE' END AS table_type, "
        "type AS kind FROM sqlite_master "
        "WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )


def get_metadata(db_url: str) -> list[dict]:
    """抓取元数据 → LLM 整理 → 返回结构化 JSON。

    若 LLM (nl2sql.LLM) 可用则用其清洗；否则原样返回（不阻塞功能）。
    """
    raw = fetch_raw_metadata(db_url)
    if nl2sql.is_llm_available():
        try:
            cleaned = nl2sql.clean_metadata(raw)
            if cleaned:
                return cleaned
        except Exception:
            pass
    return raw


def ensure_demo_db() -> None:
    """创建/初始化演示用 SQLite 数据库 demo.db（含示例表和数据）。"""
    import sqlite3
    from pathlib import Path

    driver, path = parse_db_url("sqlite:///./demo.db")
    db_file = Path(path).resolve()
    conn = sqlite3.connect(db_file)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS employees (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                department TEXT,
                salary REAL,
                hire_date TEXT
            );
            CREATE TABLE IF NOT EXISTS departments (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY,
                title TEXT,
                owner_id INTEGER,
                budget REAL
            );
            CREATE VIEW IF NOT EXISTS employee_overview AS
            SELECT e.name, e.department, e.salary, d.name AS dept_name
            FROM employees e
            LEFT JOIN departments d ON e.department = d.name;
            """
        )
        if conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO employees (name, department, salary, hire_date) VALUES (?,?,?,?)",
                [
                    ("张三", "研发", 20000, "2022-03-01"),
                    ("李四", "产品", 18000, "2021-07-15"),
                    ("王五", "研发", 22000, "2023-01-10"),
                    ("赵六", "市场", 15000, "2020-11-20"),
                    ("孙七", "产品", 17000, "2019-05-08"),
                ],
            )
            conn.executemany(
                "INSERT INTO departments (id, name) VALUES (?,?)",
                [(1, "研发"), (2, "产品"), (3, "市场")],
            )
            conn.executemany(
                "INSERT INTO projects (id, title, owner_id, budget) VALUES (?,?,?,?)",
                [(1, "AI 助手", 1, 500000), (2, "数据平台", 3, 300000), (3, "官网改版", 2, 100000)],
            )
        conn.commit()
    finally:
        conn.close()