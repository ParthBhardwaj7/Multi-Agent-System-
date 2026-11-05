const TOKEN_KEY = "mao.token";

export function getToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  sessionStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  requestId?: string;

  constructor(message: string, status: number, requestId?: string) {
    super(message);
    this.status = status;
    this.requestId = requestId;
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Accept")) headers.set("Accept", "application/json");
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");

  const response = await fetch(path, { ...init, headers });
  if (response.status === 401 && path !== "/v1/auth/token") {
    clearToken();
    window.dispatchEvent(new Event("mao-unauthorized"));
  }
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) {
    throw new ApiError(
      data?.error?.message || response.statusText || "Request failed",
      response.status,
      data?.error?.request_id,
    );
  }
  return data as T;
}

export interface TokenResponse {
  access_token: string;
  expires_at: string;
  user_id: string;
  role: string;
}

export function login(apiKey: string): Promise<TokenResponse> {
  return api<TokenResponse>("/v1/auth/token", {
    method: "POST",
    body: JSON.stringify({ api_key: apiKey }),
  });
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  version: number;
  message_count: number;
}

export interface ChatMessage {
  id: string;
  role: string;
  content: string;
  created_at: string;
  metadata: Record<string, unknown>;
}

export interface ChatResponse {
  conversation_id: string;
  response: string;
  intent: string;
  confidence: number;
  selected_agent: string;
  routed_to_specialist: boolean;
  usage: Record<string, number>;
}

export function listConversations(): Promise<{ items: Conversation[]; total: number }> {
  return api("/v1/conversations");
}

export function getMessages(id: string): Promise<{ conversation_id: string; items: ChatMessage[] }> {
  return api(`/v1/conversations/${id}/messages`);
}

export function deleteConversation(id: string): Promise<{ deleted: boolean; conversation_id: string }> {
  return api(`/v1/conversations/${id}`, { method: "DELETE" });
}

export function sendChat(message: string, conversationId?: string): Promise<ChatResponse> {
  return api("/v1/chat", {
    method: "POST",
    body: JSON.stringify({
      message,
      ...(conversationId ? { conversation_id: conversationId } : {}),
    }),
  });
}

export async function streamChat(
  message: string,
  conversationId: string | undefined,
  onEvent: (event: string, data: Record<string, unknown>) => void,
  signal: AbortSignal,
): Promise<void> {
  const headers = new Headers({
    Accept: "text/event-stream",
    "Content-Type": "application/json",
  });
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch("/v1/chat/stream", {
    method: "POST",
    headers,
    body: JSON.stringify({
      message,
      ...(conversationId ? { conversation_id: conversationId } : {}),
    }),
    signal,
  });
  if (!response.ok || !response.body) {
    const text = await response.text();
    let messageText = response.statusText;
    let requestId: string | undefined;
    try {
      const data = JSON.parse(text);
      messageText = data?.error?.message || messageText;
      requestId = data?.error?.request_id;
    } catch {
      messageText = text || messageText;
    }
    throw new ApiError(messageText, response.status, requestId);
  }
  const requestId = response.headers.get("x-request-id");
  if (requestId) onEvent("request", { request_id: requestId });

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      if (!frame.trim()) continue;
      let event = "message";
      const dataLines: string[] = [];
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (!dataLines.length) continue;
      onEvent(event, JSON.parse(dataLines.join("\n")) as Record<string, unknown>);
    }
  }
}

export function overview(): Promise<Record<string, unknown>> {
  return api("/v1/console/overview");
}

export function runs(params = ""): Promise<{ total: number; items: Array<Record<string, unknown>> }> {
  return api(`/v1/console/runs${params}`);
}

export function memories(): Promise<{ items: Array<Record<string, unknown>> }> {
  return api("/v1/console/memories");
}

export function recall(query: string): Promise<{ query: string; items: Array<Record<string, unknown>> }> {
  return api("/v1/console/memories/recall", {
    method: "POST",
    body: JSON.stringify({ query }),
  });
}

export function databaseView(): Promise<Record<string, unknown>> {
  return api("/v1/console/database");
}

export function runtimeConfig(): Promise<Record<string, unknown>> {
  return api("/v1/console/config");
}

export function metricFamilies(): Promise<{ source: string; families: Array<Record<string, unknown>> }> {
  return api("/v1/console/metrics");
}

export function evaluations(): Promise<Record<string, unknown>> {
  return api("/v1/console/evaluations");
}

export function performanceHistory(): Promise<Record<string, unknown>> {
  return api("/v1/console/performance");
}

export function securityProbes(): Promise<Record<string, unknown>> {
  return api("/v1/console/security/probes");
}

export function ready(): Promise<Record<string, unknown>> {
  return api("/ready");
}

export function health(): Promise<Record<string, unknown>> {
  return api("/health");
}
