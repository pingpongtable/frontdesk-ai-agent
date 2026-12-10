export type Role = "user" | "assistant" | "staff" | "system";

export interface Source {
  id: string;
  document_id?: string;
  title: string;
  snippet?: string;
}

export interface Card {
  type: string;
  [key: string]: unknown;
}

export interface ChatMessage {
  id: string;
  role: Role;
  text: string;
  sources: Source[];
  cards: Card[];
  intent?: string | null;
  created_at: string | null;
}

export interface WidgetConfig {
  business: string;
  bot_name: string;
  icon: string | null;
  greeting: string;
  languages: { code: string; label: string }[];
  starters: string[];
  emergency_number: string;
}

export interface Session {
  token: string;
  end_user_id: string;
  anonymous_id: string;
  consented: boolean;
  locale: string | null;
}

export type ConversationStatus = "open" | "handed_off" | "closed";

export interface Slot {
  id: string;
  starts_at: string;
  local_time: string;
  local_date: string;
  local_hhmm: string;
  doctor: string;
  languages: string[];
  clinic: string;
  capacity: number;
  remaining: number;
}

export interface PackageOption {
  id: string;
  name: string;
  description: string | null;
  preparation: string | null;
  price: string;
  currency: string;
  duration_minutes: number | null;
}

export interface SendResult {
  reply: ChatMessage | null;
  handoff: boolean;
  status: ConversationStatus;
}

export interface Patient {
  full_name: string | null;
  date_of_birth: string | null;
  gender: string | null;
  phone: string | null;
  email: string | null;
  nationality: string | null;
  passport_number: string | null;
  international: boolean | null;
  saved: boolean;
}

export interface PatientForm {
  full_name: string;
  date_of_birth: string;
  gender: string;
  phone: string;
  email: string;
  nationality: string;
  passport_number: string;
  consent: boolean;
}

export interface AddOnOption {
  id: string;
  name: string;
  price: string;
  reason?: string;
}

export interface HoldCard {
  hold_id: string;
  expires_at: string;
  slot: Slot | null;
  package: string | null;
  package_needs_gender: boolean;
  total: string;
  step: "details" | "add_ons" | "confirm";
  patient: Patient;
  add_ons: AddOnOption[];
  suggestions: AddOnOption[];
}

export interface BookedCard {
  appointment_id: string;
  reference: string;
  status: string;
  slot: Slot | null;
  package: string | null;
  preparation: string | null;
}
