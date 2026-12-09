import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getJson, type AlertRow, type CrashRow, type FailureRow } from "@/lib/api";
import { fmtTime } from "@/lib/format";

const RULE_TEXT: Record<string, string> = {
  crash_devices: "崩溃设备",
  model_fail_rate: "模型失败率",
  latency: "耗时",
  token_limit: "token",
  tool_loop: "工具连打",
  empty_retrieval: "空检索",
};

function today() {
  return new Date().toISOString().slice(0, 10);
}

export function IncidentsPage() {
  const navigate = useNavigate();
  const [from, setFrom] = useState(today);
  const [to, setTo] = useState(today);
  const [crashes, setCrashes] = useState<CrashRow[] | null>(null);
  const [failures, setFailures] = useState<FailureRow[] | null>(null);
  const [alerts, setAlerts] = useState<AlertRow[] | null>(null);
  const [error, setError] = useState("");

  async function load() {
    setError("");
    const query = `from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`;
    try {
      const [incidentData, alertData] = await Promise.all([
        getJson<{ crashes: CrashRow[]; failures: FailureRow[] }>(`/v1/incidents?${query}`),
        getJson<{ alerts: AlertRow[] }>(`/v1/alerts?${query}`),
      ]);
      setCrashes(incidentData.crashes);
      setFailures(incidentData.failures);
      setAlerts(alertData.alerts);
    } catch {
      setCrashes(null);
      setFailures(null);
      setAlerts(null);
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
      <h2 className="mb-2 text-base font-semibold">崩溃</h2>
      <Table>
        <TableHeader>
          <TableRow>
            {["时间", "版本", "进程", "原因", "设备", "堆栈"].map((column) => (
              <TableHead key={column}>{column}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {(crashes ?? []).map((row) => (
            <TableRow key={`${row.at}-${row.deviceId}`}>
              <TableCell>{fmtTime(row.at)}</TableCell>
              <TableCell>{row.appVersion}</TableCell>
              <TableCell>{row.process ?? ""}</TableCell>
              <TableCell>{row.reason ?? ""}</TableCell>
              <TableCell>{row.deviceId}</TableCell>
              <TableCell className="max-w-md whitespace-pre-wrap">{row.stack ?? ""}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <h2 className="mt-8 mb-2 text-base font-semibold">模型失败</h2>
      <Table>
        <TableHeader>
          <TableRow>
            {["时间", "用途", "模型", "错误", "状态", "设备"].map((column) => (
              <TableHead key={column}>{column}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {(failures ?? []).map((row) => (
            <TableRow
              key={`${row.at}-${row.traceId ?? row.deviceId}`}
              className={row.traceId ? "cursor-pointer" : undefined}
              onClick={() => row.traceId && navigate(`/traces/${encodeURIComponent(row.traceId)}`)}
            >
              <TableCell>{fmtTime(row.at)}</TableCell>
              <TableCell>{row.purpose ?? ""}</TableCell>
              <TableCell>{row.model ?? ""}</TableCell>
              <TableCell>{row.errorKind ?? ""}</TableCell>
              <TableCell>{row.httpStatus ?? ""}</TableCell>
              <TableCell>{row.deviceId}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <h2 className="mt-8 mb-2 text-base font-semibold">告警</h2>
      <Table>
        <TableHeader>
          <TableRow>
            {["时间", "规则", "对象"].map((column) => (
              <TableHead key={column}>{column}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {(alerts ?? []).map((row) => (
            <TableRow
              key={`${row.at}-${row.rule}-${row.subject}`}
              className={row.traceId ? "cursor-pointer" : undefined}
              onClick={() => row.traceId && navigate(`/traces/${encodeURIComponent(row.traceId)}`)}
            >
              <TableCell>{fmtTime(row.at)}</TableCell>
              <TableCell>{RULE_TEXT[row.rule] ?? row.rule}</TableCell>
              <TableCell>{row.subject}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
