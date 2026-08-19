# FEATURE_EXPORT — 数据导出功能设计文档

> 本文档说明为"智能数据库查询工具"新增的**数据导出功能**的设计思路。
> 对应作业要求：查询结果至少支持两种格式导出、一键自动化流程、自然语言触发导出。

## 1. 需求拆解：把"导出数据"分解为子任务

作业的核心练习点之一，是把"导出数据"这一复杂任务拆成可独立理解、可复用、可测试的小任务：

```
执行查询 ──> 获取查询结果 ──> 格式化数据 ──> 创建文件 ──> 告知保存位置
```

| 子任务 | 落点（代码） | 说明 |
|---|---|---|
| 获取查询结果 | `query.execute_query()` | 复用工具已有的查询模块：sqlglot 校验 + 执行 + 返回 `(columns, rows)` |
| 格式化数据 | `export._write_csv()` / `export._write_json()` | 按目标格式把二维数据序列化 |
| 创建文件 | `export.export_query()` | 生成唯一文件名（带时间戳）、写入 `data/exports/` |
| 对外接口 | `POST /api/export` | 前端按钮、Claude Code Command、CLI 都走同一入口 |

每个子任务职责单一：格式化模块**只**关心数据 → 字符串的转换，不知道数据从哪来；
文件模块**只**关心落盘路径，不知道内容格式。因此新增第三种格式（如 Excel）时，
只需增加一个格式化函数，其余不动。

## 2. 导出格式选型：CSV 与 JSON

选这两种格式的取舍：

- **CSV**：最通用的表格交换格式，可被 Excel/WPS 直接打开，适合"再加工"（透视、画图）。
  实现上用标准库 `csv` + `utf-8-sig`（BOM）编码，避免 Excel 打开中文乱码。
- **JSON**：保留结构化信息与类型（数字、布尔、嵌套），适合程序间交换 / 二次开发。
  实现上用标准库 `json`，`ensure_ascii=False` 保证中文可读，`indent=2` 便于人工查看。

两者都是 Python 标准库能力，零第三方依赖，符合"至少两种格式"的要求。

## 3. 用户交互：查询后 AI 主动询问导出格式

设计原则是"触发自然、不打断查询流程"：

- **前端界面**：查询结果表格右上角固定显示两个按钮 `CSV` / `JSON`，文案为
  "是否导出为："——即作业示例中的"AI 主动询问"，由界面直接呈现。
- **AI 助手**：查询完成后，若本次由 AI 执行，AI 会主动询问"需要把这次查询结果
  导出为 CSV 还是 JSON 文件？"，把用户回答映射到 `POST /api/export`。

## 4. 自动化流程：一键"执行查询 + 导出结果"

三种触发方式，全部复用同一导出模块（一处实现，多处触发）：

1. **前端按钮**：结果区点 CSV/JSON，一次点击完成"查询→导出→下载"。
2. **Claude Code 自定义 Command**：`.claude/commands/export.md`
   定义 `/export` 指令，AI 按命令自动执行"运行查询 + 导出结果"，无需手敲 SQL 与格式。
3. **命令行**（可脚本化/可挂到 Agent）：
   ```
   db-query-tool export "SELECT * FROM employees WHERE salary > 15000" --format csv
   ```
   一条命令完成查询与导出。

## 5. 边界与安全

- 仅允许 SELECT（复用 sqlglot 校验），导出永远只读，不产生副作用。
- 无 LIMIT 时自动加 `LIMIT 1000`，导出文件大小可控。
- 文件名做路径穿越防护（`Path(filename).name` 清洗）。

## 6. 与课程工具链的结合

| 工具 | 在本项目中的分工 |
|---|---|
| Cursor | 快速搭建查询工具主体（后端骨架、前端界面、Monaco 编辑器） |
| Claude Code | 多步骤自动化：`/export` 自定义 Command 把"执行查询→格式化→建文件"串成一步 |

结论：**导出功能设计为纯后端模块 + 一个统一 API 入口**，前端交互、AI 指令、
命令行只是三种不同"遥控器"，核心逻辑只有一份，降低了维护成本，也让三种触发方式
行为完全一致。

- 导出文件：`backend/data/exports/`，CSV 带 UTF-8 BOM，JSON 含类型与中文。

## 8. "如何把表/视图信息作为 context 传给 LLM"（工具说明的重点，设计详解）

> 工具说明.md 原话："当用户使用 LLM 来生成 sql 查询时，我们可以把系统中的表和视图的信息作为
> context 传递给 LLM，然后 LLM 会根据这些信息来生成 sql 查询。"——本工具对该句的实现如下。

### 8.1 传递内容：元数据从哪来

