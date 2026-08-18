# 一键导出查询结果（执行查询 + 导出结果）

自动完成：运行 SQL 查询 → 将结果导出为 CSV 或 JSON 文件。

## 使用方式

在 Claude Code / OpenCode 中触发：

```
/export 请把 employees 表中薪资大于 15000 的员工导出为 CSV
```

或手动指定 SQL 与格式：

```
/export "SELECT * FROM employees" csv
```

## 执行步骤

1. 解析用户请求中的导出格式（默认 csv；若提到 json 则用 json）。
2. 使用 `db-query-tool` CLI 在同一命令中完成"执行查询 + 导出结果"：

   ```
   uv run db-query-tool export "<SQL>" --format <csv|json> --filename 导出文件名
   ```

   - 工作目录：`backend/`
   - 数据库默认 `sqlite:///./demo.db`，如需其它连接可用 `--db` 指定。
3. 将导出文件的保存路径展示给用户，并提示文件已生成。
4. 若 SQL 非法（仅允许 SELECT）或导出失败，把后端返回的错误信息直接反馈给用户。

## 注意

- 该流程与前端界面导出按钮等价（同一后端导出模块），满足"一键执行查询并导出"的自动化要求。
- 导出文件默认保存在 `backend/data/exports/` 目录下。
