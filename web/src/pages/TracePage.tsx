import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { getJson, type ModelCall, type Replay, type Span, type TraceDetail } from "@/lib/api";
import { fmtMs, fmtNum, pretty, statusText } from "@/lib/format";
import { isSharedSession, purposeText, tagText } from "@/lib/labels";
import { cn } from "@/lib/utils";

const SPAN_COLOR: Record<string, string> = {
  turn: "#4d6ef5",
  first_sentence: "#6f84d8",
  memory_extract: "#5c7ad6",
  memory_retrieve: "#7d93e0",
  compact: "#9aa6c8",
  vision: "#3d5bd4",
  knowledge: "#2f9e8f",
  web_search: "#3aab9b",
  tool: "#d99a45",
  model: "#4458b8",
  canvas: "#8a74c4",
  tts: "#c45c7a",
  asr: "#b07aa0",
  wechat_read: "#2f7d5a",
  wechat_model: "#4d7eb8",
};

type Node = { span: Span; children: Node[] };

function nodeName(span: Span) {
  return `${span.operation || span.span || ""}${span.tool ? ` ${span.tool}` : ""}${span.source ? ` ${span.source}` : ""}`;
}

function buildTree(spans: Span[]) {
  const bySeq = new Map<number, Node>();
  const roots: Node[] = [];
  for (const span of spans) {
    if (span.seq == null) continue;
    bySeq.set(span.seq, { span, children: [] });
  }
  for (const node of bySeq.values()) {
    const parent = node.span.parentSeq == null ? undefined : bySeq.get(node.span.parentSeq);
    if (parent) parent.children.push(node);
    else roots.push(node);
  }
  return roots;
}

function TreeRows({
  nodes,
  depth,
  selected,
  onSelect,
}: {
  nodes: Node[];
  depth: number;
  selected: number | null;
  onSelect: (seq: number) => void;
}) {
  return nodes.map((node) => (
    <div key={node.span.seq}>
      <button
        type="button"
        className={cn("flex w-full items-center gap-2 px-3 py-1 text-left hover:bg-accent", selected === node.span.seq && "bg-accent")}
        style={{ paddingLeft: 12 + depth * 16 }}
        onClick={() => node.span.seq != null && onSelect(node.span.seq)}
      >
        <span className="min-w-0 flex-1 truncate">{nodeName(node.span)}</span>
        <Badge variant={node.span.ok ? "ok" : "bad"}>{statusText(node.span.ok)}</Badge>
        <span className="text-muted-foreground tabular-nums">{fmtMs(node.span.durationMs)}</span>
      </button>
      {node.children.length ? <TreeRows nodes={node.children} depth={depth + 1} selected={selected} onSelect={onSelect} /> : null}
    </div>
  ));
}

function Timeline({ spans, selected, onSelect }: { spans: Span[]; selected: number | null; onSelect: (seq: number) => void }) {
  const ends = spans.map((span) => Number(span.offsetMs) + Number(span.durationMs));
  const scale = Math.max(1, ...ends);
  return spans.map((span) => {
    const left = (Number(span.offsetMs) / scale) * 100;
    const width = Math.max(0.4, (Number(span.durationMs) / scale) * 100);
    const color = span.ok === false ? "#c45c5c" : SPAN_COLOR[span.span || ""] || "#6f84d8";
    return (
      <button
        key={span.seq}
        type="button"
        className={cn("flex w-full items-stretch text-left hover:bg-accent", selected === span.seq && "bg-accent")}
        onClick={() => span.seq != null && onSelect(span.seq)}
      >
        <span className="w-56 shrink-0 truncate px-3 py-1.5">{nodeName(span)}</span>
        <span className="relative my-1 mr-3 flex-1 rounded-sm bg-secondary">
          <span className="absolute top-0.5 bottom-0.5 rounded-sm" style={{ left: `${left}%`, width: `${width}%`, background: color }} />
        </span>
      </button>
    );
  });
}

