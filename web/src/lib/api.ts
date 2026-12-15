export class ApiError extends Error {
  status: number;

  constructor(status: number) {
    super("request failed");
    this.status = status;
  }
}

let onUnauthorized: (() => void) | null = null;

export function setUnauthorizedListener(listener: (() => void) | null) {
  onUnauthorized = listener;
}

async function read<T>(response: Response): Promise<T> {
  if (response.status === 401) onUnauthorized?.();
  if (!response.ok) throw new ApiError(response.status);
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export async function getJson<T>(path: string): Promise<T> {
  return read(await fetch(path));
}

export async function postJson<T>(path: string, body: unknown): Promise<T> {
  return read(
    await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  );
}

export async function deleteJson(path: string): Promise<void> {
  await read(
    await fetch(path, {
      method: "DELETE",
    }),
  );
}

export async function putJson<T>(path: string, body: unknown): Promise<T> {
  return read(
    await fetch(path, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  );
}

export type Overview = {
  dau: { day: string; devices: number }[];
  retention: { day: string; installed: number; d1: number; d7: number }[];
  versions: { day: string; version: string; devices: number }[];
  os: { os: string; devices: number }[];
  features: { feature: string | null; devices: number }[];
  models: {
    day: string;
    purpose: string;
    model: string;
    ok: number;
    fail: number;
    promptTokens: number;
    completionTokens: number;
    cachedTokens: number;
  }[];
  latency: { span: string; p50: number | null; p95: number | null; n: number }[];
};

export type TraceRow = {
  traceId: string;
  startedAt: string;
  ok: boolean;
  tokens: number;
  durationMs: number | null;
  deviceId: string | null;
  sessionId: string | null;
  tags?: string[];
};

export type Span = {
  span?: string;
  operation?: string;
  source?: string;
  seq?: number;
  parentSeq?: number;
  offsetMs?: number;
  durationMs?: number;
  ok?: boolean;
  tool?: string;
  n?: number;
  ttsFirstMs?: number;
  ttsTotalMs?: number;
  errorMessage?: string;
  stack?: string;
};

export type ModelCall = {
  purpose?: string;
  model?: string;
  ok?: boolean;
  promptTokens?: number;
  completionTokens?: number;
  errorKind?: string;
  httpStatus?: number;
  errorMessage?: string;
  stack?: string;
  durationMs?: number;
  ttftMs?: number;
  temperature?: number;
  enableSearch?: boolean;
  cachedTokens?: number;
};

export type LogRow = {
  at: string;
  traceId: string | null;
  deviceId: string;
  sessionId: string | null;
  kind: string;
  preview: string;
};

export type TraceDetail = {
  traceId: string;
  sessionId?: string | null;
  spans: Span[];
  models: ModelCall[];
  tags?: string[];
};

export type DeviceSession = {
  sessionId: string;
  name: string;
  lastAt: string;
  traces: number;
};

export type DeviceRow = {
  deviceId: string;
  lastAt: string;
  sessions: DeviceSession[];
};

export type Scene = {
  purpose?: string;
  ok?: boolean;
  user?: string;
  reply?: string;
};

export type ReplayItem = {
  kind?: string;
  tool?: string;
  source?: string;
  messages?: string;
  args?: string;
  output?: string;
  text?: string;
};

export type Replay = {
  scenes: Scene[];
  replays: ReplayItem[];
};

export type CrashRow = {
  at: string;
  deviceId: string;
  appVersion: string;
  process?: string;
  reason?: string;
  stack?: string;
};

export type FailureRow = {
  at: string;
  traceId: string | null;
  deviceId: string;
  purpose?: string;
  model?: string;
  errorKind?: string;
  httpStatus?: number;
  errorMessage?: string;
  stack?: string;
};

export type AlertRow = {
  at: string;
  rule: string;
  subject: string;
  traceId?: string;
};