表/视图信息来自**数据库系统目录**（`information_schema`，SQLite 用 `sqlite_master` + `pragma_table_info`），
已缓存在本地 SQLite（`backend/data/meta.db`）。最终是一个表清单（`TableInfo`），
每张表带列名、类型、主键、可空等。

### 8.2 传递形式：JSON → DDL（生成 SQL 更准、更省 token）

最初的实现直接把元数据 JSON 塞进提示词；后改为 `nl2sql._format_schema()` 渲染成
**CREATE TABLE/VIEW 文本**。原因：模型在训练时见过大量 SQL 架构，读 DDL 比读 JSON
"读得更明白"；同样信息 DDL 更紧凑。

实际发给模型的样子：

```
-- table: departments
CREATE TABLE departments (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);
-- table: employees
CREATE TABLE employees (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    department TEXT,
    salary REAL,
    hire_date TEXT
);
-- view: employee_overview
CREATE VIEW employee_overview ( ... );
```

### 8.3 传递位置：分两段消息

```
messages = [
  { role: system, content: "你是数据库专家…只输出 SELECT…不要用不存在的表/列" },  ← 规则/角色
  { role: user,   content: "数据库表/视图结构：{DDL}\n\n用户问题：{用户问句}" },     ← 数据+任务
]
```

- **元数据放进 user**（每次不同的"数据"）而不是 system（固定"人设"），符合角色分工。
- 模型据此"看着库结构作答"：例如用户问"研发部门薪资最高的员工"，
  模型会从 DDL 中读到 `employees(department, salary)` 才生成
  `SELECT * FROM employees WHERE department='研发' ORDER BY salary DESC LIMIT 1`。

### 8.4 传递后仍有三道代码防线

模型输出只是"建议"，最终执行前必须校验：

1. `sqlglot` 解析，非 SELECT 一律拒绝；
2. 无 `LIMIT` 自动补 `LIMIT 1000`；
3. 输出剥掉 ``` 代码块/解释文字（`_strip_code_fence`）。

### 8.5 一次真实请求载荷示例（OpenAI 兼容协议）

```json
POST {base_url}/chat/completions
{
  "model": "qwen2.5-coder:1.5b",
  "temperature": 0.2,
  "messages": [
    {
      "role": "system",
      "content": "你是数据库专家。用户会给你数据库的表/视图结构（以 CREATE TABLE/VIEW 形式）和一个自然语言问题。请只输出一条可直接执行的 SQL 语句（仅 SELECT），不要任何解释、markdown 代码块或注释。尽量使用给出的表与列；若给出的结构不足以回答，输出 '-- 无法根据现有表生成' 并附一句原因。"
    },
    {
      "role": "user",
      "content": "数据库表/视图结构：\n-- table: employees\nCREATE TABLE employees (\n    id INTEGER PRIMARY KEY,\n    name TEXT NOT NULL,\n    department TEXT,\n    salary REAL,\n    hire_date TEXT\n);\n\n用户问题：研发部门薪资最高的 3 名员工"
    }
  ]
}
```

模型的 SQL 文本返回后，由 `query.py` 校验执行，再交给本工具的导出模块落成 CSV/JSON。

### 8.6 通用场景：若把"NL→SQL"换成"智能客服"，知识存在哪？

同一套"生成 SQL 的思路"稍改即为智能客服：`_format_schema()`（表结构→DDL）换成
`format_knowledge()`（FAQ/手册→文本），`generate_sql()` 换成 `generate_answer()`，
`_chat()`（真正发请求）完全复用。**知识存储方式决定"把这些东西变成上下文"的成本：**

| 存放方式 | 适合 | 取出方式 | 备注 |
|---|---|---|---|
| 内存/代码里写死 | 极少、固定 | 直接用 | 演示最快 |
| JSON/Markdown 文件 | 固定手册、话术 | 读文件 | `backend/examples/faq.json` 即演示 |
| SQLite 表（推荐正式用） | 结构化、量大 | 按需 SELECT 查询 | 可复用本项目 db.py 基建 |
| 向量库 / RAG | 大量非结构化文档 | 语义相似度检索 Top-K | 生产常用，实现较重 |

无论哪种，最终都统一成"把取出的知识**格式化成文本塞进 user 消息**"——即
`format_knowledge()` 干的事。演示脚本见 `backend/examples/customer_service_demo.py`
（配套 `faq.json`，需本地模型可用时运行）。

## 7. 验证情况

- 后端：`uv run db-query-tool demo/query/export` 全链路可用；`/api/query`、`/api/export`
  返回 camelCase JSON；非 SELECT 与语法错误返回明确 400 提示；自动 LIMIT 生效。
- 前端：`npm run build` 通过（tsc + vite）。
- 导出文件：`backend/data/exports/`，CSV 带 UTF-8 BOM，JSON 含类型与中文。
