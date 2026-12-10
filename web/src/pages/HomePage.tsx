import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getJson, type Overview } from "@/lib/api";
import { fmtMs, fmtNum } from "@/lib/format";
import { featureText, purposeText } from "@/lib/labels";
import { readCache, writeCache } from "@/lib/pageCache";

function today() {
  return new Date().toISOString().slice(0, 10);
}

function DataTable({ title, columns, rows }: { title: string; columns: string[]; rows: (string | number | null | undefined)[][] }) {
  return (
    <section>
      <h2 className="mb-2 text-base font-semibold">{title}</h2>
      <Table>
        <TableHeader>
          <TableRow>
            {columns.map((column) => (
              <TableHead key={column}>{column}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row, index) => (
            <TableRow key={index}>
              {row.map((cell, cellIndex) => (
                <TableCell key={cellIndex}>{cell ?? ""}</TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </section>
  );
}

type HomeCache = { from: string; to: string; overview: Overview };

export function HomePage() {
  const cached = readCache<HomeCache>("overview");
  const [from, setFrom] = useState(cached?.from ?? today);
  const [to, setTo] = useState(cached?.to ?? today);
  const [overview, setOverview] = useState<Overview | null>(cached?.overview ?? null);
  const [overviewError, setOverviewError] = useState("");

  async function loadOverview() {
    setOverviewError("");
    try {
      const data = await getJson<Overview>(`/v1/overview?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`);
      setOverview(data);
      writeCache("overview", { from, to, overview: data });
    } catch {
      setOverview(null);
      setOverviewError("读取失败");
    }
  }

  const latest = overview?.retention.at(-1);
  const dau = overview?.dau.reduce((sum, row) => sum + Number(row.devices || 0), 0) ?? null;
  const fails = overview?.models.reduce((sum, row) => sum + Number(row.fail || 0), 0) ?? null;
  const turn = overview?.latency.find((row) => row.span === "turn");
  const firstSentence = overview?.latency.find((row) => row.span === "first_sentence");
  const p95 = (row: { p95: number | null; n: number } | undefined) => (row && row.n > 0 && row.p95 != null ? fmtMs(row.p95) : "—");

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
        <Button type="button" onClick={() => void loadOverview()}>
          查看
        </Button>
      </div>
      <div className="grid grid-cols-3 gap-2.5">
        <Card>
          <CardHeader>日活合计</CardHeader>
          <CardContent className="text-[22px] font-semibold">{dau == null ? "—" : fmtNum(dau)}</CardContent>
        </Card>
        <Card>
          <CardHeader>次日留存</CardHeader>
          <CardContent>
            <div className="text-[22px] font-semibold">{latest ? fmtNum(latest.d1) : "—"}</div>
            <div className="mt-1 text-xs text-muted-foreground">{latest?.day ?? ""}</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>第七日留存</CardHeader>
          <CardContent>
            <div className="text-[22px] font-semibold">{latest ? fmtNum(latest.d7) : "—"}</div>
            <div className="mt-1 text-xs text-muted-foreground">{latest?.day ?? ""}</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>模型失败</CardHeader>
          <CardContent className="text-[22px] font-semibold">{fails == null ? "—" : fmtNum(fails)}</CardContent>
        </Card>
        <Card>
          <CardHeader>一轮 p95</CardHeader>
          <CardContent className="text-[22px] font-semibold">{p95(turn)}</CardContent>
        </Card>
        <Card>
          <CardHeader>首句 p95</CardHeader>
          <CardContent className="text-[22px] font-semibold">{p95(firstSentence)}</CardContent>
        </Card>
      </div>
      {overviewError ? <p className="mt-3 text-muted-foreground">{overviewError}</p> : null}
      {overview ? (
        <div className="mt-6 space-y-6">
          <div className="grid gap-6 lg:grid-cols-2">
            <DataTable title="日活" columns={["日期", "设备"]} rows={overview.dau.map((row) => [row.day, row.devices])} />
            <DataTable
              title="留存"
              columns={["安装日", "安装", "次日", "第七日"]}
              rows={overview.retention.map((row) => [row.day, row.installed, row.d1, row.d7])}
            />
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <DataTable
              title="版本"
              columns={["日期", "版本", "设备"]}
              rows={overview.versions.map((row) => [row.day, row.version, row.devices])}
            />
            <DataTable title="系统" columns={["系统", "设备"]} rows={overview.os.map((row) => [row.os, row.devices])} />
          </div>
          <DataTable title="功能" columns={["功能", "设备"]} rows={overview.features.map((row) => [featureText(row.feature), row.devices])} />
          <DataTable
            title="模型"
            columns={["日期", "用途", "模型", "成功", "失败", "prompt", "completion", "缓存"]}
            rows={overview.models.map((row) => [
              row.day,
              purposeText(row.purpose),
              row.model,
              row.ok,
              row.fail,
              row.promptTokens,
              row.completionTokens,
              row.cachedTokens,
            ])}
          />
        </div>
      ) : null}
    </div>
  );
}
