import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { WidgetApi } from "./api";
import { ChatWidget } from "./ChatWidget";
import type { ChatMessage, Slot } from "./types";

const config = {
  business: "Prominence Hospital",
  bot_name: "Mira",
  icon: null,
  greeting: "Hi, I'm Mira.",
  languages: [
    { code: "en", label: "English" },
    { code: "zh", label: "中文" },
  ],
  starters: ["Book a health screening"],
  emergency_number: "995",
};

const msg = (over: Partial<ChatMessage>): ChatMessage => ({
  id: Math.random().toString(),
  role: "assistant",
  text: "",
  sources: [],
  cards: [],
  created_at: "2027-01-01T02:00:00Z",
  ...over,
});

const slot: Slot = {
  id: "slot-1",
  starts_at: "2027-01-05T00:00:00Z",
  local_time: "Tue 5 Jan, 8:00 AM",
  local_date: "2027-01-05",
  local_hhmm: "08:00",
  doctor: "Dr Tan",
  languages: ["en"],
  clinic: "Main Wing",
  capacity: 2,
  remaining: 2,
};

function fakeApi(overrides: Partial<WidgetApi> = {}): WidgetApi {
  return {
    config: vi.fn(async () => config),
    startSession: vi.fn(async () => ({
      token: "t",
      end_user_id: "u",
      anonymous_id: "a",
      consented: false,
      locale: null,
    })),
    consent: vi.fn(async () => {}),
    openConversation: vi.fn(async () => ({ id: "c1", status: "open" as const })),
    messages: vi.fn(async () => ({ status: "open" as const, messages: [] })),
    send: vi.fn(async (_id: string, _text: string, onDelta: (s: string) => void) => {
      onDelta("Fast for ");
      onDelta("10 hours.");
      return {
        reply: msg({
          text: "Fast for 10 hours.",
          sources: [{ id: "s1", title: "Fasting before your screening" }],
        }),
        handoff: false,
        status: "open" as const,
      };
    }),
    handoff: vi.fn(async () => ({
      status: "handed_off" as const,
      message: msg({ text: "Connecting you with our team." }),
    })),
    packages: vi.fn(async () => []),
    slots: vi.fn(async () => [slot]),
    hold: vi.fn(async () => ({
      hold: {} as never,
      message: msg({
        text: "Holding it for 10 minutes.",
        cards: [
          {
            type: "hold",
            hold_id: "h1",
            expires_at: "2027-01-01T02:10:00Z",
            slot,
            package: "Essential Health Screening",
            total: "SGD 188.00",
          },
        ],
      }),
    })),
    confirm: vi.fn(async () => ({
      appointment: {} as never,
      message: msg({
        text: "You're booked.",
        cards: [
          {
            type: "booked",
            appointment_id: "a1",
            reference: "PH-1234",
            status: "confirmed",
            slot,
            package: "Essential Health Screening",
            preparation: "Fast for 10 hours.",
          },
        ],
      }),
    })),
    ...overrides,
  };
}

function renderWidget(api: WidgetApi) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ChatWidget api={api} />
    </QueryClientProvider>,
  );
}

describe("chat widget", () => {
  it("asks for PDPA consent with a language, then streams an answer with its source", async () => {
    const api = fakeApi();
    renderWidget(api);
    fireEvent.click(await screen.findByRole("button", { name: "中文" }));
    fireEvent.click(screen.getByRole("button", { name: "Agree and start chatting" }));
    await waitFor(() => expect(api.consent).toHaveBeenCalledWith("zh"));
    expect(await screen.findByText("Hi, I'm Mira.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Message"), { target: { value: "Do I need to fast?" } });
    fireEvent.click(screen.getByRole("button", { name: "Send message" }));
    const list = screen.getByRole("list", { name: "Messages" });
    expect(await within(list).findByText("Fasting before your screening")).toBeInTheDocument();
    expect(within(list).getByText("Fast for 10 hours.")).toBeInTheDocument();
    expect(api.send).toHaveBeenCalledWith("c1", "Do I need to fast?", expect.any(Function), { confirm: false });
  });

  it("books through the slot picker, hold summary and confirm", async () => {
    const api = fakeApi({
      startSession: vi.fn(async () => ({
        token: "t",
        end_user_id: "u",
        anonymous_id: "a",
        consented: true,
        locale: "en",
      })),
      messages: vi.fn(async () => ({
        status: "open" as const,
        messages: [
          msg({
            text: "Which package would you like?",
            cards: [
              {
                type: "packages",
                packages: [{ id: "p1", name: "Essential Health Screening", price: "SGD 188.00", description: "" }],
              },
            ],
          }),
        ],
      })),
    });
    renderWidget(api);
    fireEvent.click(await screen.findByRole("button", { name: /Essential Health Screening/ }));
    fireEvent.click(await screen.findByRole("button", { name: /08:00/ }));
    await waitFor(() => expect(api.hold).toHaveBeenCalledWith("slot-1", "p1", "c1"));
    expect(await screen.findByText("SGD 188.00")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Confirm booking" }));
    expect(await screen.findByText(/PH-1234/)).toBeInTheDocument();
    expect(api.confirm).toHaveBeenCalledWith("h1");
  });

  it("hands the chat to a person", async () => {
    const api = fakeApi({
      startSession: vi.fn(async () => ({ token: "t", end_user_id: "u", anonymous_id: "a", consented: true, locale: "en" })),
    });
    renderWidget(api);
    fireEvent.click(await screen.findByRole("button", { name: "Talk to a person" }));
    expect(await screen.findByText("Connecting you with our team.")).toBeInTheDocument();
    expect(screen.getByText(/Connecting you to the patient service team/)).toBeInTheDocument();
  });
});
