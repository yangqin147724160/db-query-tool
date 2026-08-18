# 智能数据库查询工具（含数据导出功能）

> 作业：为"数据库查询工具"添加数据导出功能（见 `20260817/作业要求.md`）。
> 工具原始代码已丢失，本目录按 `20260817/工具说明.md` 从零重建。
> 导出功能设计文档：`20260817/FEATURE_EXPORT.md`

## 组成

| 目录/文件 | 说明 |
|---|---|
| `backend/` | Python(uv) + FastAPI 后端：连接管理、元数据、SQL 校验执行、NL→SQL、导出 |
| `frontend/` | React + refine 5 + Ant Design + Monaco 前端 |
| `.claude/commands/export.md` | Claude Code 自定义 Command：一键"查询 + 导出" |
| `FEATURE_EXPORT.md` | 数据导出功能设计文档（提交物） |

## 快速启动

```bash
# 1. 后端
cd backend
uv sync
uv run db-query-tool demo                  # 生成演示库 demo.db
uv run uvicorn db_query_tool.main:app --host 127.0.0.1 --port 8000

# 2. 前端（另开终端）
cd frontend
npm install
npm run dev                                # http://127.0.0.1:5173
```

打开 `http://127.0.0.1:5173`，左侧已自动注册"演示库"连接，可直接写 SQL 查询并导出。

## 一键导出（无需界面）

```bash
cd backend
uv run db-query-tool export "SELECT * FROM employees WHERE salary > 15000" --format csv
uv run db-query-tool export "SELECT * FROM employees" --format json
```

导出文件保存于 `backend/data/exports/`。

## 自然语言生成 SQL（可选）

默认通过本地 Ollama（`http://localhost:11434/v1`）生成 SQL。安装并启动 Ollama 后：

```bash
ollama pull qwen2.5-coder:1.5b
```

未检测到模型服务时，相关接口返回提示信息，不影响手写 SQL 与导出功能。
