import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { getJson, putJson } from "@/lib/api";
import { cn } from "@/lib/utils";

type SettingsBody = {
  crash_devices: number;
  fail_rate: number;
  min_samples: number;
  turn_p95_ms: number;
  first_sentence_p95_ms: number;
  token_limit: number;
  tool_streak: number;
  empty_rate: number;
  silence_seconds: number;
  event_retain_days: number;
  text_retain_days: number;
  webhook: string;
};

function emptySettings(): SettingsBody {
  return {
    crash_devices: 3,
    fail_rate: 0.5,
    min_samples: 5,
    turn_p95_ms: 60000,
    first_sentence_p95_ms: 30000,
    token_limit: 100000,
    tool_streak: 5,
    empty_rate: 0.8,
    silence_seconds: 3600,
    event_retain_days: 180,
    text_retain_days: 30,
    webhook: "",
  };
}

function subNav(active: boolean) {
  return cn(
    "block rounded-lg px-3 py-2 text-[#51608f] hover:bg-white/55",
    active && "bg-white font-semibold text-[#4458b8]",
  );
}

function Field({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block text-muted-foreground">
      {label}
      <Input className="mt-1 bg-white" value={value} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function Block({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return (
    <section className="max-w-xl">
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="mt-1 mb-2 text-sm text-muted-foreground">{text}</p>
      <Card className="space-y-3 p-3.5">{children}</Card>
    </section>
  );
}

export function SettingsPage() {
  const { pathname } = useLocation();
  const notifications = pathname.startsWith("/settings/notifications");
  const [form, setForm] = useState<SettingsBody>(emptySettings);
  const [ready, setReady] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setReady(false);
    setMessage("");
    setError("");
    getJson<SettingsBody>("/v1/settings")
      .then((data) => {
        if (!cancelled) {
          setForm(data);
          setReady(true);
        }
      })
      .catch(() => {
        if (!cancelled) setError("读取失败");
      });
    return () => {
      cancelled = true;
    };
  }, [pathname]);

  function setNumber(key: keyof SettingsBody, raw: string) {
    const value = Number(raw);
    setForm((current) => ({ ...current, [key]: Number.isFinite(value) ? value : current[key] }));
  }

  async function save() {
    setMessage("");
    setError("");
    try {
      setForm(await putJson<SettingsBody>("/v1/settings", form));
      setMessage("已保存。下一分钟的清理和告警才用新值。");
    } catch {
      setError("校验失败");
    }
  }

  return (
    <div className="flex min-h-0 flex-1">
      <nav className="w-44 shrink-0 border-r border-white/70 px-2.5 py-4">
        <Link to="/settings" className={subNav(!notifications)}>
          常规
        </Link>
        <Link to="/settings/notifications" className={subNav(notifications)}>
          通知
        </Link>
      </nav>
      <div className="min-w-0 flex-1 overflow-auto px-5 py-4">
        <p className="mb-4 text-muted-foreground">下一分钟的清理和告警才用新值。</p>
        {notifications ? (
          <div className="space-y-6">
            <Block title="Webhook" text="地址空着就不发送。">
              <Field label="地址" value={form.webhook} onChange={(value) => setForm((current) => ({ ...current, webhook: value }))} />
            </Block>
            <Block title="崩溃" text="同一版本一小时内崩溃的设备数达到这个数就告警。">
              <Field label="设备数" value={String(form.crash_devices)} onChange={(value) => setNumber("crash_devices", value)} />
            </Block>
            <Block title="模型失败率" text="某一用途或模型的失败率达到这个比例，且样本不少于最少样本。">
              <Field label="失败率" value={String(form.fail_rate)} onChange={(value) => setNumber("fail_rate", value)} />
              <Field label="最少样本" value={String(form.min_samples)} onChange={(value) => setNumber("min_samples", value)} />
            </Block>
            <Block title="耗时" text="一轮或首句的 p95 达到这些毫秒数，且样本不少于最少样本。">
              <Field label="一轮 p95（毫秒）" value={String(form.turn_p95_ms)} onChange={(value) => setNumber("turn_p95_ms", value)} />
              <Field label="首句 p95（毫秒）" value={String(form.first_sentence_p95_ms)} onChange={(value) => setNumber("first_sentence_p95_ms", value)} />
            </Block>
            <Block title="Token" text="一轮里 prompt 与 completion 之和达到这个上限就告警。">
              <Field label="上限" value={String(form.token_limit)} onChange={(value) => setNumber("token_limit", value)} />
            </Block>
            <Block title="工具连打" text="同一轮里同名工具连续出现达到这个次数就告警。">
              <Field label="次数" value={String(form.tool_streak)} onChange={(value) => setNumber("tool_streak", value)} />
            </Block>
            <Block title="空检索" text="知识库走过但没有正文的比例达到这个值，且样本不少于最少样本。">
              <Field label="比例" value={String(form.empty_rate)} onChange={(value) => setNumber("empty_rate", value)} />
            </Block>
            <Block title="静默" text="同一规则对同一对象在这段时间内不重复发。">
              <Field label="秒数" value={String(form.silence_seconds)} onChange={(value) => setNumber("silence_seconds", value)} />
            </Block>
          </div>
        ) : (
          <Block title="数据保留" text="事件大约保留 180 天，场景和回放大约保留 30 天。这里改的是实际清理用的天数。">
            <Field label="事件天数" value={String(form.event_retain_days)} onChange={(value) => setNumber("event_retain_days", value)} />
            <Field label="正文天数" value={String(form.text_retain_days)} onChange={(value) => setNumber("text_retain_days", value)} />
          </Block>
        )}
        <div className="mt-4 flex items-center gap-3">
          <Button type="button" disabled={!ready} onClick={() => void save()}>
            保存
          </Button>
          {message ? <span className="text-muted-foreground">{message}</span> : null}
          {error ? <span className="text-muted-foreground">{error}</span> : null}
        </div>
      </div>
    </div>
  );
}
