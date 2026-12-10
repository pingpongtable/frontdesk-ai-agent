import { readSse } from "./sse";
import type {
  BookedCard,
  ChatMessage,
  ConversationStatus,
  HoldCard,
  PackageOption,
  PatientForm,
  SendResult,
  Session,
  Slot,
  WidgetConfig,
} from "./types";

export interface WidgetApi {
  config(): Promise<WidgetConfig>;
  startSession(): Promise<Session>;
  consent(language: string): Promise<void>;
  openConversation(): Promise<{ id: string; status: ConversationStatus }>;
  messages(conversationId: string): Promise<{ status: ConversationStatus; messages: ChatMessage[] }>;
  send(
    conversationId: string,
    text: string,
    onDelta: (chunk: string) => void,
    options?: { confirm?: boolean },
  ): Promise<SendResult>;
  handoff(conversationId: string): Promise<{ status: ConversationStatus; message: ChatMessage | null }>;
  packages(): Promise<PackageOption[]>;
  slots(days?: number): Promise<Slot[]>;
  hold(
    slotId: string,
    packageId: string | null,
    conversationId: string,
  ): Promise<{ hold: HoldCard; message: ChatMessage }>;
  confirm(holdId: string): Promise<{ appointment: BookedCard; message: ChatMessage }>;
  saveDetails(holdId: string, details: PatientForm | { use_saved: true }): Promise<{ hold: HoldCard }>;
  setAddOns(holdId: string, addOnIds: string[]): Promise<{ hold: HoldCard }>;
}

const ANON_KEY = "iaa.anonymous_id";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    /** FastAPI "detail": a string, or field -> message for form errors. */
    public readonly detail: unknown = message,
  ) {
    super(message);
  }
}

export function createWidgetApi(baseUrl: string, storage: Storage | null = globalThis.localStorage ?? null): WidgetApi {
  let token: string | null = null;

  async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    headers.set("Accept", headers.get("Accept") ?? "application/json");
    if (init.body) headers.set("Content-Type", "application/json");
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const res = await fetch(`${baseUrl}${path}`, { ...init, headers });
    if (!res.ok) {
      let detail: unknown = res.statusText;
      try {
        detail = (await res.json()).detail ?? detail;
      } catch {
        /* not JSON */
      }
      throw new ApiError(res.status, typeof detail === "string" ? detail : "Please check the form", detail);
    }
    return (await res.json()) as T;
  }

  const post = <T,>(path: string, body: unknown = {}) =>
    call<T>(path, { method: "POST", body: JSON.stringify(body) });

  return {
    config: () => call<WidgetConfig>("/api/widget/config"),
    async startSession() {
      const session = await post<Session>("/api/widget/sessions", {
        anonymous_id: storage?.getItem(ANON_KEY) ?? null,
      });
      token = session.token;
      storage?.setItem(ANON_KEY, session.anonymous_id);
      return session;
    },
    consent: async (language) => {
      await post("/api/widget/consent", { language });
    },
    openConversation: () => post("/api/widget/conversations"),
    messages: (id) => call(`/api/widget/conversations/${id}/messages`),
    async send(id, text, onDelta, options = {}) {
      const res = await fetch(`${baseUrl}/api/widget/conversations/${id}/messages`, {
        method: "POST",
        headers: {
          Accept: "text/event-stream",
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ text, confirm: options.confirm ?? false }),
      });
      if (!res.ok || !res.body) throw new ApiError(res.status, "Message could not be sent");
      let result: SendResult = { reply: null, handoff: false, status: "open" };
      for await (const { event, data } of readSse(res.body)) {
        if (event === "delta") onDelta((data as { text: string }).text);
        if (event === "done") result = data as SendResult;
      }
      return result;
    },
    handoff: (id) => post(`/api/widget/conversations/${id}/handoff`),
    packages: () => call("/api/widget/packages"),
    slots: (days = 7) => call(`/api/widget/slots?days=${days}`),
    hold: (slotId, packageId, conversationId) =>
      post("/api/widget/holds", {
        slot_id: slotId,
        package_id: packageId,
        conversation_id: conversationId,
      }),
    confirm: (holdId) => post(`/api/widget/holds/${holdId}/confirm`, {}),
    saveDetails: (holdId, details) => call(`/api/widget/holds/${holdId}/details`, { method: "PUT", body: JSON.stringify(details) }),
    setAddOns: (holdId, addOnIds) => call(`/api/widget/holds/${holdId}/add-ons`, { method: "PUT", body: JSON.stringify({ add_on_ids: addOnIds }) }),
  };
}
