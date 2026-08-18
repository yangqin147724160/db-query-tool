"""FastAPI 应用入口。

启动时自动初始化本地 SQLite 存储与演示数据库。
所有响应 JSON 使用 camelCase（models.AliasModel）。
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from . import db, export, metadata, query, nl2sql
from .models import (
    ConnectionCreate,
    ConnectionInfo,
    ExportRequest,
    ExportResult,
    LLMSettings,
    NLToSQLRequest,
    NLToSQLResponse,
    QueryRequest,
    QueryResult,
    TableInfo,
)

app = FastAPI(
    title="智能数据库查询工具",
    description="数据库查询 + 自然语言生成 SQL + 导出 CSV/JSON（支持导出功能）",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def to_connection_info(rec: db.ConnectionRecord) -> ConnectionInfo:
    return ConnectionInfo(
        id=rec.id,
        name=rec.name,
        db_url=rec.db_url,
        created_at=rec.created_at,
    )


@app.on_event("startup")
def _startup() -> None:
    db.init_db()
    metadata.ensure_demo_db()
    # 将 demo 连接存储到元数据库（若尚未存在）
    existing = db.list_connections()
    if not existing:
        db.save_connection("演示库 (SQLite demo.db)", "sqlite:///./demo.db")


@app.get("/api/health")
def health() -> dict[str, str]:
    llm = "up" if nl2sql.is_llm_available() else "down"
    return {"status": "ok", "llm": llm}


@app.get("/api/connections", response_model=list[ConnectionInfo])
def list_connections() -> list[ConnectionInfo]:
    return [to_connection_info(r) for r in db.list_connections()]


@app.post("/api/connections", response_model=ConnectionInfo)
def create_connection(body: ConnectionCreate) -> ConnectionInfo:
    try:
        metadata.parse_db_url(body.db_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        conn = metadata.connect_target(body.db_url)
        conn.close()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"无法连接到数据库: {exc}") from exc
    rec = db.save_connection(body.name, body.db_url)
    return to_connection_info(rec)


@app.delete("/api/connections/{connection_id}")
def remove_connection(connection_id: int) -> dict[str, str]:
    db.delete_connection(connection_id)
    return {"status": "deleted"}


@app.get("/api/connections/{connection_id}/metadata", response_model=list[TableInfo])
def get_connection_metadata(connection_id: int) -> list[TableInfo]:
    conn_rec = db.get_connection(connection_id)
    if conn_rec is None:
        raise HTTPException(status_code=404, detail="连接不存在")
    cached = db.get_metadata(connection_id)
    if cached is not None:
        return [TableInfo.model_validate(t) for t in cached]
    tables = metadata.get_metadata(conn_rec.db_url)
    db.save_metadata(connection_id, [TableInfo.model_validate(t).dict_camel() for t in tables])
    return [TableInfo.model_validate(t) for t in tables]


@app.post("/api/connections/{connection_id}/metadata/refresh", response_model=list[TableInfo])
def refresh_connection_metadata(connection_id: int) -> list[TableInfo]:
    conn_rec = db.get_connection(connection_id)
    if conn_rec is None:
        raise HTTPException(status_code=404, detail="连接不存在")
    tables = metadata.get_metadata(conn_rec.db_url)
    db.save_metadata(connection_id, [TableInfo.model_validate(t).dict_camel() for t in tables])
    return [TableInfo.model_validate(t) for t in tables]


@app.post("/api/query", response_model=QueryResult)
def run_query(body: QueryRequest) -> QueryResult:
    conn_rec = db.get_connection(body.connection_id)
    if conn_rec is None:
        raise HTTPException(status_code=404, detail="连接不存在")
    try:
        columns, rows, truncated = query.execute_query(conn_rec.db_url, body.sql)
    except query.QueryError as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"查询执行失败: {exc}") from exc
    return QueryResult(columns=columns, rows=rows, truncated=truncated, empty=len(rows) == 0)


@app.get("/api/nl2sql/settings", response_model=LLMSettings)
def get_llm_settings() -> LLMSettings:
    cfg = nl2sql.settings()
    return LLMSettings(base_url=cfg["base_url"], api_key=cfg["api_key"], model=cfg["model"], timeout=float(cfg["timeout"]))


@app.put("/api/nl2sql/settings", response_model=LLMSettings)
def update_llm_settings(body: LLMSettings) -> LLMSettings:
    db.set_setting("llm_base_url", body.base_url)
    db.set_setting("llm_api_key", body.api_key)
    db.set_setting("llm_model", body.model)
    db.set_setting("llm_timeout", str(body.timeout))
    return body


@app.post("/api/nl2sql", response_model=NLToSQLResponse)
def nl_to_sql(body: NLToSQLRequest) -> NLToSQLResponse:
    conn_rec = db.get_connection(body.connection_id)
    if conn_rec is None:
        raise HTTPException(status_code=404, detail="连接不存在")
    cached = db.get_metadata(conn_rec.id)
    if cached is None:
        cached = metadata.get_metadata(conn_rec.db_url)
        db.save_metadata(conn_rec.id, cached)
    if not nl2sql.is_llm_available():
        raise HTTPException(
            status_code=503,
            detail="本地模型不可用（未检测到 Ollama 服务）。请手写 SQL，或配置 NL2SQL_BASE_URL 后重试。",
        )
    try:
        generated = nl2sql.generate_sql(body.question, cached)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"NL→SQL 生成失败: {exc}") from exc
    if generated.startswith("--"):
        raise HTTPException(status_code=400, detail=generated)
    return NLToSQLResponse(sql=generated)


@app.post("/api/export", response_model=ExportResult)
def export_data(body: ExportRequest) -> ExportResult:
    conn_rec = db.get_connection(body.connection_id)
    if conn_rec is None:
        raise HTTPException(status_code=404, detail="连接不存在")
    try:
        info = export.export_query(conn_rec.db_url, body.sql, body.format, body.filename)
    except (query.QueryError, export.ExportError) as exc:
        raise HTTPException(status_code=400, detail=exc.message) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"导出失败: {exc}") from exc
    return ExportResult(**info)


@app.get("/api/exports/{filename}")
def download_export(filename: str) -> FileResponse:
    safe = filename.replace("/", "").replace("\\", "")
    path = export.EXPORT_DIR / safe
    if not path.exists():
        raise HTTPException(status_code=404, detail="导出文件不存在")
    return FileResponse(path, filename=safe)