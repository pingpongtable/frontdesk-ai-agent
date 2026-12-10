import { useQuery } from "@tanstack/react-query";
import { Fragment, useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import type { WidgetApi } from "./api";
import { Bubble, Typing } from "./components/Bubble";
import { Cards, SlotPicker, type CardActions } from "./components/Cards";
import { Consent } from "./components/Consent";
import { Header } from "./components/Header";
import { SendIcon } from "./components/icons";
import { asLang, startersFor, translate, type Key, type Lang } from "./i18n";
import { LangProvider } from "./I18nContext";
import type { ChatMessage, ConversationStatus, HoldCard, Slot } from "./types";

type Phase = "loading" | "consent" | "chat" | "error";

const POLL_MS = 4000;
// Cards that stay visible in the history; the rest are only interactive on the latest message.
const STATIC_CARDS = new Set(["booked", "cancelled", "ticket"]);

function localMessage(role: ChatMessage["role"], text: string): ChatMessage {
  return {
    id: `local-${Math.random().toString(36).slice(2)}`,
    role,
    text,
    sources: [],
    cards: [],
    created_at: new Date().toISOString(),
  };
}

export function ChatWidget({ api }: { api: WidgetApi }) {
  const config = useQuery({ queryKey: ["widget-config"], queryFn: api.config, retry: 1 });
  const [phase, setPhase] = useState<Phase>("loading");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [status, setStatus] = useState<ConversationStatus>("open");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streaming, setStreaming] = useState<string | null>(null);
  const [waiting, setWaiting] = useState(false);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [picker, setPicker] = useState<{ packageId: string; name: string; slots: Slot[] } | null>(null);
  const [lang, setLang] = useState<Lang>(() => asLang(navigator.language?.slice(0, 2)));
  const t = (key: Key, vars?: Record<string, string | number>) => translate(lang, key, vars);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  useEffect(() => {
    if (config.data) document.title = `Chat with ${config.data.bot_name} — ${config.data.business}`;
  }, [config.data]);
  const listRef = useRef<HTMLOListElement>(null);

  const openChat = useCallback(async () => {
    const convo = await api.openConversation();
    setConversationId(convo.id);
    const history = await api.messages(convo.id);
    setMessages(history.messages);
    setStatus(history.status);
    setPhase("chat");
  }, [api]);

  useEffect(() => {
    let cancelled = false;
    api
      .startSession()
      .then(async (session) => {
        if (cancelled) return;
        if (session.locale) setLang(asLang(session.locale));
        if (session.consented) await openChat();
        else setPhase("consent");
      })
      .catch(() => !cancelled && setPhase("error"));
    return () => {
      cancelled = true;
    };
  }, [api, openChat]);

  // Poll for messages from staff: they can take over at any time, not only after the
  // customer asks for a person. Paused while the bot's own reply is on its way.
  const busyRef = useRef(false);
  busyRef.current = waiting || streaming !== null;
  useEffect(() => {
    if (phase !== "chat" || !conversationId || status === "closed") return;
    const every = status === "handed_off" ? POLL_MS : POLL_MS * 2;
    const timer = setInterval(async () => {
      if (busyRef.current) return;
      try {
        const latest = await api.messages(conversationId);
        if (busyRef.current) return;
        setMessages((current) => (latest.messages.length >= current.filter((m) => !m.id.startsWith("local-")).length ? latest.messages : current));
        setStatus(latest.status);
      } catch {
        /* keep polling */
      }
    }, every);
    return () => clearInterval(timer);
  }, [api, conversationId, status, phase]);

  useEffect(() => {
    listRef.current?.lastElementChild?.scrollIntoView?.({ block: "end" });
  }, [messages, streaming, waiting, picker]);

  const send = useCallback(
    async (text: string, confirm = false) => {
      if (!conversationId || !text.trim()) return;
      setError(null);
      setPicker(null);
      setMessages((m) => [...m, localMessage("user", text)]);
      setWaiting(true);
      let partial = "";
      try {
        const result = await api.send(
          conversationId,
          text,
          (chunk) => {
            partial += chunk;
            setWaiting(false);
            setStreaming(partial);
          },
          { confirm },
        );
        setStreaming(null);
        if (result.reply) setMessages((m) => [...m, result.reply!]);
        setStatus(result.status);
      } catch {
        setStreaming(null);
        setError(translate(lang, "sendFailed"));
      } finally {
        setWaiting(false);
      }
    },
    [api, conversationId, lang],
  );

  const handoff = useCallback(async () => {
    if (!conversationId) return;
    const result = await api.handoff(conversationId);
    if (result.message) setMessages((m) => [...m, result.message!]);
    setStatus(result.status);
  }, [api, conversationId]);

  // A booking step answered: show the updated hold card in place.
  const replaceHold = (hold: HoldCard) =>
    setMessages((all) =>
      all.map((m) => ({
        ...m,
        cards: m.cards.map((c) => (c.type === "hold" && c.hold_id === hold.hold_id ? { type: "hold", ...hold } : c)),
      })),
    );

  const actions: CardActions = {
    pickPackage: async (packageId, name) => {
      const slots = await api.slots(7);
      setPicker({ packageId, name, slots });
    },
    pickSlot: async (slot, packageId) => {
      if (!conversationId) return;
      try {
        const { message } = await api.hold(slot.id, packageId ?? picker?.packageId ?? null, conversationId);
        setPicker(null);
        setMessages((m) => [...m, message]);
      } catch {
        setError(t("slotTaken"));
      }
    },
    saveDetails: async (holdId, details) => {
      const { hold } = await api.saveDetails(holdId, details);
      replaceHold(hold);
    },
    setAddOns: async (holdId, ids) => {
      const { hold } = await api.setAddOns(holdId, ids);
      replaceHold(hold);
    },
    confirmHold: async (holdId) => {
      const { message } = await api.confirm(holdId);
      setMessages((m) => [...m, message]);
    },
    sendText: (text) => void send(text),
    handoff: () => void handoff(),
  };

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text) return;
    setDraft("");
    void send(text);
  }

  const cfg = config.data;
  const staffName =
    status === "handed_off"
      ? ([...messages].reverse().find((m) => m.role === "staff")?.cards.find((c) => c.type === "staff")
          ?.name as string | undefined) ?? null
      : null;
  const busy = waiting || streaming !== null;

  return (
    <LangProvider lang={lang}>
    <div className="flex h-dvh flex-col overflow-hidden bg-surface font-sans sm:mx-auto sm:my-6 sm:h-[780px] sm:max-w-[400px] sm:rounded-[20px] sm:border sm:border-line sm:shadow-[0_16px_40px_rgba(29,24,32,0.14)]">
      <Header
        botName={cfg?.bot_name ?? "Assistant"}
        business={cfg?.business ?? ""}
        online={phase !== "error" && !config.isError}
        staffName={staffName}
      />

      {phase === "loading" && <p className="flex-1 p-4 text-sm text-muted">{t("connecting")}</p>}

      {phase === "error" && (
        <p role="alert" className="m-4 rounded-xl bg-danger-soft p-3 text-sm text-danger">
          {t("unreachable", { number: cfg?.emergency_number ?? "995" })}
        </p>
      )}

      {phase === "consent" && cfg && (
        <Consent
          config={cfg}
          busy={false}
          initial={lang}
          onLanguage={(code) => setLang(asLang(code))}
          onAgree={async (language) => {
            await api.consent(language);
            await openChat();
          }}
        />
      )}

      {phase === "chat" && (
        <>
          <ol ref={listRef} aria-label={t("messages")} aria-live="polite" className="flex flex-1 flex-col gap-3 overflow-y-auto p-4">
            {messages.length === 0 && cfg && (
              <>
                <Bubble message={{ ...localMessage("assistant", cfg.greeting), created_at: null }} />
                <li className="flex flex-wrap gap-2 self-start">
                  {startersFor(lang, cfg.starters).map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => void send(s)}
                      className="min-h-11 rounded-full border border-burgundy-200 bg-white px-3.5 text-sm text-burgundy-800 hover:bg-burgundy-50"
                    >
                      {s}
                    </button>
                  ))}
                </li>
              </>
            )}
            {messages.map((m, i) => {
              const latest = i === messages.length - 1;
              const cards = m.cards.filter((c) => latest || STATIC_CARDS.has(c.type));
              return (
                <Fragment key={m.id}>
                  <Bubble message={m} />
                  {cards.length > 0 && (
                    <li className="flex max-w-[90%] flex-col gap-2 self-start">
                      <Cards cards={cards} actions={actions} />
                    </li>
                  )}
                </Fragment>
              );
            })}
            {picker && (
              <li className="flex max-w-[90%] flex-col gap-2 self-start">
                <span className="text-xs text-muted">{picker.name}</span>
                <SlotPicker slots={picker.slots} packageId={picker.packageId} actions={actions} />
              </li>
            )}
            {waiting && <Typing />}
            {streaming !== null && <Bubble message={localMessage("assistant", streaming)} streaming />}
            {status === "handed_off" && !staffName && (
              <li className="self-center rounded-full bg-canvas px-3 py-1 text-xs text-muted">
                {t("connectingTeam")}
              </li>
            )}
          </ol>

          {error && (
            <p role="alert" className="mx-3 mb-2 rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">
              {error}
            </p>
          )}

          <form onSubmit={onSubmit} className="flex flex-col gap-2 border-t border-line bg-white p-3">
            <div className="flex items-center gap-2">
              <label htmlFor="chat-input" className="sr-only">
                {t("message")}
              </label>
              <input
                id="chat-input"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder={t("placeholder")}
                disabled={status === "closed"}
                className="h-11 min-w-0 flex-1 rounded-xl border-[1.5px] border-line bg-surface px-3.5 text-sm text-ink focus:border-burgundy-500 focus:outline-none"
              />
              <button
                type="submit"
                aria-label={t("send")}
                disabled={busy || !draft.trim()}
                className="flex size-11 items-center justify-center rounded-xl bg-primary text-white disabled:bg-canvas disabled:text-muted"
              >
                <SendIcon />
              </button>
            </div>
            <div className="flex justify-between text-[11px] text-muted">
              <button
                type="button"
                onClick={() => void handoff()}
                disabled={status !== "open"}
                className="underline disabled:no-underline disabled:opacity-60"
              >
                {t("talkToPerson")}
              </button>
              <span>{t("disclaimer", { number: cfg?.emergency_number ?? "995" })}</span>
            </div>
          </form>
        </>
      )}
    </div>
    </LangProvider>
  );
}