function Models({ models }: { models: ModelCall[] }) {
  if (!models.length) return null;
  return (
    <section className="mt-4">
      <h3 className="mb-2 text-sm font-semibold">模型调用</h3>
      {models.map((model, index) => (
        <div key={index} className="flex flex-wrap items-center gap-2 py-1">
          <span>{`${purposeText(model.purpose)} ${model.model || ""}`.trim()}</span>
          <Badge variant={model.ok ? "ok" : "bad"}>{statusText(model.ok)}</Badge>
          <span className="text-muted-foreground">
            prompt {fmtNum(model.promptTokens)} · completion {fmtNum(model.completionTokens)}
            {typeof model.durationMs === "number" ? ` · 耗时 ${fmtMs(model.durationMs)}` : ""}
            {typeof model.ttftMs === "number" ? ` · 首 token ${fmtMs(model.ttftMs)}` : ""}
            {typeof model.temperature === "number" ? ` · 温度 ${model.temperature}` : ""}
            {model.enableSearch ? " · 联网" : ""}
            {typeof model.cachedTokens === "number" && model.cachedTokens > 0 ? ` · 缓存 ${fmtNum(model.cachedTokens)}` : ""}
            {model.errorKind ? ` · ${model.errorKind}` : ""}
            {model.httpStatus ? ` ${model.httpStatus}` : ""}
          </span>
          {model.errorMessage ? <pre className="w-full rounded-md border bg-white p-2.5 whitespace-pre-wrap">{model.errorMessage}</pre> : null}
          {model.stack ? <pre className="w-full rounded-md border bg-white p-2.5 whitespace-pre-wrap">{model.stack}</pre> : null}
        </div>
      ))}
    </section>
  );
}

function TraceLog({ replay }: { replay: Replay }) {
  const hasReplay = replay.replays.length > 0;
  return (
    <div className="space-y-4">
      {replay.scenes.length ? (
        replay.scenes.map((scene, index) => (
          <section key={index}>
            <h3 className="mb-2 text-sm font-semibold">
              {scene.purpose || "场景"} <Badge variant={scene.ok ? "ok" : "bad"}>{statusText(scene.ok)}</Badge>
            </h3>
            <pre className="mb-2 rounded-md border bg-white p-2.5 whitespace-pre-wrap">{scene.user}</pre>
            <pre className="rounded-md border bg-white p-2.5 whitespace-pre-wrap">{scene.reply}</pre>
          </section>
        ))
      ) : (
        <p className="text-muted-foreground">未附带场景</p>
      )}
      {hasReplay
        ? (
            [
              ["model", "模型"],
              ["tool", "工具"],
              ["retrieval", "检索"],
            ] as const
          ).map(([kind, title]) => {
            const rows = replay.replays.filter((item) => item.kind === kind);
            if (!rows.length) return null;
            return (
              <section key={kind}>
                {rows.map((item, index) => {
                  const bits = [item.tool ? `工具 ${item.tool}` : "", item.source ? `来源 ${item.source}` : ""].filter(Boolean);
                  const body = [pretty(item.messages), pretty(item.args), pretty(item.output), pretty(item.text)].filter(Boolean).join("\n\n");
                  return (
                    <div key={index} className="mb-3">
                      <h3 className="mb-2 text-sm font-semibold">{bits.join(" · ") || title}</h3>
                      <pre className="rounded-md border bg-white p-2.5 whitespace-pre-wrap">{body}</pre>
                    </div>
                  );
                })}
              </section>
            );
          })
        : null}
    </div>
  );
}

function spanFields(span: Span) {
  const fields: [string, string][] = [
    ["操作名", span.operation || ""],
    ["环节", span.span || ""],
    ["成败", statusText(span.ok)],
    ["偏移", fmtMs(span.offsetMs)],
    ["耗时", fmtMs(span.durationMs)],
  ];
  if (span.tool) fields.push(["工具", span.tool]);
  if (span.source) fields.push(["来源", span.source]);
  if (typeof span.n === "number") {
    fields.push(span.span === "knowledge" ? ["有正文", span.n > 0 ? "有" : "无"] : ["条数", String(span.n)]);
  }
  if (typeof span.ttsFirstMs === "number") fields.push(["语音首包", fmtMs(span.ttsFirstMs)]);
  if (typeof span.ttsTotalMs === "number") fields.push(["语音总时长", fmtMs(span.ttsTotalMs)]);
  return fields;
}

