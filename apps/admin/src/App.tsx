import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router";
import { useAuth } from "./auth";
import { Layout } from "./components/Layout";
import { NAV } from "./nav";
import { Appointments } from "./pages/Appointments";
import { ChatWidgetSettings } from "./pages/ChatWidgetSettings";
import { FollowUps } from "./pages/FollowUps";
import { Inbox } from "./pages/Inbox";
import { KnowledgeBase } from "./pages/KnowledgeBase";
import { KnowledgeBaseDetail } from "./pages/KnowledgeBaseDetail";
import { Login } from "./pages/Login";
import { Models } from "./pages/Models";
import { Packages } from "./pages/Packages";
import { PatientDetail, Patients } from "./pages/Patients";
import { ScheduleView } from "./pages/Schedule";
import { Team } from "./pages/Team";
import { Tickets } from "./pages/Tickets";
import { Usage } from "./pages/Usage";

function Guard({ path, children }: { path: string; children: ReactNode }) {
  const { can } = useAuth();
  const item = NAV.find((n) => n.path === path);
  if (item && !can(...item.roles)) return <p className="text-sm text-muted">Your role can&apos;t open this page.</p>;
  return <>{children}</>;
}

export function App() {
  const { me, loading } = useAuth();
  if (loading) return <p className="p-8 text-sm text-muted">Loading…</p>;
  if (!me) {
    return (
      <Routes>
        <Route path="*" element={<Login />} />
      </Routes>
    );
  }
  const pages: [string, ReactNode][] = [
    ["inbox", <Inbox />],
    ["inbox/:conversationId", <Inbox />],
    ["appointments", <Appointments />],
    ["schedule", <ScheduleView />],
    ["packages", <Packages />],
    ["tickets", <Tickets />],
    ["follow-ups", <FollowUps />],
    ["patients", <Patients />],
    ["patients/:userId", <PatientDetail />],
    ["knowledge-base", <KnowledgeBase />],
    ["knowledge-base/:docId", <KnowledgeBaseDetail />],
    ["usage", <Usage />],
    ["models", <Models />],
    ["chat-widget", <ChatWidgetSettings />],
    ["team", <Team />],
  ];
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/inbox" replace />} />
        {pages.map(([path, element]) => (
          <Route key={path} path={path} element={<Guard path={path.split("/")[0]}>{element}</Guard>} />
        ))}
        <Route path="*" element={<p className="text-sm text-muted">Page not found.</p>} />
      </Route>
    </Routes>
  );
}
