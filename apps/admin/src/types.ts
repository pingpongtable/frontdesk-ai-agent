export type Role = "owner" | "admin" | "agent";

export interface Me {
  id: string;
  email: string;
  full_name: string;
  role: Role;
}

export interface Account extends Me {
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface Source {
  id: string;
  title: string;
  snippet?: string;
}

export interface Card {
  type: string;
  [key: string]: unknown;
}

export interface Message {
  id: string;
  role: "user" | "assistant" | "staff" | "system";
  text: string;
  sources: Source[];
  cards: Card[];
  intent: string | null;
  model: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  latency_ms: number | null;
  created_at: string | null;
}

export type InboxView = "all" | "bot" | "needs_person" | "human" | "closed";

export interface ConversationItem {
  id: string;
  status: string;
  view: InboxView;
  updated_at: string;
  end_user: { id: string; name: string | null; locale: string | null; label: string };
  last_message: { text: string; role: string } | null;
  messages: number;
  ticket: string | null;
  booked: boolean;
  assigned: string | null;
}

export interface ConversationDetail {
  id: string;
  status: string;
  view: InboxView;
  created_at: string;
  assigned: { id: string; name: string } | null;
  end_user: {
    id: string;
    name: string | null;
    email: string | null;
    phone: string | null;
    locale: string | null;
    consented_at: string | null;
  };
  messages: Message[];
  tickets: { id: string; number: string; subject: string; status: string; priority: string; category: string }[];
}

export interface Customer {
  id: string;
  name: string | null;
  email: string | null;
  phone: string | null;
  country: string | null;
  locale: string | null;
  tags: string[];
  notes: string | null;
  date_of_birth?: string | null;
  gender?: string | null;
  nationality?: string | null;
  passport_number?: string | null;
  details_consented_at?: string | null;
  anonymous: boolean;
  consented_at: string | null;
  created_at: string | null;
  last_seen_at: string | null;
  bookings?: number;
  upcoming?: number;
  open_ticket?: boolean;
}

export interface AppointmentRow {
  id: string;
  reference: string;
  status: string;
  starts_at: string;
  local_date: string;
  local_time: string;
  slot_id: string;
  doctor: { id: string; name: string };
  clinic: string;
  customer: { id: string; name: string; locale: string | null; country: string | null; phone: string | null; email: string | null };
  package: { id: string; name: string } | null;
  add_ons: string[];
  total: string;
  source: "chat" | "staff";
  conversation_id: string | null;
  created_by: string | null;
  notes: string | null;
  patient: PatientDetails | null;
}

export interface PatientDetails {
  full_name: string | null;
  date_of_birth: string | null;
  gender: string | null;
  phone: string | null;
  email: string | null;
  nationality: string | null;
  passport_number: string | null;
  international: boolean | null;
}

export interface Slot {
  id: string;
  starts_at: string;
  local_time: string;
  local_date: string;
  local_hhmm: string;
  doctor: string;
  doctor_id: string;
  languages: string[];
  clinic: string;
  capacity: number;
  remaining: number;
}

export interface Package {
  id: string;
  code: string | null;
  name: string;
  description: string | null;
  preparation: string | null;
  eligibility: string | null;
  category: string;
  price: string;
  currency: string;
  duration_minutes: number | null;
  min_age: number | null;
  max_age: number | null;
  gender: "female" | "male" | null;
  is_active: boolean;
}

export interface AddOn {
  id: string;
  code: string | null;
  name: string;
  description: string | null;
  price: string;
  currency: string;
  package_id: string | null;
  min_age: number | null;
  max_age: number | null;
  gender: "female" | "male" | null;
  suggest_reason: string | null;
  is_active: boolean;
}

export interface Clinic {
  id: string;
  name: string;
  address: string | null;
  phone: string | null;
  timezone: string;
  opening_hours: Record<string, [string, string] | null>;
  is_active: boolean;
}

export interface Doctor {
  id: string;
  clinic_id: string;
  name: string;
  specialty: string | null;
  languages: string[];
  is_active: boolean;
}

export interface Schedule {
  id: string;
  doctor_id: string;
  weekday: number;
  start_time: string;
  end_time: string;
  slot_minutes: number;
  capacity_per_slot: number;
}

export interface Closure {
  id: string;
  start_date: string;
  end_date: string;
  reason: string;
  clinic_id: string | null;
  doctor_id: string | null;
}

export interface KbDocument {
  id: string;
  title: string;
  source_type: "text" | "file" | "image" | "url";
  source_uri: string | null;
  file_name: string | null;
  size_bytes: number | null;
  status: "pending" | "processing" | "ready" | "failed";
  error: string | null;
  chunks: number;
  characters: number;
  updated_at: string | null;
}

export interface AgentConfig {
  id: string;
  bot_name: string;
  icon_url: string | null;
  tone: string;
  greeting: string;
  allow_web: boolean;
  primary_model: string;
  fallback_models: string[];
  monthly_token_budget: number | null;
  alert_percent: number;
  starters: string[];
  extra_instructions: string | null;
  allowed_domains: string[];
  handoff_confidence: number;
}

export interface Ticket {
  id: string;
  reference: string;
  number: number;
  subject: string;
  summary: string | null;
  category: string;
  priority: "low" | "medium" | "high";
  status: "open" | "pending_customer" | "resolved" | "closed";
  resolution: string | null;
  customer: string | null;
  assignee: string | null;
  assignee_id: string | null;
  conversation_id: string | null;
  created_at: string;
}

export interface FollowUp {
  id: string;
  type: string;
  status: string;
  due_at: string;
  channel: string;
  message: string | null;
  end_user_id: string | null;
  appointment_id: string | null;
  assignee_id: string | null;
}
