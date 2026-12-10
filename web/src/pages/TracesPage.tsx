import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ApiError, getJson, type TraceRow } from "@/lib/api";
import { fmtMs, fmtNum, fmtTime, statusText } from "@/lib/format";
import { TAGS, tagText } from "@/lib/labels";
import { readCache, writeCache } from "@/lib/pageCache";
import { cn } from "@/lib/utils";

type TracesCache = {
  device: string;
  session: string;
  tags: string[];
  traces: TraceRow[] | null;
  hint: string;
  more: boolean;
};

export function TracesPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const cached = readCache<TracesCache>("traces");
  const [device, setDevice] = useState(cached?.device ?? "");
  const [session, setSession] = useState(cached?.session ?? "");
  const [picked, setPicked] = useState<string[]>(cached?.tags ?? []);
  const [traces, setTraces] = useState<TraceRow[] | null>(cached?.traces ?? null);
  const [hint, setHint] = useState(cached?.hint ?? "先填写设备或会话。");
  const [more, setMore] = useState(cached?.more ?? false);

  async function loadTraces(
    deviceId = device.trim(),
    sessionId = session.trim(),
    tags = picked,
    before: TraceRow | null = null,
  ) {
    if (!deviceId && !sessionId) {
      setTraces(null);
      setMore(false);
      setHint("先填写设备或会话。");
      return;
    }
    const query = new URLSearchParams();
    if (deviceId) query.set("deviceId", deviceId);
    if (sessionId) query.set("sessionId", sessionId);
    for (const tag of tags) query.append("tag", tag);
    if (before) {
      query.set("before", before.startedAt);
      query.set("beforeId", before.traceId);
    }
    try {
      const data = await getJson<{ traces: TraceRow[]; more: boolean }>(`/v1/traces?${query}`);
      const nextRows = before ? [...(traces ?? []), ...data.traces] : data.traces;
      const nextHint = nextRows.length ? "" : "没有调用链。";
      setTraces(nextRows);
      setMore(data.more);
      setHint(nextHint);
      writeCache("traces", { device: deviceId, session: sessionId, tags, traces: nextRows, hint: nextHint, more: data.more });
    } catch (error) {
      if (!before) setTraces(null);
      setHint(error instanceof ApiError && error.status === 400 ? "先填写设备或会话。" : "读取失败");
    }
  }

  useEffect(() => {
    const deviceId = params.get("deviceId") ?? "";
    const sessionId = params.get("sessionId") ?? "";
    if (!deviceId && !sessionId) return;
    const saved = readCache<TracesCache>("traces");
    if (saved && saved.device === deviceId && saved.session === sessionId) return;
    setDevice(deviceId);
    setSession(sessionId);
    setPicked([]);
    void loadTraces(deviceId, sessionId, []);
  }, [params]);

  function toggle(tag: string) {
    const next = picked.includes(tag) ? picked.filter((item) => item !== tag) : [...picked, tag];
    setPicked(next);
    void loadTraces(device.trim(), session.trim(), next);
  }

  return (
    <div className="flex-1 overflow-auto px-5 py-4">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2 text-muted-foreground">
          设备
          <Input className="w-44" value={device} onChange={(event) => setDevice(event.target.value)} />
        </label>
        <label className="flex items-center gap-2 text-muted-foreground">
          会话
          <Input className="w-44" value={session} onChange={(event) => setSession(event.target.value)} />
        </label>
        <Button type="button" onClick={() => void loadTraces()}>
          查看
        </Button>
      </div>
      <div className="mb-3 flex flex-wrap gap-2">
        {TAGS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={cn(
              "rounded-full border px-2.5 py-1 text-sm",
              picked.includes(key)
                ? "border-[#4d6ef5] bg-[#4d6ef5] text-white"
                : "border-[#d5dcf3] bg-white text-[#7d89b8]",
            )}
            aria-pressed={picked.includes(key)}
            onClick={() => toggle(key)}
          >
            {label}
          </button>
        ))}
        <Button type="button" variant="outline" disabled={picked.length === 0} onClick={() => { setPicked([]); void loadTraces(device.trim(), session.trim(), []); }}>
          清空
        </Button>
      </div>
      {hint ? <p className="mb-2 text-muted-foreground">{hint}</p> : null}
      <Table>
        <TableHeader>
          <TableRow>
            {["开始", "成败", "耗时", "token", "类型", "设备", "会话"].map((column) => (
              <TableHead key={column}>{column}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {(traces ?? []).map((trace) => (
            <TableRow key={trace.traceId} className="cursor-pointer" onClick={() => navigate(`/traces/${encodeURIComponent(trace.traceId)}`)}>
              <TableCell>{fmtTime(trace.startedAt)}</TableCell>
              <TableCell>
                <Badge variant={trace.ok ? "ok" : "bad"}>{statusText(trace.ok)}</Badge>
              </TableCell>
              <TableCell>{fmtMs(trace.durationMs)}</TableCell>
              <TableCell>{fmtNum(trace.tokens)}</TableCell>
              <TableCell>{(trace.tags ?? []).map(tagText).join(" ")}</TableCell>
              <TableCell>{trace.deviceId ?? ""}</TableCell>
              <TableCell>{trace.sessionId ?? ""}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {more ? (
        <Button type="button" variant="outline" className="mt-3" onClick={() => void loadTraces(device.trim(), session.trim(), picked, traces?.[traces.length - 1] ?? null)}>
          更早
        </Button>
      ) : null}
    </div>
  );
}
