const FEATURE_TEXT: Record<string, string> = {
  knowledge_search: "知识库检索",
  knowledge_ingest: "知识库写入",
  canvas_write: "画布",
  voice_session: "语音",
  wake: "唤醒",
  wechat_sync: "微信同步",
  wechat_watch: "微信查看",
  plugin_run: "插件",
  screen_glance: "看屏幕",
};

const PURPOSE_TEXT: Record<string, string> = {
  chat: "对话",
  tool: "工具",
  compact: "压缩",
  extract: "抽取",
  asr: "转写",
  embed: "向量",
  vision: "看图",
  sync: "同步",
  desk: "工作台",
};

export function featureText(value: string | null | undefined) {
  if (!value) return "";
  return FEATURE_TEXT[value] ?? value;
}

export function purposeText(value: string | null | undefined) {
  if (!value) return "";
  return PURPOSE_TEXT[value] ?? value;
}

export const TAGS: [string, string][] = [
  ["chat", "对话"],
  ["desk", "工作台"],
  ["live", "实时"],
  ["tts", "播报"],
  ["screen", "看屏幕"],
  ["vision", "看图"],
  ["transcribe", "转写"],
  ["wechat", "微信"],
  ["knowledge", "知识库"],
  ["tool", "工具"],
];

export function tagText(value: string | null | undefined) {
  if (!value) return "";
  return TAGS.find(([key]) => key === value)?.[1] ?? value;
}

export function isSharedSession(sessionId: string | null | undefined) {
  return sessionId === "wechat" || sessionId === "transcribe";
}
