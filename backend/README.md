# 智能数据库查询工具（后端）

FastAPI 后端：数据库连接管理、元数据抓取、SQL 校验与执行、自然语言生成 SQL、导出 CSV/JSON。

## 技术栈

Python 3.13 + uv + FastAPI + pydantic + sqlglot + SQLAlchemy（元数据缓存）+ sqlite。

- 所有 API 返回 JSON 一律 **camelCase**（见 `工具说明.md`）。
- 自然语言生成 SQL 不依赖 OpenAI SDK，通过 **OpenAI 兼容 HTTP 接口**调用本地模型
  （默认 Ollama），见 `src/db_query_tool/nl2sql.py` 与 `.env.example`。

## 快速开始

```bash
uv sync                # 安装依赖
uv run db-query-tool demo   # 初始化演示库 demo.db（含示例表与视图）
uv run uvicorn db_query_tool.main:app --host 127.0.0.1 --port 8000
```

启动后：
- 后端 API: http://127.0.0.1:8000/docs
- 启动时会自动注册演示连接 `sqlite:///./demo.db`

## 命令行（一键查询 + 导出）

```bash
uv run db-query-tool export "SELECT * FROM employees WHERE salary > 15000" --format csv
uv run db-query-tool export "SELECT * FROM employees" --format json --filename my_export
uv run db-query-tool query "SELECT * FROM employees"
```

导出文件保存在 `data/exports/`。

## 主要 API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/connections` | 添加数据库连接（sqlite / postgresql 均可） |
| GET | `/api/connections/{id}/metadata` | 表/视图元数据（入库缓存，可复用） |
| POST | `/api/query` | 执行 SELECT（仅 SELECT，自动 LIMIT 1000） |
| POST | `/api/nl2sql` | 自然语言 → SQL（本地模型不可用时返回 503 提示） |
| POST | `/api/export` | 导出为 csv / json（`body: {connectionId, sql, format}`） |
| GET | `/api/exports/{filename}` | 下载导出文件 |

## 目录结构

```
src/db_query_tool/
├── main.py       # FastAPI 入口
├── models.py     # pydantic 模型（camelCase 输出）
├── db.py         # 本地 SQLite：连接配置 + 元数据缓存
├── metadata.py   # 目标库连接解析 + 表/视图元数据抓取
├── query.py      # sqlglot 校验 + 查询执行
├── nl2sql.py     # 自然语言→SQL（OpenAI 兼容接口）
├── export.py     # 导出模块（CSV/JSON）
└── cli.py        # 命令行入口
```
