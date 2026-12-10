import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { WidgetApi } from "./api";
import { ChatWidget } from "./ChatWidget";
import type { ChatMessage, Slot } from "./types";

const config = {
  business: "Prominence Hospital",
  bot_name: "Jane Doe",
  icon: null,
  greeting: "Hi, I'm Jane Doe.",
  languages: [
    { code: "en", label: "English" },
    { code: "zh", label: "中文" },
    { code: "ms", label: "Bahasa Melayu" },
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

const patient = {
  full_name: null,
  date_of_birth: null,
  gender: null,
  phone: null,
  email: null,
  nationality: null,
  passport_number: null,
  international: null,
  saved: false,
};

function holdCard(step: "details" | "add_ons" | "confirm") {
  return {
    hold_id: "h1",
    expires_at: "2027-01-01T02:10:00Z",
    slot,
    package: "Essential Health Screening",
    package_needs_gender: false,
    total: "SGD 188.00",
    step,
    patient: step === "details" ? patient : { ...patient, full_name: "Dewi Lestari", saved: true },
    add_ons: [],
    suggestions: step === "add_ons" ? [{ id: "ao1", name: "Vitamin D test", price: "SGD 45.00", reason: "Common deficiency" }] : [],
  };
}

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
      message: msg({ text: "Holding it for 10 minutes.", cards: [{ type: "hold", ...holdCard("details") }] }),
    })),
    saveDetails: vi.fn(async () => ({ hold: holdCard("add_ons") })),
    setAddOns: vi.fn(async (_id: string, ids: string[]) => ({
      hold: { ...holdCard("confirm"), add_ons: ids.length ? [{ id: "ao1", name: "Vitamin D test", price: "SGD 45.00" }] : [], total: ids.length ? "SGD 233.00" : "SGD 188.00" },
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
    fireEvent.click(screen.getByRole("button", { name: "同意并开始聊天" }));
    await waitFor(() => expect(api.consent).toHaveBeenCalledWith("zh"));
    expect(await screen.findByText("Hi, I'm Jane Doe.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("消息"), { target: { value: "Do I need to fast?" } });
    fireEvent.click(screen.getByRole("button", { name: "发送消息" }));
    const list = screen.getByRole("list", { name: "聊天记录" });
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

    // Step 1: patient details, with PDPA consent before anything is saved.
    fireEvent.change(await screen.findByLabelText("Full name (as on your ID)"), { target: { value: "Dewi Lestari" } });
    fireEvent.change(screen.getByLabelText("Date of birth"), { target: { value: "1985-06-01" } });
    fireEvent.change(screen.getByLabelText("Phone (with country code)"), { target: { value: "+62 811 0000 0005" } });
    fireEvent.change(screen.getByLabelText("Nationality"), { target: { value: "Indonesian" } });
    expect(screen.getByLabelText(/Passport number/)).toBeRequired(); // international patient
    fireEvent.change(screen.getByLabelText(/Passport number/), { target: { value: "E1234567" } });
    const next = screen.getByRole("button", { name: "Continue" });
    expect(next).toBeDisabled();
    fireEvent.click(screen.getByLabelText(/I agree to Prominence storing/));
    fireEvent.click(next);
    await waitFor(() => expect(api.saveDetails).toHaveBeenCalled());
    expect(vi.mocked(api.saveDetails).mock.calls[0][1]).toMatchObject({ full_name: "Dewi Lestari", passport_number: "E1234567", consent: true });

    // Step 2: optional add-ons with a reason and price.
    fireEvent.click(await screen.findByRole("button", { name: /Vitamin D test/ }));
    expect(screen.getByText("Common deficiency")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Add and continue" }));
    await waitFor(() => expect(api.setAddOns).toHaveBeenCalledWith("h1", ["ao1"]));

    // Step 3: summary and confirm.
    expect(await screen.findByText("SGD 233.00")).toBeInTheDocument();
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

describe("widget languages", () => {
  it("switches the interface to the language picked on the consent screen", async () => {
    const api = fakeApi();
    renderWidget(api);
    fireEvent.click(await screen.findByRole("button", { name: "Bahasa Melayu" }));
    expect(screen.getByRole("heading", { name: "Sebelum kita berbual" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Setuju dan mula berbual" }));
    expect(await screen.findByPlaceholderText("Taip mesej…")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Bercakap dengan staf" })).toBeInTheDocument();
    expect(screen.getByText(/Tiada nasihat perubatan/)).toBeInTheDocument();
  });

  it("uses the language saved on the session and translates the default starters", async () => {
    const api = fakeApi({
      config: vi.fn(async () => ({ ...config, starters: ["Book a health screening", "Compare packages", "Can I use MediSave?"] })),
      startSession: vi.fn(async () => ({ token: "t", end_user_id: "u", anonymous_id: "a", consented: true, locale: "ta" })),
    });
    renderWidget(api);
    expect(await screen.findByRole("button", { name: "உடல் பரிசோதனைக்கு முன்பதிவு" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "ஊழியருடன் பேசுங்கள்" })).toBeInTheDocument();
  });
});

describe("translations", () => {
  it("defines every label in every language", async () => {
    const { DICTS, LANGS } = await import("./i18n");
    const keys = Object.keys(DICTS.en).sort();
    for (const lang of LANGS) {
      expect(Object.keys(DICTS[lang]).sort()).toEqual(keys);
      for (const key of keys) expect(DICTS[lang][key as keyof typeof DICTS.en]).not.toBe("");
    }
  });
});

describe("older hold cards", () => {
  it("shows a hold card without patient or step fields instead of crashing", async () => {
    const api = fakeApi({
      startSession: vi.fn(async () => ({ token: "t", end_user_id: "u", anonymous_id: "a", consented: true, locale: "en" })),
      messages: vi.fn(async () => ({
        status: "open" as const,
        messages: [
          msg({
            text: "Holding it for 10 minutes.",
            cards: [{ type: "hold", hold_id: "old", expires_at: "2027-01-01T02:10:00Z", slot, package: "Essential Health Screening", total: "SGD 188.00" }],
          }),
        ],
      })),
    });
    renderWidget(api);
    expect(await screen.findByText("SGD 188.00")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm booking" })).toBeInTheDocument();
  });
});
