import { useEffect, useState, type FormEvent } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";

import { Shell } from "@/components/Shell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ApiError, getJson, postJson, setUnauthorizedListener } from "@/lib/api";
import { DevicesPage } from "@/pages/DevicesPage";
import { HomePage } from "@/pages/HomePage";
import { IncidentsPage } from "@/pages/IncidentsPage";
import { LogsPage } from "@/pages/LogsPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { EvalPage } from "@/pages/EvalPage";
import { TracePage } from "@/pages/TracePage";
import { TracesPage } from "@/pages/TracesPage";

function Login({ onOk }: { onOk: () => void }) {
  const [token, setToken] = useState("");
  const [failed, setFailed] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setFailed(false);
    try {
      await postJson("/v1/session", { token });
      onOk();
    } catch {
      setFailed(true);
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="mx-auto mt-24 w-80">
      <div className="mb-3 text-lg font-semibold text-[#4458b8]">星见</div>
      <Input type="password" value={token} autoFocus placeholder="查询密钥" onChange={(event) => setToken(event.target.value)} />
      <Button className="mt-3" type="submit">
        进入
      </Button>
      {failed ? <p className="mt-2 text-sm text-muted-foreground">密钥不对</p> : null}
    </form>
  );
}

export function App() {
  const [authed, setAuthed] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    setUnauthorizedListener(() => setAuthed(false));
    getJson("/v1/settings")
      .then(() => setAuthed(true))
      .catch((error: unknown) => {
        if (!(error instanceof ApiError) || error.status !== 401) setAuthed(true);
      })
      .finally(() => setReady(true));
    return () => setUnauthorizedListener(null);
  }, []);

  if (!ready) return null;
  if (!authed) return <Login onOk={() => setAuthed(true)} />;

  return (
    <BrowserRouter>
      <Shell>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/devices" element={<DevicesPage />} />
          <Route path="/incidents" element={<IncidentsPage />} />
          <Route path="/logs" element={<LogsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/settings/notifications" element={<SettingsPage />} />
          <Route path="/eval" element={<EvalPage />} />
          <Route path="/traces" element={<TracesPage />} />
          <Route path="/traces/:traceId" element={<TracePage />} />
        </Routes>
      </Shell>
    </BrowserRouter>
  );
}
