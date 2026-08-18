# 智能数据库查询工具（前端）

React + TypeScript + refine 5 + Ant Design + Monaco Editor。

## 运行

```bash
npm install
npm run dev     # http://127.0.0.1:5173（/api 已代理到后端 8000 端口）
```

构建产物：`npm run build`（tsc 严格模式 + vite）。

## 界面

- 左侧：数据库连接列表（可添加/切换）、表与视图元数据（可展开查看列、类型、主键）。
- 右侧：Monaco SQL 编辑器 → 运行查询 → 结果表格。
- 自然语言输入框：输入问题点"生成 SQL"（需要本地模型，如 Ollama）。
- 结果区右上角：**"是否导出为：CSV / JSON"** 按钮，一键导出并下载。

## 目录

```
src/
├── main.tsx     # 入口（Refine 根组件）
├── App.tsx      # 主界面
└── api.ts       # 后端 API 客户端（类型齐全）
```
