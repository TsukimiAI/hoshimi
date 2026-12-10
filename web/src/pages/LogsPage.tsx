import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getJson, type LogRow } from "@/lib/api";
import { fmtTime } from "@/lib/format";
import { readCache, writeCache } from "@/lib/pageCache";

const KIND_TEXT: Record<string, string> = {
  scene: "场景",
  model: "模型",
  tool: "工具",
  retrieval: "检索",
  crash: "崩溃",
  wechat_read: "读微信",
  asr: "转写",
};

function today() {
  return new Date().toISOString().slice(0, 10);
}

type LogCache = { from: string; to: string; logs: LogRow[]; hint: string; more: boolean };

export function LogsPage() {
  const navigate = useNavigate();
  const cached = readCache<LogCache>("logs");
  const [from, setFrom] = useState(cached?.from ?? today);
  const [to, setTo] = useState(cached?.to ?? today);
  const [logs, setLogs] = useState<LogRow[] | null>(cached?.logs ?? null);
  const [hint, setHint] = useState(cached?.hint ?? "");
  const [more, setMore] = useState(cached?.more ?? false);
  const [error, setError] = useState("");

  async function load(earlier = false) {
    setError("");
    if (!earlier) setHint("");
    const query = new URLSearchParams({ from, to });
    if (earlier && logs?.length) query.set("before", logs[logs.length - 1].at);
    try {
      const data = await getJson<{ logs: LogRow[]; more: boolean }>(`/v1/logs?${query}`);
      const nextLogs = earlier ? [...(logs ?? []), ...data.logs] : data.logs;
      const nextHint = nextLogs.length ? "" : "这段时间没有附带场景的日志";
      setLogs(nextLogs);
      setMore(data.more);
      setHint(nextHint);
      writeCache("logs", { from, to, logs: nextLogs, hint: nextHint, more: data.more });
    } catch {
      if (!earlier) setLogs(null);
      setError("读取失败");
    }
  }

  return (
    <div className="flex-1 overflow-auto px-5 py-4">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2 text-muted-foreground">
          从
          <Input type="date" className="w-40" value={from} onChange={(event) => setFrom(event.target.value)} />
        </label>
        <label className="flex items-center gap-2 text-muted-foreground">
          到
          <Input type="date" className="w-40" value={to} onChange={(event) => setTo(event.target.value)} />
        </label>
        <Button type="button" onClick={() => void load()}>
          查看
        </Button>
      </div>
      {error ? <p className="mb-3 text-muted-foreground">{error}</p> : null}
      {hint ? <p className="mb-3 text-muted-foreground">{hint}</p> : null}
      <Table>
        <TableHeader>
          <TableRow>
            {["时间", "种类", "预览", "设备", "会话"].map((column) => (
              <TableHead key={column}>{column}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {(logs ?? []).map((row, index) => (
            <TableRow
              key={`${row.at}-${row.kind}-${index}`}
              className={row.traceId ? "cursor-pointer" : undefined}
              onClick={() => row.traceId && navigate(`/traces/${encodeURIComponent(row.traceId)}`)}
            >
              <TableCell>{fmtTime(row.at)}</TableCell>
              <TableCell>{KIND_TEXT[row.kind] ?? row.kind}</TableCell>
              <TableCell className="max-w-md whitespace-pre-wrap">{row.preview}</TableCell>
              <TableCell>{row.deviceId}</TableCell>
              <TableCell>{row.sessionId ?? ""}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {more ? (
        <Button type="button" variant="outline" className="mt-3" onClick={() => void load(true)}>
          更早
        </Button>
      ) : null}
    </div>
  );
}