function PropsPane({ span, models }: { span: Span | undefined; models: ModelCall[] }) {
  if (!span) return <Models models={models} />;
  return (
    <div>
      <dl className="grid grid-cols-[88px_1fr] gap-x-2 gap-y-1">
        {spanFields(span).map(([key, value]) => (
          <div key={key} className="contents">
            <dt className="text-muted-foreground">{key}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {span.errorMessage ? <pre className="mt-3 rounded-md border bg-white p-2.5 whitespace-pre-wrap">{span.errorMessage}</pre> : null}
      {span.stack ? <pre className="mt-3 rounded-md border bg-white p-2.5 whitespace-pre-wrap">{span.stack}</pre> : null}
      <Models models={models} />
    </div>
  );
}

export function TracePage() {
  const { traceId = "" } = useParams();
  const [spans, setSpans] = useState<Span[]>([]);
  const [models, setModels] = useState<ModelCall[]>([]);
  const [replay, setReplay] = useState<Replay>({ scenes: [], replays: [] });
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [tags, setTags] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const [view, setView] = useState("tree");
  const [pane, setPane] = useState("log");

  useEffect(() => {
    let cancelled = false;
    setError("");
    setSelected(null);
    setPane("log");
    setSessionId(null);
    Promise.all([
      getJson<TraceDetail>(`/v1/traces/${encodeURIComponent(traceId)}`),
      getJson<Replay>(`/v1/replays/${encodeURIComponent(traceId)}`),
    ])
      .then(([trace, nextReplay]) => {
        if (cancelled) return;
        setSpans(trace.spans || []);
        setModels(trace.models || []);
        setSessionId(trace.sessionId ?? null);
        setTags(trace.tags ?? []);
        setReplay({ scenes: nextReplay.scenes || [], replays: nextReplay.replays || [] });
      })
      .catch(() => {
        if (!cancelled) setError("读取失败");
      });
    return () => {
      cancelled = true;
    };
  }, [traceId]);

  const ends = spans.map((span) => Number(span.offsetMs) + Number(span.durationMs));
  const total = ends.length ? Math.max(...ends) : 0;
  const tokens = models.reduce((sum, model) => sum + Number(model.promptTokens || 0) + Number(model.completionTokens || 0), 0);
  const ok = spans.every((span) => span.ok !== false) && models.every((model) => model.ok !== false);
  const span = spans.find((item) => item.seq === selected);

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center gap-3 border-b px-4 py-2.5">
        <Link to="/traces" className="text-primary">
          返回
        </Link>
        <span className="font-mono text-xs">{traceId || "一轮"}</span>
        {sessionId && !isSharedSession(sessionId) ? (
          <Link to={`/traces?sessionId=${encodeURIComponent(sessionId)}`} className="text-primary">
            同会话
          </Link>
        ) : null}
        {tags.length ? <span className="text-muted-foreground">{tags.map(tagText).join(" ")}</span> : null}
        {spans.length || models.length ? <Badge variant={ok ? "ok" : "bad"}>{statusText(ok)}</Badge> : null}
        {spans.length ? <span className="text-muted-foreground">{fmtMs(total)}</span> : null}
        {models.length ? <span className="text-muted-foreground">{fmtNum(tokens)} token</span> : null}
      </div>
      <ResizablePanelGroup direction="horizontal" className="min-h-0 flex-1">
        <ResizablePanel defaultSize={54} minSize={28}>
          <div className="flex h-full min-h-0 flex-col">
            <div className="flex items-center gap-2 border-b px-3 py-2">
              <Tabs value={view} onValueChange={setView}>
                <TabsList>
                  <TabsTrigger value="tree">树</TabsTrigger>
                  <TabsTrigger value="timeline">时间线</TabsTrigger>
                </TabsList>
              </Tabs>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setSelected(null);
                  setPane("log");
                }}
              >
                整轮
              </Button>
            </div>
            <ScrollArea className="min-h-0 flex-1">
              {view === "tree" ? (
                <TreeRows
                  nodes={buildTree(spans)}
                  depth={0}
                  selected={selected}
                  onSelect={(seq) => {
                    setSelected(seq);
                    setPane("props");
                  }}
                />
              ) : (
                <Timeline
                  spans={spans}
                  selected={selected}
                  onSelect={(seq) => {
                    setSelected(seq);
                    setPane("props");
                  }}
                />
              )}
            </ScrollArea>
          </div>
        </ResizablePanel>
        <ResizableHandle />
        <ResizablePanel minSize={24}>
          <ScrollArea className="h-full">
            <div className="p-4">
              {error ? (
                <p className="text-muted-foreground">{error}</p>
              ) : (
                <>
                  <Tabs value={pane} onValueChange={setPane} className="mb-3">
                    <TabsList>
                      <TabsTrigger value="props">属性</TabsTrigger>
                      <TabsTrigger value="log">日志</TabsTrigger>
                    </TabsList>
                  </Tabs>
                  {pane === "log" ? <TraceLog replay={replay} /> : <PropsPane span={span} models={models} />}
                </>
              )}
            </div>
          </ScrollArea>
        </ResizablePanel>
      </ResizablePanelGroup>
    </div>
  );
}
