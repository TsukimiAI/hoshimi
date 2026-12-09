import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ApiError, getJson, type TraceRow } from "@/lib/api";
import { fmtMs, fmtNum, fmtTime, statusText } from "@/lib/format";

export function TracesPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [device, setDevice] = useState(params.get("deviceId") ?? "");
  const [session, setSession] = useState(params.get("sessionId") ?? "");
  const [traces, setTraces] = useState<TraceRow[] | null>(null);
  const [hint, setHint] = useState(params.get("deviceId") || params.get("sessionId") ? "" : "先填写设备或会话。");

  async function loadTraces(deviceId = device.trim(), sessionId = session.trim()) {
    if (!deviceId && !sessionId) {
      setTraces(null);
      setHint("先填写设备或会话。");
      return;
    }
    const query = new URLSearchParams();
    if (deviceId) query.set("deviceId", deviceId);
    if (sessionId) query.set("sessionId", sessionId);
    try {
      const data = await getJson<{ traces: TraceRow[] }>(`/v1/traces?${query}`);
      setTraces(data.traces);
      setHint(data.traces.length ? "" : "没有调用链。");
    } catch (error) {
      setTraces(null);
      setHint(error instanceof ApiError && error.status === 400 ? "先填写设备或会话。" : "读取失败");
    }
  }

  useEffect(() => {
    const deviceId = params.get("deviceId") ?? "";
    const sessionId = params.get("sessionId") ?? "";
    if (deviceId || sessionId) {
      void loadTraces(deviceId, sessionId);
    }
  }, []);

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
      {hint ? <p className="mb-2 text-muted-foreground">{hint}</p> : null}
      <Table>
        <TableHeader>
          <TableRow>
            {["开始", "成败", "耗时", "token", "设备", "会话"].map((column) => (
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
              <TableCell>{trace.deviceId ?? ""}</TableCell>
              <TableCell>{trace.sessionId ?? ""}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
