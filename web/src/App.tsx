import { BrowserRouter, Route, Routes } from "react-router-dom";

import { Shell } from "@/components/Shell";
import { DevicesPage } from "@/pages/DevicesPage";
import { HomePage } from "@/pages/HomePage";
import { IncidentsPage } from "@/pages/IncidentsPage";
import { LogsPage } from "@/pages/LogsPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { TracePage } from "@/pages/TracePage";
import { TracesPage } from "@/pages/TracesPage";

export function App() {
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
          <Route path="/traces" element={<TracesPage />} />
          <Route path="/traces/:traceId" element={<TracePage />} />
        </Routes>
      </Shell>
    </BrowserRouter>
  );
}
