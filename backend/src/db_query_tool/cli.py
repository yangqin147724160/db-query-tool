"""命令行入口：一键“查询 + 导出”，满足自动化流程要求。

示例：
    db-query-tool demo            初始化演示数据库 demo.db
    db-query-tool run             启动开发服务器 http://127.0.0.1:8000
    db-query-tool export "SELECT * FROM employees" --format csv
"""

from __future__ import annotations

import argparse
import json

from . import db, export, metadata, query


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="db-query-tool", description="智能数据库查询工具")
    sub = parser.add_subparsers(dest="cmd")

    p_demo = sub.add_parser("demo", help="初始化演示数据库 demo.db")
    p_demo.add_argument("--path", default="./demo.db", help="演示数据库路径")

    sub.add_parser("run", help="启动开发服务器 (uvicorn app.main:app)")

    p_export = sub.add_parser("export", help="执行查询并将结果导出为 CSV/JSON")
    p_export.add_argument("sql", help="SELECT 查询语句")
    p_export.add_argument("--format", choices=["csv", "json"], default="csv")
    p_export.add_argument("--db", default="sqlite:///./demo.db", help="目标数据库连接串")
    p_export.add_argument("--filename", default=None, help="导出文件名")

    p_query = sub.add_parser("query", help="执行查询并在终端展示结果（仅 sqlite3 语义锚定）")
    p_query.add_argument("sql", help="SELECT 查询语句")
    p_query.add_argument("--db", default="sqlite:///./demo.db")

    args = parser.parse_args(argv)

    if args.cmd == "demo":
        metadata.ensure_demo_db()
        print("[ok] 演示数据库已创建/更新")
        return 0

    if args.cmd == "run":
        import uvicorn

        uvicorn.run("db_query_tool.main:app", host="127.0.0.1", port=8000, reload=True)
        return 0

    if args.cmd == "export":
        try:
            outcome = export.export_query(args.db, args.sql, args.format, args.filename)
        except (query.QueryError, export.ExportError) as exc:
            print(f"[error] {exc.message}", file=__import__("sys").stderr)
            return 1
        print(json.dumps(outcome, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "query":
        try:
            columns, rows, _ = query.execute_query(args.db, args.sql)
        except query.QueryError as exc:
            print(f"[error] {exc.message}", file=__import__("sys").stderr)
            return 1
        for col in columns:
            print(f"{col:<20}", end="")
        print()
        for row in rows:
            for val in row:
                print(f"{str(val):<20}", end="")
            print()
        print(f"\n{len(rows)} rows")
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())