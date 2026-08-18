import { useEffect, useMemo, useState } from "react";
import { Button, Layout, List, message, Modal, Space, Table, Tabs, Tag, Typography } from "antd";
import type { ExpandableConfig } from "antd/es/table/interface";
import { PlusOutlined, PlayCircleOutlined, DownloadOutlined, SyncOutlined, SettingOutlined } from "@ant-design/icons";
import Editor from "@monaco-editor/react";

import type { ColumnInfo, ConnectionInfo, ExportResult, LLMSettings, QueryResult, TableInfo } from "./api";
import {
  checkLlm,
  createConnection,
  exportDownloadUrl,
  exportQuery,
  fetchConnections,
  fetchMetadata,
  getLlmSettings,
  nlToSql,
  runQuery,
  updateLlmSettings,
} from "./api";

const { Header, Content, Sider } = Layout;
const { Text } = Typography;

const DEFAULT_SQL = "-- 输入你的 SQL 查询\nSELECT * FROM employees\n-- 若只有自然语言，可在下方输入问题再点“生成 SQL”";

function AddConnectionModal({
  open,
  onClose,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}) {
  const [msg, msgCtx] = message.useMessage();
  const [name, setName] = useState("演示库 (SQLite demo.db)");
  const [dbUrl, setDbUrl] = useState("sqlite:///./demo.db");
  const [busy, setBusy] = useState(false);

  async function submit() {
    if (!name.trim() || !dbUrl.trim()) {
      msg.warning("连接名称和连接串都不能为空");
      return;
    }
    setBusy(true);
    try {
      await createConnection(name.trim(), dbUrl.trim());
      onCreated();
      onClose();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      msg.error(detail ?? "添加连接失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {msgCtx}
      <Modal
        title="添加数据库连接"
        open={open}
        onOk={submit}
        onCancel={onClose}
        confirmLoading={busy}
        okText="连接"
        cancelText="取消"
      >
        <Space direction="vertical" style={{ width: "100%" }}>
          <Text>
            连接名称
            <input
              style={{ width: "100%", marginTop: 4 }}
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="ant-input"
            />
          </Text>
          <Text>
            数据库连接串 (如 sqlite:///./demo.db 或 postgresql://user:pass@host/db)
            <input
              style={{ width: "100%", marginTop: 4 }}
              value={dbUrl}
              onChange={(e) => setDbUrl(e.target.value)}
              className="ant-input"
            />
          </Text>
        </Space>
      </Modal>
    </>
  );
}

function LlmSettingsModal({
  open,
  onClose,
  onSaved,
}: {
  open: boolean;
  onClose: () => void;
  onSaved: (settings: LLMSettings) => void;
}) {
  const [msg, msgCtx] = message.useMessage();
  const [settings, setSettings] = useState<LLMSettings | null>(null);
  const [busy, setBusy] = useState(false);
  const [llmUp, setLlmUp] = useState<boolean | null>(null);

  useEffect(() => {
    if (!open) return;
    setBusy(true);
    void getLlmSettings()
      .then(setSettings)
      .catch(() => msg.error("加载模型设置失败"))
      .finally(() => setBusy(false));
  }, [open]);

  async function save() {
    if (!settings) return;
    setBusy(true);
    try {
      const saved = await updateLlmSettings(settings);
      setSettings(saved);
      msg.success("模型设置已保存");
      onSaved(saved);
      const health = await checkLlm();
      setLlmUp(health.llm === "up");
    } catch {
      msg.error("保存失败");
    } finally {
      setBusy(false);
    }
  }

  const field = (label: string, key: "baseUrl" | "apiKey" | "model" | "timeout") => (
    <div style={{ marginBottom: 12 }}>
      <Text>{label}</Text>
      <input
        className="ant-input"
        style={{ width: "100%", marginTop: 4 }}
        value={String(settings?.[key] ?? "")}
        onChange={(e) =>
          setSettings((s) => (s ? { ...s, [key]: key === "timeout" ? Number(e.target.value) : e.target.value } : s))
        }
        placeholder={label}
      />
    </div>
  );

  return (
    <>
      {msgCtx}
      <Modal
        title="模型设置（自然语言生成 SQL）"
        open={open}
        onOk={save}
        onCancel={onClose}
        confirmLoading={busy}
        okText="保存"
        cancelText="取消"
      >
        <Text type="secondary">
          使用 OpenAI 兼容接口。默认指向本地 Ollama；也可填入任何兼容服务（如 OpenAI、Groq、国产模型网关）的
          Base URL / API Key / 模型名。
        </Text>
        {settings ? (
          <div style={{ marginTop: 12 }}>
            {field("Base URL（接口地址）", "baseUrl")}
            {field("API Key", "apiKey")}
            {field("模型名（Model）", "model")}
            {field("超时（秒）", "timeout")}
            <Text type="secondary">
              连接检测：{llmUp === null ? "尚未检测" : llmUp ? "✅ 模型服务可用" : "❌ 无法连接，请检查地址"}
            </Text>
          </div>
        ) : (
          <Text type="secondary">加载中…</Text>
        )}
      </Modal>
    </>
  );
}

function MetadataPanel({ tables }: { tables: TableInfo[] }) {
  const columns = [
    { title: "名称", dataIndex: "name" },
    { title: "类型", dataIndex: "kind", render: (v: string) => <Tag color={v === "view" ? "blue" : "green"}>{v}</Tag> },
    { title: "列数", dataIndex: "columns", render: (c: ColumnInfo[]) => c.length },
  ];
  const expanded: ExpandableConfig<TableInfo> = {
    expandedRowRender: (t: TableInfo) => (
      <Table
        size="small"
        pagination={false}
        rowKey="name"
        dataSource={t.columns}
        columns={[
          { title: "列", dataIndex: "name" },
          { title: "类型", dataIndex: "type" },
          { title: "主键", dataIndex: "isPrimaryKey", render: (v: boolean) => (v ? "✓" : "") },
          { title: "可空", dataIndex: "nullable", render: (v: boolean) => (v ? "是" : "否") },
        ]}
      />
    ),
  };
  return (
    <Table<TableInfo>
      size="small"
      rowKey="name"
      dataSource={tables}
      columns={columns}
      expandable={expanded}
    />
  );
}

function App() {
  const [msg, msgCtx] = message.useMessage();
  const [connections, setConnections] = useState<ConnectionInfo[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [tables, setTables] = useState<TableInfo[]>([]);
  const [sql, setSql] = useState(DEFAULT_SQL);
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<QueryResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);

  async function refreshConnections(selectFirst = true) {
    const list = await fetchConnections();
    setConnections(list);
    if (list.length && selectFirst) setActiveId((prev) => prev ?? list[0].id);
  }

  useEffect(() => {
    void refreshConnections();
  }, []);

  useEffect(() => {
    if (activeId != null) void loadMetadata();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId]);

  async function loadMetadata() {
    if (activeId == null) return;
    try {
      setTables(await fetchMetadata(activeId));
    } catch (err) {
      msg.error("加载元数据失败");
    }
  }

  const activeConnection = useMemo(
    () => connections.find((c) => c.id === activeId) ?? null,
    [connections, activeId],
  );

  function handleSelect(id: number) {
    setActiveId(id);
    setResult(null);
  }

  async function run() {
    if (activeId == null) {
      msg.warning("请先在左侧选择或添加一个数据库连接");
      return;
    }
    setBusy(true);
    try {
      const r = await runQuery(activeId, sql);
      setResult(r);
      if (r.empty) msg.info("查询结果为空");
      else if (r.truncated) msg.warning("结果超过 1000 行，仅保留前 1000 行");
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      msg.error(detail ?? "查询失败，请检查 SQL");
    } finally {
      setBusy(false);
    }
  }

  async function generateSql() {
    if (activeId == null || !question.trim()) return;
    setBusy(true);
    try {
      const generated = await nlToSql(activeId, question.trim());
      setSql(generated);
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      msg.warning(detail ?? "无法生成 SQL，本地 LLM 可能未启动");
    } finally {
      setBusy(false);
    }
  }

  async function doExport(format: "csv" | "json") {
    if (activeId == null || !result) return;
    setBusy(true);
    try {
      const info: ExportResult = await exportQuery(activeId, sql, format);
      const a = document.createElement("a");
      a.href = exportDownloadUrl(info.filename);
      a.download = info.filename;
      a.click();
      msg.success(`已导出 ${info.rowCount} 行 → ${info.filename}`);
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      msg.error(detail ?? "导出失败");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Layout style={{ minHeight: "100vh" }}>
      {msgCtx}
      <Sider theme="light" width={320} style={{ borderRight: "1px solid #eee", padding: 12 }}>
        <Space direction="vertical" style={{ width: "100%" }} size="middle">
          <Space style={{ width: "100%", justifyContent: "space-between" }}>
            <strong>数据库连接</strong>
            <Button size="small" icon={<PlusOutlined />} onClick={() => setAddOpen(true)}>
              添加
            </Button>
          </Space>
          <List
            size="small"
            bordered
            style={{ maxHeight: 260, overflow: "auto" }}
            dataSource={connections}
            renderItem={(c) => (
              <List.Item
                onClick={() => handleSelect(c.id)}
                style={{
                  cursor: "pointer",
                  background: c.id === activeId ? "#e6f4ff" : undefined,
                }}
              >
                <Space direction="vertical" size={0}>
                  <Text strong>{c.name}</Text>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {c.dbUrl}
                  </Text>
                </Space>
              </List.Item>
            )}
          />

          <Space style={{ width: "100%", justifyContent: "space-between" }}>
            <strong>表 / 视图</strong>
            <Button size="small" icon={<SyncOutlined />} onClick={loadMetadata} disabled={activeId == null}>
              刷新
            </Button>
          </Space>
          {activeConnection ? (
            <Tabs
              size="small"
              items={[{ key: "table", label: `表与视图 (${tables.length})`, children: <MetadataPanel tables={tables} /> }]}
            />
          ) : (
            <Text type="secondary">请先添加连接</Text>
          )}
        </Space>
      </Sider>

      <Layout>
        <Header style={{ background: "#fff", borderBottom: "1px solid #eee", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <Typography.Title level={4} style={{ margin: 0 }}>
            智能数据库查询工具
            {activeConnection ? (
              <Text type="secondary" style={{ fontSize: 13, marginLeft: 12 }}>
                当前连接：{activeConnection.name}
              </Text>
            ) : null}
          </Typography.Title>
          <Button icon={<SettingOutlined />} onClick={() => setSettingsOpen(true)}>
            模型设置
          </Button>
        </Header>

        <Content style={{ padding: 16 }}>
          <Space direction="vertical" style={{ width: "100%" }} size="middle">
            <Text strong>SQL 编辑器</Text>
            <Editor
              height="180px"
              defaultLanguage="sql"
              value={sql}
              onChange={(v) => setSql(v ?? "")}
              theme="vs"
              options={{ minimap: { enabled: false }, fontSize: 13 }}
            />

            <Space>
              <Button type="primary" icon={<PlayCircleOutlined />} loading={busy} onClick={run}>
                运行查询
              </Button>
              <Text type="secondary">仅允许 SELECT，无 LIMIT 时自动添加 LIMIT 1000</Text>
            </Space>

            <Space style={{ width: "100%" }}>
              <input
                className="ant-input"
                placeholder="或用自然语言提问，如：研发部门薪资最高的 3 名员工"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                style={{ flex: 1 }}
                onKeyUp={(e) => e.key === "Enter" && generateSql()}
              />
              <Button onClick={generateSql} loading={busy}>
                生成 SQL
              </Button>
            </Space>

            {result && (
              <div style={{ border: "1px solid #f0f0f0", borderRadius: 8, padding: 12 }}>
                <Space style={{ width: "100%", justifyContent: "space-between" }}>
                  <Space>
                    <Text strong>查询结果</Text>
                    {result.truncated && <Tag color="warning">已截断</Tag>}
                    <Text type="secondary">{result.rows.length} 行</Text>
                  </Space>
                  <Space>
                    <Text type="secondary">是否导出为：</Text>
                    <Button size="small" icon={<DownloadOutlined />} onClick={() => doExport("csv")}>
                      CSV
                    </Button>
                    <Button size="small" icon={<DownloadOutlined />} onClick={() => doExport("json")}>
                      JSON
                    </Button>
                  </Space>
                </Space>
                <Table
                  style={{ marginTop: 8 }}
                  size="small"
                  rowKey={(_, index) => String(index)}
                  pagination={{ pageSize: 20, showSizeChanger: false }}
                  dataSource={result.rows.map((row, i) => ({ key: i, ...row }))}
                  columns={result.columns.map((col, i) => ({
                    title: col,
                    dataIndex: i,
                    key: i,
                    ellipsis: true,
                  }))}
                  scroll={{ x: true }}
                />
              </div>
            )}
          </Space>
        </Content>
      </Layout>

      <AddConnectionModal
        open={addOpen}
        onClose={() => setAddOpen(false)}
        onCreated={() => refreshConnections(false)}
      />
      <LlmSettingsModal open={settingsOpen} onClose={() => setSettingsOpen(false)} onSaved={() => {}} />
    </Layout>
  );
}

export default App;