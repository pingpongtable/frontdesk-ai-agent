import type { Role } from "./types";

export interface NavItem {
  path: string;
  label: string;
  roles: Role[];
}

const everyone: Role[] = ["owner", "admin", "agent"];
const managers: Role[] = ["owner", "admin"];

export const NAV: NavItem[] = [
  { path: "inbox", label: "Inbox", roles: everyone },
  { path: "appointments", label: "Appointments", roles: everyone },
  { path: "schedule", label: "Schedule", roles: everyone },
  { path: "packages", label: "Packages", roles: managers },
  { path: "tickets", label: "Tickets", roles: everyone },
  { path: "follow-ups", label: "Follow-ups", roles: everyone },
  { path: "patients", label: "Patients", roles: everyone },
  { path: "knowledge-base", label: "Knowledge base", roles: managers },
  { path: "usage", label: "Usage", roles: managers },
  { path: "models", label: "Models & budget", roles: managers },
  { path: "chat-widget", label: "Chat widget", roles: managers },
  { path: "team", label: "Team & account", roles: everyone },
];
