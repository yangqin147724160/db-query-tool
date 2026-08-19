"""智能客服演示脚本（学习用，不影响 NL→SQL 查询工具）。

演示"知识存储 → 取出 → 格式化 context → 发给 LLM → 返回回答"的完整链路。
三种知识存法对比见 FEATURE_EXPORT.md 第 8.6 节。
运行：uv run python examples/customer_service_demo.py "你们的退货政策是什么？"
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from db_query_tool import nl2sql

FAQ_FILE = Path(__file__).parent / "faq.json"


def load_faq_from_file() -> list[dict[str, str]]:
    """存法①：知识放在 JSON 文件里（适合固定手册/话术）。"""
    with FAQ_FILE.open(encoding="utf-8") as fh:
        return json.load(fh)


def main() -> int:
    question = " ".join(sys.argv[1:]).strip() or "你们的退货政策是什么？"

    faq = load_faq_from_file()

    print("=== 1. 知识如何存：JSON 文件（亦可导入 SQLite 的 faq 表） ===")
    print(f"已加载 {len(faq)} 条 FAQ，示例：{faq[0]['question']}")

    print("\n=== 2. format_knowledge() 把知识变成 context 文本 ===")
    print(nl2sql.format_knowledge(faq))

    print("\n=== 3. generate_answer() 走和 NL→SQL 完全相同的 _chat 通道 ===")
    answer = nl2sql.generate_answer(question, faq)
    print(f"顾客：{question}")
    print(f"客服：{answer}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())