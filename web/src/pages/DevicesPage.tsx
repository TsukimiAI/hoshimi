import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getJson, type DeviceRow } from "@/lib/api";
import { fmtTime } from "@/lib/format";
import { readCache, writeCache } from "@/lib/pageCache";

type DeviceCache = { devices: DeviceRow[] };

export function DevicesPage() {
  const navigate = useNavigate();
  const cached = readCache<DeviceCache>("devices");
  const [devices, setDevices] = useState<DeviceRow[] | null>(cached?.devices ?? null);
  const [error, setError] = useState("");

  async function load() {
    setError("");
    try {
      const data = await getJson<{ devices: DeviceRow[] }>("/v1/devices");
      setDevices(data.devices);
      writeCache("devices", { devices: data.devices });
    } catch {
      setDevices(null);
      setError("读取失败");
    }
  }

  useEffect(() => {
    if (!readCache<DeviceCache>("devices")) void load();
  }, []);

  return (
    <div className="flex-1 overflow-auto px-5 py-4">
      <div className="mb-3">
        <Button type="button" onClick={() => void load()}>
          查看
        </Button>
      </div>
      {error ? <p className="mb-3 text-muted-foreground">{error}</p> : null}
      {(devices ?? []).map((device) => (
        <section key={device.deviceId} className="mb-8">
          <button
            type="button"
            className="mb-2 text-left"
            onClick={() => navigate(`/traces?deviceId=${encodeURIComponent(device.deviceId)}`)}
          >
            <span className="font-semibold">{device.deviceId}</span>
            <span className="ml-3 text-sm text-muted-foreground">{fmtTime(device.lastAt)}</span>
          </button>
          <Table>
            <TableHeader>
              <TableRow>
                {["会话名", "会话号", "最近", "调用链"].map((column) => (
                  <TableHead key={column}>{column}</TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {device.sessions.map((session) => (
                <TableRow
                  key={session.sessionId}
                  className="cursor-pointer"
                  onClick={() =>
                    navigate(
                      `/traces?deviceId=${encodeURIComponent(device.deviceId)}&sessionId=${encodeURIComponent(session.sessionId)}`,
                    )
                  }
                >
                  <TableCell>{session.name}</TableCell>
                  <TableCell>{session.sessionId}</TableCell>
                  <TableCell>{fmtTime(session.lastAt)}</TableCell>
                  <TableCell>{session.traces}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </section>
      ))}
    </div>
  );
}
