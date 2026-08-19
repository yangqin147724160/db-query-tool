"""自然语言 → SQL。

按 工具说明.md：不依赖 OpenAI SDK，通过 OpenAI 兼容的 HTTP 接口调用模型
（默认本地 Ollama: http://localhost:11434/v1）。

Base URL / API Key / 模型名可在前端"模型设置"面板中配置（存入本地 SQLite，
立即生效）；未配置时回退到环境变量（NL2SQL_BASE_URL / NL2SQL_API_KEY /
NL2SQL_MODEL / NL2SQL_TIMEOUT），再回退到默认值。
"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

from . import db


def settings() -> dict[str, str]:
    """读取当前 LLM 设置：数据库（前端可配）优先，其次环境变量/默认值。"""
    return {
        "base_url": db.get_setting("llm_base_url"),
        "api_key": db.get_setting("llm_api_key"),
        "model": db.get_setting("llm_model"),
        "timeout": db.get_setting("llm_timeout"),
    }


def is_llm_available() -> bool:
    cfg = settings()
    try:
        resp = httpx.get(f"{cfg['base_url']}/models", timeout=2)
        return resp.status_code == 200
    except Exception:
        return False


def _chat(messages: list[dict[str, str]], temperature: float = 0.2) -> str:
    """调用 OpenAI 兼容 chat/completions 接口。"""
    cfg = settings()
    payload = {
        "model": cfg["model"],
        "messages": messages,
        "temperature": temperature,
    }
    resp = httpx.post(
        f"{cfg['base_url']}/chat/completions",
        json=payload,
        headers={"Authorization": f"Bearer {cfg['api_key']}"},
        timeout=float(cfg["timeout"]),
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def generate_sql(question: str, tables: list[dict[str, Any]]) -> str:
    """根据表/视图元数据 context 生成 SQL。返回纯 SQL 文本。

    传递方式（重点）：把表/视图元数据格式化成用户可读的 DDL 风格文本
    塞进 user 消息作为 context，问题另行给出，让模型“看着库结构写 SQL”。
    """
    schema_text = _format_schema(tables)
    messages = [
        {
            "role": "system",
            "content": (
                "你是数据库专家。用户会给你数据库的表/视图结构（以 CREATE TABLE/VIEW 形式）"
                "和一个自然语言问题。"
                "请只输出一条可直接执行的 SQL 语句（仅 SELECT），不要任何解释、markdown 代码块或注释。"
                "尽量使用给出的表与列；若给出的结构不足以回答，输出 '-- 无法根据现有表生成' 并附一句原因。"
            ),
        },
        {
            "role": "user",
            "content": f"数据库表/视图结构：\n{schema_text}\n\n用户问题：{question}",
        },
    ]
    answer = _chat(messages).strip()
    return _strip_code_fence(answer)


def _format_schema(tables: list[dict[str, Any]]) -> str:
    """把元数据渲染成 DDL 风格的上下文文本（模型更易理解，且比纯 JSON 省 token）。"""
    lines: list[str] = []
    for t in tables:
        name = t.get("name", "?")
        kind = t.get("kind", "table")
        lines.append(f"-- {kind}: {name}")
        lines.append(f"CREATE {kind.upper()} {name} (")
        cols = t.get("columns") or []
        col_lines = []
        for c in cols:
            cname = c.get("name", "?")
            ctype = c.get("type", "")
            parts = [f"    {cname} {ctype}"]
            if c.get("isPrimaryKey"):
                parts.append("PRIMARY KEY")
            elif c.get("nullable") is False:
                parts.append("NOT NULL")
            if c.get("default") is not None:
                parts.append(f"DEFAULT {c['default']}")
            col_lines.append(" ".join(p for p in parts if p))
        lines.append(",\n".join(col_lines) or "    -- no columns")
        lines.append(");")
    return "\n".join(lines)


def clean_metadata(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """让 LLM 清洗元数据并输出精简的结构化 JSON。"""
    messages = [
        {
            "role": "system",
            "content": (
                "你负责整理数据库元数据。输入是表/视图信息 JSON 列表。"
                "请输出同样结构的 JSON 数组（字段 name、kind、columns），"
                "columns 中保留 name、type、nullable、default、isPrimaryKey。"
                "只输出 JSON，不要任何其他文字或 markdown 代码块。"
            ),
        },
        {"role": "user", "content": json.dumps(raw, ensure_ascii=False)},
    ]
    answer = _chat(messages, temperature=0).strip()
    answer = _strip_code_fence(answer)
    try:
        cleaned = json.loads(answer)
        if isinstance(cleaned, list):
            return cleaned
    except json.JSONDecodeError:
        pass
    return raw


def _strip_code_fence(text: str) -> str:
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)
    return text.strip()


# ---------------------------------------------------------------------------
# 智能客服示例（学习用）：把"知识（如 FAQ）"从 SQLite/文件取出后格式化，
# 作为 context 传给 LLM，返回自然语言回答。复用 _chat()，不改动 NL→SQL 部分。
# ---------------------------------------------------------------------------


def format_knowledge(faq_items: list[dict[str, str]]) -> str:
    """把 FAQ/知识列表格式化成上下文文本（类似 _format_schema 的角色）。"""
    lines = []
    for i, item in enumerate(faq_items, 1):
        q = item.get("question", item.get("q", ""))
        a = item.get("answer", item.get("a", ""))
        lines.append(f"Q{i}: {q}")
        lines.append(f"A{i}: {a}")
    return "\n".join(lines)


def generate_answer(question: str, faq_items: list[dict[str, str]]) -> str:
    """智能客服：知识(FAQ) 作为 context，返回自然语言回答。"""
    knowledge_text = format_knowledge(faq_items)
    messages = [
        {
            "role": "system",
            "content": (
                "你是智能客服。用户会提供常用问题及回答（FAQ 列表）和一个顾客问题。"
                "请只依据 FAQ 列表中的信息回答，保持简洁友好；"
                "若 FAQ 中没有相关信息，请明确说'抱歉，这个问题暂时没有收录，请转人工'，不要编造。"
            ),
        },
        {
            "role": "user",
            "content": f"FAQ 列表：\n{knowledge_text}\n\n顾客问题：{question}",
        },
    ]
    answer = _chat(messages).strip()
    return _strip_code_fence(answer)