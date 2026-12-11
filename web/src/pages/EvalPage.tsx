import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError, getJson } from "@/lib/api";

type Run = { experimentId: string; at: string };
type Candidate = { at: string; traceId: string; text: string };
type Row = {
  suite: string;
  case: string;
  assertion: string;
  fromTraceId: string;
  toTraceId: string;
};

function traceLink(traceId: string) {
  if (!traceId) return "—";
  return (
    <Link to={`/traces/${traceId}`} className="text-[#4458b8]">
      {traceId.slice(0, 8)}
    </Link>
  );
}

export function EvalPage() {
  const [runs, setRuns] = useState<Run[]>([]);
  const [earlier, setEarlier] = useState("");
  const [later, setLater] = useState("");
  const [rows, setRows] = useState<Row[] | null>(null);
  const [hint, setHint] = useState("读取中");
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [candidateHint, setCandidateHint] = useState("读取中");

  async function load(from = earlier, to = later) {
    const query = new URLSearchParams();
    if (from) query.set("earlier", from);
    if (to) query.set("later", to);
    try {
      const data = await getJson<{ earlier: string; later: string; rows: Row[] }>(`/v1/eval/regressions?${query}`);
      setEarlier(data.earlier);
      setLater(data.later);
      setRows(data.rows);
      setHint(data.rows.length ? "" : "没有从通过变成失败的断言。");
    } catch (error) {
      setRows(null);
      setHint(error instanceof ApiError ? "读取失败" : "读取失败");
    }
  }

  useEffect(() => {
    getJson<{ runs: Run[] }>("/v1/eval/runs")
      .then((data) => {
        setRuns(data.runs);
        const nextLater = data.runs[0]?.experimentId ?? "";
        const nextEarlier = data.runs[1]?.experimentId ?? "";
        setLater(nextLater);
        setEarlier(nextEarlier);
        if (nextEarlier && nextLater) void load(nextEarlier, nextLater);
        else setHint("还没有两次评测。");
      })
      .catch(() => setHint("读取失败"));
    getJson<{ candidates: Candidate[] }>("/v1/eval/candidates")
      .then((data) => {
        setCandidates(data.candidates);
        setCandidateHint(data.candidates.length ? "" : "没有真实会话。");
      })
      .catch(() => setCandidateHint("读取失败"));
  }, []);

  return (
    <div className="p-4">
      <div className="mb-3 flex gap-2">
        <select className="rounded border px-2 py-1" value={earlier} onChange={(event) => setEarlier(event.target.value)}>
          {runs.map((run) => (
            <option key={run.experimentId} value={run.experimentId}>
              {run.experimentId}
            </option>
          ))}
        </select>
        <select className="rounded border px-2 py-1" value={later} onChange={(event) => setLater(event.target.value)}>
          {runs.map((run) => (
            <option key={run.experimentId} value={run.experimentId}>
              {run.experimentId}
            </option>
          ))}
        </select>
        <button className="rounded bg-[#4458b8] px-3 py-1 text-white" type="button" onClick={() => void load()}>
          对比
        </button>
      </div>
      {hint ? <p className="text-sm text-muted-foreground">{hint}</p> : null}
      {rows && rows.length > 0 ? (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-[#51608f]">
              <th>套件</th>
              <th>题目</th>
              <th>断言</th>
              <th>之前</th>
              <th>这次</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.suite}-${row.case}-${row.assertion}`}>
                <td>{row.suite}</td>
                <td>{row.case}</td>
                <td>{row.assertion}</td>
                <td>{traceLink(row.fromTraceId)}</td>
                <td>{traceLink(row.toTraceId)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      <h2 className="mb-2 mt-6 text-sm font-semibold text-[#4458b8]">待标</h2>
      {candidateHint ? <p className="text-sm text-muted-foreground">{candidateHint}</p> : null}
      {candidates.length > 0 ? (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-[#51608f]">
              <th>问句</th>
              <th>时间</th>
              <th>调用链</th>
            </tr>
          </thead>
          <tbody>
            {candidates.map((item) => (
              <tr key={`${item.traceId}-${item.text}`}>
                <td>{item.text}</td>
                <td>{item.at}</td>
                <td>{traceLink(item.traceId)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </div>
  );
}
