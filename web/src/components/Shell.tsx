import { type ReactNode, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { Input } from "@/components/ui/input";
import { readToken, writeToken } from "@/lib/api";
import { cn } from "@/lib/utils";

function navClass(active: boolean) {
  return cn(
    "relative block rounded-lg px-3 py-2 text-[#51608f] hover:bg-white/55",
    active && "bg-white text-[#4458b8] before:absolute before:top-2 before:bottom-2 before:left-1 before:w-[3px] before:rounded-full before:bg-[#4d6ef5]",
  );
}

function pageTitle(pathname: string) {
  if (pathname.startsWith("/settings")) return "设置";
  if (pathname.startsWith("/traces")) return "调用链";
  if (pathname.startsWith("/incidents")) return "异常";
  if (pathname.startsWith("/logs")) return "日志";
  return "总览";
}

export function Shell({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const onTrace = pathname.startsWith("/traces");
  const onIncidents = pathname.startsWith("/incidents");
  const onLogs = pathname.startsWith("/logs");
  const onSettings = pathname.startsWith("/settings");
  const [token, setToken] = useState(readToken);

  return (
    <div className="flex h-full">
      <aside className="flex w-44 shrink-0 flex-col border-r border-white/70 bg-white/60 px-2.5 py-4 backdrop-blur-md">
        <div className="px-2.5 pb-4 text-lg font-semibold tracking-tight text-[#4458b8]">星见</div>
        <Link to="/" className={navClass(!onTrace && !onIncidents && !onLogs && !onSettings)}>
          总览
        </Link>
        <Link to="/traces" className={navClass(onTrace)}>
          调用链
        </Link>
        <Link to="/incidents" className={navClass(onIncidents)}>
          异常
        </Link>
        <Link to="/logs" className={navClass(onLogs)}>
          日志
        </Link>
        <Link to="/settings" className={cn(navClass(onSettings), "mt-auto")}>
          设置
        </Link>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 items-center justify-between border-b border-white/70 bg-white/40 px-4 backdrop-blur-md">
          <div className="text-base font-semibold">{pageTitle(pathname)}</div>
          <Input
            type="password"
            placeholder="管理密钥"
            autoComplete="off"
            className="w-56"
            value={token}
            onChange={(event) => setToken(event.target.value)}
            onBlur={() => writeToken(token)}
          />
        </header>
        {children}
      </div>
    </div>
  );
}
