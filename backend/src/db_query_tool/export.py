"""查询结果导出：CSV / JSON。

按作业要求，将“导出数据”分解为子任务：
   获取查询结果 → 格式化数据 → 创建文件
本模块只负责“格式化数据”与“创建文件”，查询结果由 query.execute_query 提供。
"""

from __future__ import annotations

import csv
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .db import EXPORT_DIR
from .query import QueryError, execute_query


class ExportError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _json_default(value: Any) -> str:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def export_query(
    db_url: str,
    sql: str,
    format: str = "csv",
    filename: str | None = None,
) -> dict[str, Any]:
    """执行查询并导出为指定格式，返回文件信息 dict。"""
    if format not in ("csv", "json"):
        raise ExportError(f"不支持的导出格式: {format}")

    columns, rows, _ = execute_query(db_url, sql)

    params: dict[str, Any] = {"row_count": len(rows), "columns": columns}
    if filename:
        # 禁止路径穿越
        safe = Path(filename).name
        params["filename"] = f"{safe}.{format}" if "." not in safe else safe
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        params["filename"] = f"export_{ts}.{format}"
    params["path"] = (EXPORT_DIR / params["filename"]).resolve()

    if format == "csv":
        _write_csv(params["path"], columns, rows)
    else:
        _write_json(params["path"], columns, rows)

    return {
        "filename": params["filename"],
        "path": str(params["path"]),
        "row_count": len(rows),
        "format": format,
    }


def _write_csv(path: Path, columns: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(columns)
        writer.writerows(rows)


def _write_json(path: Path, columns: list[str], rows: list[list]) -> None:
    records = [dict(zip(columns, row)) for row in rows]
    with path.open("w", encoding="utf-8") as fh:
        json.dump(records, fh, ensure_ascii=False, indent=2, default=_json_default)