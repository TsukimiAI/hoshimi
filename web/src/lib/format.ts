export function fmtTime(iso: string | null | undefined) {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}

export function fmtMs(ms: number | null | undefined) {
  const n = Number(ms);
  if (!Number.isFinite(n)) return "";
  if (n < 1000) return `${Math.round(n)}ms`;
  return `${(n / 1000).toFixed(2)}s`;
}

export function fmtNum(value: number | string | null | undefined) {
  const n = Number(value);
  if (!Number.isFinite(n)) return value == null || value === "" ? "0" : String(value);
  return String(Math.round(n));
}

export function statusText(ok: boolean | undefined) {
  return ok ? "成功" : "失败";
}

export function pretty(value: unknown) {
  if (value == null || value === "") return "";
  if (typeof value !== "string") return JSON.stringify(value, null, 2);
  try {
    return JSON.stringify(JSON.parse(value), null, 2);
  } catch {
    return value;
  }
}
