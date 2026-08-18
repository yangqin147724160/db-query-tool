"""pydantic 数据模型。

所有通过 API 返回的 JSON 一律使用 camelCase（见 工具说明.md）。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AliasModel(BaseModel):
    """输出字段使用 camelCase，同时兼容 snake_case 输入。"""

    model_config = ConfigDict(
        populate_by_name=True,
    )

    def dict_camel(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True, mode="json")


class ConnectionCreate(AliasModel):
    name: str = Field(description="连接名称（用户自定义）")
    db_url: str = Field(alias="dbUrl", description="数据库连接串，如 sqlite:///./demo.db")


class ConnectionInfo(AliasModel):
    id: int
    name: str
    db_url: str = Field(alias="dbUrl")
    created_at: datetime = Field(alias="createdAt")


class ColumnInfo(AliasModel):
    name: str
    type: str = Field(description="列类型名称")
    nullable: bool = False
    default: str | None = None
    is_primary_key: bool = Field(default=False, alias="isPrimaryKey")


class TableInfo(AliasModel):
    kind: str = Field(description="table | view")
    name: str
    columns: list[ColumnInfo] = Field(default_factory=list)


class QueryRequest(AliasModel):
    connection_id: int = Field(alias="connectionId")
    sql: str


class QueryResult(AliasModel):
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool = Field(description="是否因超出 LIMIT 被截断")
    empty: bool = False


class NLToSQLRequest(AliasModel):
    connection_id: int = Field(alias="connectionId")
    question: str


class NLToSQLResponse(AliasModel):
    sql: str


class LLMSettings(AliasModel):
    base_url: str = Field(default="http://localhost:11434/v1", alias="baseUrl")
    api_key: str = Field(default="ollama", alias="apiKey")
    model: str = Field(default="qwen2.5-coder:1.5b")
    timeout: float = Field(default=15)


class ExportRequest(AliasModel):
    connection_id: int = Field(alias="connectionId")
    sql: str
    format: str = Field(pattern="^(csv|json)$")
    filename: str | None = None


class ExportResult(AliasModel):
    filename: str
    path: str = Field(description="文件在服务器上的保存路径")
    row_count: int = Field(alias="rowCount")
    format: str


class ErrorMessage(AliasModel):
    error: str
    detail: str | None = None