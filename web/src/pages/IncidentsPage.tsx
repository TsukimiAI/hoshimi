import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getJson, type AlertRow, type CrashRow, type FailureRow } from "@/lib/api";
import { fmtTime } from "@/lib/format";
import { readCache, writeCache } from "@/lib/pageCache";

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

type IncidentCache = {
  from: string;
  to: string;
  crashes: CrashRow[];
  failures: FailureRow[];
  alerts: AlertRow[];
  moreCrashes: boolean;
  moreFailures: boolean;
  moreAlerts: boolean;
};

export function IncidentsPage() {
  const navigate = useNavigate();
  const cached = readCache<IncidentCache>("incidents");
  const [from, setFrom] = useState(cached?.from ?? today);
  const [to, setTo] = useState(cached?.to ?? today);
  const [crashes, setCrashes] = useState<CrashRow[] | null>(cached?.crashes ?? null);
  const [failures, setFailures] = useState<FailureRow[] | null>(cached?.failures ?? null);
  const [alerts, setAlerts] = useState<AlertRow[] | null>(cached?.alerts ?? null);
  const [moreCrashes, setMoreCrashes] = useState(cached?.moreCrashes ?? false);
  const [moreFailures, setMoreFailures] = useState(cached?.moreFailures ?? false);
  const [moreAlerts, setMoreAlerts] = useState(cached?.moreAlerts ?? false);
  const [error, setError] = useState("");

  async function load(kind: "all" | "crashes" | "failures" | "alerts" = "all") {
    setError("");
    const incidentQuery = new URLSearchParams({ from, to });
    const alertQuery = new URLSearchParams({ from, to });
    if (kind === "crashes" && crashes?.length) incidentQuery.set("crashBefore", crashes[crashes.length - 1].at);
    if (kind === "failures" && failures?.length) incidentQuery.set("failureBefore", failures[failures.length - 1].at);
    if (kind === "alerts" && alerts?.length) alertQuery.set("before", alerts[alerts.length - 1].at);
    try {
      const [incidentData, alertData] = await Promise.all([
        getJson<{ crashes: CrashRow[]; failures: FailureRow[]; moreCrashes: boolean; moreFailures: boolean }>(`/v1/incidents?${incidentQuery}`),
        getJson<{ alerts: AlertRow[]; more: boolean }>(`/v1/alerts?${alertQuery}`),
      ]);
      const nextCrashes = kind === "crashes" ? [...(crashes ?? []), ...incidentData.crashes] : kind === "all" ? incidentData.crashes : crashes ?? [];
      const nextFailures = kind === "failures" ? [...(failures ?? []), ...incidentData.failures] : kind === "all" ? incidentData.failures : failures ?? [];
      const nextAlerts = kind === "alerts" ? [...(alerts ?? []), ...alertData.alerts] : kind === "all" ? alertData.alerts : alerts ?? [];
      const nextMoreCrashes = kind === "failures" || kind === "alerts" ? moreCrashes : incidentData.moreCrashes;
      const nextMoreFailures = kind === "crashes" || kind === "alerts" ? moreFailures : incidentData.moreFailures;
      const nextMoreAlerts = kind === "crashes" || kind === "failures" ? moreAlerts : alertData.more;
      setCrashes(nextCrashes);
      setFailures(nextFailures);
      setAlerts(nextAlerts);
      setMoreCrashes(nextMoreCrashes);
      setMoreFailures(nextMoreFailures);
      setMoreAlerts(nextMoreAlerts);
      writeCache("incidents", {
        from,
        to,
        crashes: nextCrashes,
        failures: nextFailures,
        alerts: nextAlerts,
        moreCrashes: nextMoreCrashes,
        moreFailures: nextMoreFailures,
        moreAlerts: nextMoreAlerts,
      });
    } catch {
      if (kind === "all") {
        setCrashes(null);
        setFailures(null);
        setAlerts(null);
      }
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
      {moreCrashes ? (
        <Button type="button" variant="outline" className="mt-3" onClick={() => void load("crashes")}>
          更早
        </Button>
      ) : null}
      <h2 className="mt-8 mb-2 text-base font-semibold">模型失败</h2>
      <Table>
        <TableHeader>
          <TableRow>
            {["时间", "用途", "模型", "错误", "状态", "正文", "设备"].map((column) => (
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
              <TableCell className="max-w-md whitespace-pre-wrap">{row.errorMessage ?? ""}</TableCell>
              <TableCell>{row.deviceId}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {moreFailures ? (
        <Button type="button" variant="outline" className="mt-3" onClick={() => void load("failures")}>
          更早
        </Button>
      ) : null}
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
      {moreAlerts ? (
        <Button type="button" variant="outline" className="mt-3" onClick={() => void load("alerts")}>
          更早
        </Button>
      ) : null}
    </div>
  );
}
