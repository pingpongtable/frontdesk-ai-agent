import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { App } from "./App";
import { AuthProvider } from "./auth";

type Handler = (url: URL, init: RequestInit) => unknown;

function mockApi(routes: Record<string, Handler>) {
  const calls: { method: string; path: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string, init: RequestInit = {}) => {
      const url = new URL(input);
      const method = init.method ?? "GET";
      calls.push({ method, path: url.pathname, body: init.body ? JSON.parse(String(init.body)) : null });
      const handler = routes[`${method} ${url.pathname}`];
      if (!handler) return new Response(JSON.stringify({ detail: "Not Found" }), { status: 404 });
      const result = handler(url, init);
      return result instanceof Response ? result : new Response(JSON.stringify(result));
    }),
  );
  return calls;
}

function renderAt(path: string) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const me = (role: string) => ({ id: "me", email: "me@example.com", full_name: "Grace Lim", role });

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("admin app", () => {
  it("signs in and lands on the inbox", async () => {
    let signedIn = false;
    mockApi({
      "GET /api/widget/config": () => ({ bot_name: "Jane Doe" }),
      "POST /api/auth/login": () => {
        signedIn = true;
        return { access_token: "token" };
      },
      "GET /api/auth/me": () => (signedIn ? me("owner") : new Response("{}", { status: 401 })),
      "GET /api/conversations": () => ({ counts: { all: 0, bot: 0, needs_person: 2, human: 0, closed: 0 }, items: [] }),
    });
    renderAt("/");
    fireEvent.change(await screen.findByLabelText("Email"), { target: { value: "me@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "secret-pass" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Inbox" })).toBeInTheDocument();
    expect(await screen.findByLabelText("2 waiting for a person")).toBeInTheDocument();
  });

  it("offers owner setup on a fresh install", async () => {
    mockApi({ "GET /api/widget/config": () => new Response(JSON.stringify({ detail: "Run setup first" }), { status: 409 }) });
    renderAt("/");
    expect(await screen.findByRole("heading", { name: "Create the owner account" })).toBeInTheDocument();
  });

  it("shows agents only the sections their role allows", async () => {
    localStorage.setItem("iaa.admin.token", "token");
    mockApi({
      "GET /api/auth/me": () => me("agent"),
      "GET /api/conversations": () => ({ counts: { all: 0, bot: 0, needs_person: 0, human: 0, closed: 0 }, items: [] }),
    });
    renderAt("/inbox");
    const nav = await screen.findByRole("navigation", { name: "Main" });
    await waitFor(() => expect(nav).toHaveTextContent("Appointments"));
    expect(nav).not.toHaveTextContent("Knowledge base");
    expect(nav).not.toHaveTextContent("Models & budget");
  });

  it("takes over a chat and shows answer sources", async () => {
    localStorage.setItem("iaa.admin.token", "token");
    let view = "bot";
    const calls = mockApi({
      "GET /api/auth/me": () => me("owner"),
      "GET /api/conversations": () => ({
        counts: { all: 1, bot: 1, needs_person: 0, human: 0, closed: 0 },
        items: [
          {
            id: "c1",
            status: "open",
            view: "bot",
            updated_at: "2027-01-01T02:00:00Z",
            end_user: { id: "u1", name: "Tan Wei Ling", locale: "zh", label: "Tan Wei Ling" },
            last_message: { text: "需要空腹吗？", role: "user" },
            messages: 2,
            ticket: null,
            booked: false,
            assigned: null,
          },
        ],
      }),
      "GET /api/conversations/c1": () => ({
        id: "c1",
        status: view === "bot" ? "open" : "handed_off",
        view,
        created_at: "2027-01-01T02:00:00Z",
        assigned: view === "human" ? { id: "me", name: "Grace Lim" } : null,
        end_user: { id: "u1", name: "Tan Wei Ling", email: null, phone: null, locale: "zh", consented_at: null },
        tickets: [],
        messages: [
          { id: "m1", role: "user", text: "需要空腹吗？", sources: [], cards: [], intent: null, model: null, prompt_tokens: 0, completion_tokens: 0, latency_ms: null, created_at: "2027-01-01T02:00:00Z" },
          {
            id: "m2",
            role: "assistant",
            text: "需要空腹10小时。",
            sources: [{ id: "s1", title: "Fasting before your screening", snippet: "Fast for 10 hours" }],
            cards: [],
            intent: "knowledge",
            model: "anthropic/claude-haiku-4.5",
            prompt_tokens: 250,
            completion_tokens: 40,
            latency_ms: 1100,
            created_at: "2027-01-01T02:00:01Z",
          },
        ],
      }),
      "POST /api/conversations/c1/takeover": () => {
        view = "human";
        return { status: "handed_off", view };
      },
    });
    renderAt("/inbox/c1");
    const chat = await screen.findByRole("region", { name: "Conversation" });
    expect(await within(chat).findByText("Fasting before your screening")).toBeInTheDocument();
    expect(within(chat).getByText(/anthropic\/claude-haiku-4\.5 · 1\.1 s · 290 tokens/)).toBeInTheDocument();
    expect(within(chat).getByLabelText("Reply")).toBeDisabled();
    fireEvent.click(within(chat).getByRole("button", { name: "Take over" }));
    expect(await within(chat).findByRole("button", { name: "Hand back to bot" })).toBeInTheDocument();
    expect(within(chat).getByLabelText("Reply")).toBeEnabled();
    expect(calls.some((c) => c.method === "POST" && c.path === "/api/conversations/c1/takeover")).toBe(true);
  });
});

