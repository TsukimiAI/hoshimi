import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getJson, type LogRow } from "@/lib/api";
import { fmtTime } from "@/lib/format";

const KIND_TEXT: Record<string, string> = {
  scene: "场景",
  model: "模型",
  tool: "工具",
  retrieval: "检索",
};

function today() {
  return new Date().toISOString().slice(0, 10);
}

export function LogsPage() {
  const navigate = useNavigate();
  const [from, setFrom] = useState(today);
  const [to, setTo] = useState(today);
  const [logs, setLogs] = useState<LogRow[] | null>(null);
  const [hint, setHint] = useState("");
  const [error, setError] = useState("");

  async function load() {
    setError("");
    setHint("");
    try {
      const data = await getJson<{ logs: LogRow[] }>(
        `/v1/logs?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`,
      );
      setLogs(data.logs);
      setHint(data.logs.length ? "" : "这段时间没有附带场景的日志");
    } catch {
      setLogs(null);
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
    </div>
  );
}
