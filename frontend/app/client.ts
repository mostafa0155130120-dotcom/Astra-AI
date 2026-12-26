export type User = { id: number; email: string; guest: boolean };
export type Chat = { id: number; title: string };
export type FileInfo = {
  id: number;
  filename: string;
  page_numbers?: number[];
};
export type Result = {
  tables?: import("./analysis").SummaryTable[];
  response: string;
  conversation_id: number;
  web_sources?: { url: string; title: string; status: string }[];
  document_sources?: {
    document_id: number;
    filename: string;
    page_numbers: number[];
  }[];
  workflow_status?: string;
  email_approval?: {
    status: string;
    approval_id: number;
    subject: string;
    body: string;
    to: string[];
  };
};
export type Message = {
  role: "assistant" | "user";
  content: string;
  attachment_ids?: number[];
  files?: string[];
  result?: Result;
};
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}
export async function api<T>(
  path: string,
  method = "GET",
  payload?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const form = payload instanceof FormData;
  const r = await fetch("/api/" + path, {
    method,
    signal,
    headers: {
      "x-astra-request": "1",
      ...(!form && payload ? { "Content-Type": "application/json" } : {}),
    },
    body: form ? payload : JSON.stringify(payload),
    cache: "no-store",
  });
  const data = await r.json().catch(() => null);
  if (!r.ok || data === null)
    throw new ApiError(
      typeof data?.detail === "string"
        ? data.detail
        : data?.detail?.[0]?.msg || "Request failed (" + r.status + ")",
      r.status,
    );
  return data;
}
export function errorText(e: unknown) {
  return e instanceof Error ? e.message : "Connection failed";
}
export async function google() {
  const { authorization_url } = await api<{ authorization_url: string }>(
    "auth/google",
  );
  location.assign(authorization_url);
}
export function download(name: string, data: string, type = "text/plain") {
  const url = URL.createObjectURL(
    new Blob([data], { type: type + ";charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
