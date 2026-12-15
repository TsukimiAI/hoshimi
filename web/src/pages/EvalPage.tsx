import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError, deleteJson, getJson, postJson } from "@/lib/api";

type Run = { experimentId: string; at: string };
type Candidate = { at: string; traceId: string; text: string };
type Label = {
  id: string;
  traceId: string;
  kind: "turn" | "kb";
  text: string;
  corpus: string | null;
  workspace: string | null;
  docTitle: string | null;
};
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
  const [labels, setLabels] = useState<Label[]>([]);
  const [openId, setOpenId] = useState("");
  const [saveHint, setSaveHint] = useState("");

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
    getJson<{ labels: Label[] }>("/v1/eval/labels")
      .then((data) => setLabels(data.labels))
      .catch(() => setLabels([]));
  }, []);

  const titles = [...new Set(labels.map((item) => item.docTitle).filter((item): item is string => Boolean(item)))];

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
                <td>
                  {item.text}
                  <button className="ml-2 text-[#4458b8]" type="button" onClick={() => { setOpenId(item.traceId); setSaveHint(""); }}>
                    标注
                  </button>
                  {labels.filter((label) => label.text === item.text).map((label) => (
                    <button
                      key={label.id}
                      className="ml-2 text-[#4458b8]"
                      type="button"
                      onClick={() => void deleteJson(`/v1/eval/labels/${label.id}`).then(() => setLabels((current) => current.filter((row) => row.id !== label.id)))}
                    >
                      撤回{label.kind === "turn" ? "守门" : "检索"}
                    </button>
                  ))}
                  {openId === item.traceId ? (
                    <LabelForm
                      text={item.text}
                      traceId={item.traceId}
                      titles={titles}
                      hint={saveHint}
                      onSave={async (body) => {
                        try {
                          const saved = await postJson<Label>("/v1/eval/labels", body);
                          setLabels((current) => [...current, saved]);
                          setSaveHint("");
                          setOpenId("");
                        } catch (error) {
                          setSaveHint(error instanceof ApiError && error.status === 409 ? "已经标过" : "保存失败");
                        }
                      }}
                    />
                  ) : null}
                </td>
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

function LabelForm({
  text,
  traceId,
  titles,
  hint,
  onSave,
}: {
  text: string;
  traceId: string;
  titles: string[];
  hint: string;
  onSave: (body: Record<string, unknown>) => Promise<void>;
}) {
  const [kind, setKind] = useState<"turn" | "kb">("turn");
  const [corpus, setCorpus] = useState("none");
  const [desk, setDesk] = useState(false);
  const [detail, setDetail] = useState("");
  const [memoryEmpty, setMemoryEmpty] = useState(false);
  const [memoryIncludes, setMemoryIncludes] = useState("");
  const [memoryExcludes, setMemoryExcludes] = useState("");
  const [replyExcludes, setReplyExcludes] = useState("");
  const [webMin, setWebMin] = useState("");
  const [webMax, setWebMax] = useState("");
  const [empty, setEmpty] = useState(false);
  const [title, setTitle] = useState(titles[0] ?? "");
  const [docText, setDocText] = useState("");

  function submit() {
    if (kind === "turn") {
      const expect: Record<string, unknown> = {};
      if (detail) expect.knowledgeDetail = detail;
      if (webMin !== "") expect.webSearchMin = Number(webMin);
      if (webMax !== "") expect.webSearchMax = Number(webMax);
      if (memoryEmpty) expect.memoryEmpty = true;
      if (memoryIncludes) expect.memoryIncludes = memoryIncludes;
      if (memoryExcludes) expect.memoryExcludes = memoryExcludes;
      if (replyExcludes) expect.replyExcludes = replyExcludes.split(",").map((item) => item.trim()).filter(Boolean);
      const body: Record<string, unknown> = { traceId, text, kind, corpus, expect };
      if (desk) body.workspace = "desk";
      void onSave(body);
      return;
    }
    if (empty) {
      void onSave({ traceId, text, kind, expect: { expectEmpty: true } });
      return;
    }
    void onSave({
      traceId,
      text,
      kind,
      docTitle: title,
      docText,
      expect: { expectDocTitle: title },
    });
  }

  return (
    <div className="mt-2 flex flex-col gap-1 text-xs">
      <select value={kind} onChange={(event) => setKind(event.target.value as "turn" | "kb")}>
        <option value="turn">守门</option>
        <option value="kb">检索</option>
      </select>
      {kind === "turn" ? (
        <>
          <select value={corpus} onChange={(event) => setCorpus(event.target.value)}>
            <option value="none">不带笔记</option>
            <option value="mit6">MIT6</option>
            <option value="cat">养猫手册</option>
          </select>
          <label><input type="checkbox" checked={desk} onChange={(event) => setDesk(event.target.checked)} /> 工作台</label>
          <select value={detail} onChange={(event) => setDetail(event.target.value)}>
            <option value="">不查知识库</option>
            <option value="无相关文档">无相关文档</option>
            {corpus !== "none" ? <option value="已命中相关文档">已命中相关文档</option> : null}
          </select>
          <label><input type="checkbox" checked={memoryEmpty} onChange={(event) => setMemoryEmpty(event.target.checked)} /> 记忆为空</label>
          <input placeholder="记忆应包含" value={memoryIncludes} onChange={(event) => setMemoryIncludes(event.target.value)} />
          <input placeholder="记忆不应包含" value={memoryExcludes} onChange={(event) => setMemoryExcludes(event.target.value)} />
          <input placeholder="回复不得包含，用逗号分开" value={replyExcludes} onChange={(event) => setReplyExcludes(event.target.value)} />
          <input placeholder="网页最少次数" value={webMin} onChange={(event) => setWebMin(event.target.value)} />
          <input placeholder="网页最多次数" value={webMax} onChange={(event) => setWebMax(event.target.value)} />
        </>
      ) : (
        <>
          <label><input type="checkbox" checked={empty} onChange={(event) => setEmpty(event.target.checked)} /> 应为空</label>
          {empty ? null : (
            <>
              <input list="label-titles" placeholder="笔记标题" value={title} onChange={(event) => setTitle(event.target.value)} />
              <datalist id="label-titles">
                {titles.map((item) => <option key={item} value={item} />)}
              </datalist>
              <textarea placeholder="新标题要填笔记正文" value={docText} onChange={(event) => setDocText(event.target.value)} />
            </>
          )}
        </>
      )}
      <button className="w-fit rounded bg-[#4458b8] px-2 py-1 text-white" type="button" onClick={submit}>保存</button>
      {hint ? <span>{hint}</span> : null}
    </div>
  );
}
