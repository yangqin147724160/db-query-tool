"""SQL 校验与执行。

规则（见 工具说明.md）：
- 所有 SQL 必须经 sqlglot 解析，语法错误返回明确错误信息；
- 仅允许 SELECT 语句，其它语句一律拒绝；
- 若无 LIMIT 子句，自动附加 LIMIT 1000（防止全表拖垮）。
"""

from __future__ import annotations

import sqlglot
import sqlglot.expressions as exp
from sqlglot.errors import ParseError

from .metadata import connect_target, parse_db_url

DEFAULT_LIMIT = 1000


class QueryError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def validate_and_normalize(sql: str, limit: int = DEFAULT_LIMIT) -> str:
    """解析并规范化 SQL；非法语句或非 SELECT 时抛 QueryError。"""
    if not sql or not sql.strip():
        raise QueryError("SQL 不能为空")

    try:
        parsed = sqlglot.parse_one(sql)
    except ParseError as exc:
        raise QueryError(f"SQL 语法错误：{exc}") from exc

    if not isinstance(parsed, exp.Select):
        raise QueryError("仅允许 SELECT 查询语句")

    if parsed.args.get("limit") is None:
        parsed = parsed.limit(limit)

    normalized = parsed.sql(dialect="sqlite", pretty=False)
    return normalized


def execute_query(db_url: str, sql: str) -> tuple[list[str], list[list], bool]:
    """执行 SELECT 查询，返回 (列名, 数据行, 是否被截断)。"""
    normalized = validate_and_normalize(sql)
    driver, _ = parse_db_url(db_url)
    conn = connect_target(db_url)
    try:
        cur = conn.cursor()
        cur.execute(normalized)
        columns = [desc[0] for desc in cur.description] if cur.description else []
        rows = cur.fetchall()
        truncated = False
        if driver == "sqlite":
            if len(rows) > DEFAULT_LIMIT:
                truncated = True
                rows = rows[:DEFAULT_LIMIT]
        else:
            truncated = cur.rowcount is not None and cur.rowcount > DEFAULT_LIMIT
        return columns, [list(r) for r in rows], truncated
    finally:
        conn.close()