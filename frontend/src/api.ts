import axios from "axios";

export const api = axios.create({ baseURL: "/api" });

export interface ConnectionInfo {
  id: number;
  name: string;
  dbUrl: string;
  createdAt: string;
}

export interface ColumnInfo {
  name: string;
  type: string;
  nullable: boolean;
  default: string | null;
  isPrimaryKey: boolean;
}

export interface TableInfo {
  kind: "table" | "view";
  name: string;
  columns: ColumnInfo[];
}

export interface QueryResult {
  columns: string[];
  rows: Array<Array<string | number | boolean | null>>;
  truncated: boolean;
  empty: boolean;
}

export interface ExportResult {
  filename: string;
  path: string;
  rowCount: number;
  format: string;
}

export interface LLMSettings {
  baseUrl: string;
  apiKey: string;
  model: string;
  timeout: number;
}

export async function fetchConnections(): Promise<ConnectionInfo[]> {
  const { data } = await api.get<ConnectionInfo[]>("/connections");
  return data;
}

export async function createConnection(name: string, dbUrl: string): Promise<ConnectionInfo> {
  const { data } = await api.post<ConnectionInfo>("/connections", { name, dbUrl });
  return data;
}

export async function fetchMetadata(connectionId: number): Promise<TableInfo[]> {
  const { data } = await api.get<TableInfo[]>(`/connections/${connectionId}/metadata`);
  return data;
}

export async function runQuery(connectionId: number, sql: string): Promise<QueryResult> {
  const { data } = await api.post<QueryResult>("/query", { connectionId, sql });
  return data;
}

export async function nlToSql(connectionId: number, question: string): Promise<string> {
  const { data } = await api.post<{ sql: string }>("/nl2sql", { connectionId, question });
  return data.sql;
}

export async function getLlmSettings(): Promise<LLMSettings> {
  const { data } = await api.get<LLMSettings>("/nl2sql/settings");
  return data;
}

export async function updateLlmSettings(settings: LLMSettings): Promise<LLMSettings> {
  const { data } = await api.put<LLMSettings>("/nl2sql/settings", settings);
  return data;
}

export async function checkLlm(): Promise<{ status: string; llm: string }> {
  const { data } = await api.get<{ status: string; llm: string }>("/health");
  return data;
}

export async function exportQuery(
  connectionId: number,
  sql: string,
  format: "csv" | "json",
): Promise<ExportResult> {
  const { data } = await api.post<ExportResult>("/export", { connectionId, sql, format });
  return data;
}

export function exportDownloadUrl(filename: string): string {
  return `/api/exports/${encodeURIComponent(filename)}`;
}