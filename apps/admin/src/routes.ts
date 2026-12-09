export interface AdminRoute {
  path: string;
  label: string;
  description: string;
}

export const routes: AdminRoute[] = [
  { path: "inbox", label: "Inbox", description: "Live and past conversations; take over from the bot." },
  { path: "appointments", label: "Appointments", description: "Bookings by status: pending, confirmed, rescheduled, cancelled, completed, no-show." },
  { path: "schedules", label: "Schedules", description: "Clinics, doctors, weekly schedules and slot capacity." },
  { path: "products", label: "Products", description: "Packages and add-ons with prices and preparation notes." },
  { path: "knowledge-base", label: "Knowledge base", description: "Documents the agent answers from." },
  { path: "users", label: "Users", description: "Customers created from chats." },
  { path: "usage", label: "Usage", description: "Tokens, cost and latency by model and day." },
  { path: "agent-settings", label: "Agent settings", description: "Bot name, icon, tone, greeting, models and token budget." },
  { path: "accounts", label: "Accounts", description: "Staff accounts and roles (owner, admin, agent)." },
];
