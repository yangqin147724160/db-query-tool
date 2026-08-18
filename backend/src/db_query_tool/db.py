"""系统自身使用的本地 SQLite 存储（连接配置 + 表/视图元数据）。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, create_engine, func
from sqlalchemy import orm
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "meta.db"
EXPORT_DIR = DATA_DIR / "exports"
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class ConnectionRecord(Base):
    __tablename__ = "connections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    db_url: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[Any] = mapped_column(DateTime, server_default=func.now())

    metadata_records: Mapped[list["MetadataRecord"]] = orm.relationship(
        back_populates="connection", cascade="all, delete-orphan"
    )


class MetadataRecord(Base):
    __tablename__ = "table_metadata"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    connection_id: Mapped[int] = mapped_column(ForeignKey("connections.id"), nullable=False, index=True)
    table_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    refreshed_at: Mapped[Any] = mapped_column(DateTime, server_default=func.now())

    connection: Mapped[ConnectionRecord] = orm.relationship(back_populates="metadata_records")


class SettingRecord(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(512), nullable=False)


DEFAULT_SETTINGS: dict[str, str] = {
    "llm_base_url": os.getenv("NL2SQL_BASE_URL", "http://localhost:11434/v1"),
    "llm_api_key": os.getenv("NL2SQL_API_KEY", "ollama"),
    "llm_model": os.getenv("NL2SQL_MODEL", "qwen2.5-coder:1.5b"),
    "llm_timeout": os.getenv("NL2SQL_TIMEOUT", "15"),
}


def get_setting(key: str) -> str:
    with SessionLocal() as session:
        rec = session.get(SettingRecord, key)
        return rec.value if rec is not None else DEFAULT_SETTINGS[key]


def set_setting(key: str, value: str) -> None:
    with SessionLocal() as session:
        rec = session.get(SettingRecord, key)
        if rec is None:
            rec = SettingRecord(key=key, value=value)
            session.add(rec)
        else:
            rec.value = value
        session.commit()


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def save_connection(name: str, db_url: str) -> ConnectionRecord:
    with SessionLocal() as session:
        rec = ConnectionRecord(name=name, db_url=db_url)
        session.add(rec)
        session.commit()
        session.refresh(rec)
        return rec


def get_connection(connection_id: int) -> ConnectionRecord | None:
    with SessionLocal() as session:
        return session.get(ConnectionRecord, connection_id)


def list_connections() -> list[ConnectionRecord]:
    with SessionLocal() as session:
        return list(session.query(ConnectionRecord).order_by(ConnectionRecord.id).all())


def delete_connection(connection_id: int) -> None:
    with SessionLocal() as session:
        rec = session.get(ConnectionRecord, connection_id)
        if rec is not None:
            session.delete(rec)
            session.commit()


def save_metadata(connection_id: int, table_json: list[dict[str, Any]]) -> MetadataRecord:
    with SessionLocal() as session:
        session.query(MetadataRecord).filter(
            MetadataRecord.connection_id == connection_id
        ).delete()
        rec = MetadataRecord(connection_id=connection_id, table_json=table_json)
        session.add(rec)
        session.commit()
        session.refresh(rec)
        return rec


def get_metadata(connection_id: int) -> list[dict[str, Any]] | None:
    with SessionLocal() as session:
        rec = (
            session.query(MetadataRecord)
            .filter(MetadataRecord.connection_id == connection_id)
            .order_by(MetadataRecord.refreshed_at.desc())
            .first()
        )
        return rec.table_json if rec is not None else None


def _close_session(session: orm.Session) -> None:
    session.close()


init_db()