describe("knowledge base detail", () => {
  it("shows text, chunks, citations and downloads the original with the staff token", async () => {
    localStorage.setItem("iaa.admin.token", "token");
    const created = vi.fn(() => "blob:x");
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: created, revokeObjectURL: vi.fn() }));
    const calls = mockApi({
      "GET /api/auth/me": () => me("admin"),
      "GET /api/conversations": () => ({ counts: { needs_person: 0 }, items: [] }),
      "GET /api/kb/documents/k1": () => ({
        id: "k1", title: "Payment FAQ", source_type: "file", source_uri: null, file_name: "payment.pdf",
        size_bytes: 20480, mime_type: "application/pdf", status: "ready", error: null, chunks: 2, characters: 900,
        updated_at: "2027-01-01T00:00:00Z", created_at: "2027-01-01T00:00:00Z", content: "We accept PayNow.",
        has_original: true, uploaded_by: "Grace Lim",
        chunks_detail: [{ index: 0, preview: "We accept PayNow.", characters: 17, tokens: 4, indexed: true }],
        cited_in: [{ conversation_id: "c9", message_id: "m9", answer: "Yes, PayNow works.", created_at: "2027-01-02T00:00:00Z" }],
      }),
      "GET /api/kb/documents/k1/download": () =>
        new Response("%PDF", { headers: { "content-disposition": "attachment; filename*=UTF-8''payment.pdf" } }),
    });
    renderAt("/knowledge-base/k1");
    expect(await screen.findByRole("heading", { name: "Payment FAQ" })).toBeInTheDocument();
    const details = screen.getByRole("heading", { name: "Details" }).closest("section")!;
    expect(within(details).getByText("Grace Lim")).toBeInTheDocument();
    expect(within(details).getByText(/1 of 2 chunks searchable/)).toBeInTheDocument();
    expect(screen.getAllByText("We accept PayNow.").length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: /Yes, PayNow works/ })).toHaveAttribute("href", "/inbox/c9");
    fireEvent.click(screen.getByRole("button", { name: "Download original" }));
    await waitFor(() => expect(created).toHaveBeenCalled());
    expect(calls.some((c) => c.path === "/api/kb/documents/k1/download")).toBe(true);
  });
});
