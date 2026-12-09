import { Button, cn } from "@workspace/ui";
import { useMemo, useState } from "react";
import { useT } from "../I18nContext";
import type { BookedCard, Card, HoldCard, Slot } from "../types";
import { CheckIcon } from "./icons";

export interface CardActions {
  pickPackage: (packageId: string, name: string) => void;
  pickSlot: (slot: Slot, packageId: string | null) => Promise<void>;
  confirmHold: (holdId: string) => Promise<void>;
  sendText: (text: string) => void;
  handoff: () => void;
}

const box = "flex flex-col gap-3 rounded-2xl border border-line bg-white p-3.5";
const label = "text-xs font-semibold uppercase tracking-wide text-muted";

function PackagesCard({ card, actions }: { card: Card; actions: CardActions }) {
  const t = useT();
  const packages = (card.packages as { id: string; name: string; price: string; description: string }[]) ?? [];
  return (
    <div className={box}>
      <span className={label}>{t("choosePackage")}</span>
      <ul className="flex flex-col gap-2">
        {packages.map((p) => (
          <li key={p.id}>
            <button
              type="button"
              onClick={() => actions.pickPackage(p.id, p.name)}
              className="flex min-h-11 w-full items-center justify-between gap-3 rounded-xl border border-line bg-surface px-3 py-2 text-left hover:border-burgundy-300"
            >
              <span className="flex flex-col">
                <span className="text-sm font-semibold text-ink">{p.name}</span>
                <span className="line-clamp-1 text-xs text-muted">{p.description}</span>
              </span>
              <span className="flex-none text-sm font-semibold text-burgundy-800">{p.price}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function SlotPicker({
  slots,
  packageId,
  actions,
}: {
  slots: Slot[];
  packageId: string | null;
  actions: CardActions;
}) {
  const t = useT();
  const days = useMemo(() => {
    const byDay = new Map<string, Slot[]>();
    for (const s of slots) byDay.set(s.local_date, [...(byDay.get(s.local_date) ?? []), s]);
    return [...byDay.entries()];
  }, [slots]);
  const [day, setDay] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);
  if (!days.length) return <p className="text-sm text-muted">{t("noTimes")}</p>;
  const current = days[Math.min(day, days.length - 1)][1];
  return (
    <div className={box}>
      <span className={label}>{t("dateTime")}</span>
      <div role="tablist" aria-label={t("day")} className="flex gap-1.5 overflow-x-auto">
        {days.map(([date], i) => {
          const d = new Date(`${date}T00:00:00`);
          return (
            <button
              key={date}
              role="tab"
              type="button"
              aria-selected={i === day}
              onClick={() => setDay(i)}
              className={cn(
                "min-h-11 flex-none rounded-lg border px-3 text-sm",
                i === day ? "border-primary bg-primary text-white" : "border-line bg-surface text-ink",
              )}
            >
              {d.toLocaleDateString([], { weekday: "short", day: "numeric" })}
            </button>
          );
        })}
      </div>
      <ul className="grid grid-cols-3 gap-1.5">
        {current.map((s) => (
          <li key={s.id}>
            <button
              type="button"
              disabled={s.remaining === 0 || busy !== null}
              onClick={async () => {
                setBusy(s.id);
                try {
                  await actions.pickSlot(s, packageId);
                } finally {
                  setBusy(null);
                }
              }}
              className="flex min-h-11 w-full flex-col items-center justify-center rounded-lg border border-line bg-surface py-1 text-sm text-ink hover:border-burgundy-300 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <span className="font-medium">{s.local_hhmm}</span>
              <span className="text-[11px] text-muted">{s.remaining === 0 ? t("full") : t("left", { n: s.remaining })}</span>
            </button>
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted">{current[0]?.clinic}</p>
    </div>
  );
}

function Row({ k, v }: { k: string; v: string | null | undefined }) {
  if (!v) return null;
  return (
    <div className="flex justify-between gap-4 text-sm">
      <dt className="text-muted">{k}</dt>
      <dd className="text-right font-medium text-ink">{v}</dd>
    </div>
  );
}

function HoldSummary({ hold, actions }: { hold: HoldCard; actions: CardActions }) {
  const t = useT();
  const [state, setState] = useState<"idle" | "busy" | "error">("idle");
  const until = new Date(hold.expires_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return (
    <div className={box}>
      <span className={label}>{t("checkBooking")}</span>
      <dl className="flex flex-col gap-1.5">
        <Row k={t("package")} v={hold.package} />
        <Row k={t("date")} v={hold.slot ? `${hold.slot.local_time} · ${t("heldUntil", { time: until })}` : null} />
        <Row k={t("doctor")} v={hold.slot?.doctor} />
        <Row k={t("where")} v={hold.slot?.clinic} />
        <Row k={t("total")} v={hold.total} />
      </dl>
      {state === "error" && (
        <p role="alert" className="rounded-lg bg-danger-soft px-3 py-2 text-sm text-danger">
          {t("holdExpired")}
        </p>
      )}
      <Button
        className="min-h-11"
        disabled={state === "busy"}
        onClick={async () => {
          setState("busy");
          try {
            await actions.confirmHold(hold.hold_id);
            setState("idle");
          } catch {
            setState("error");
          }
        }}
      >
        {t("confirmBooking")}
      </Button>
    </div>
  );
}

function Booked({ card }: { card: BookedCard }) {
  const t = useT();
  return (
    <div className={box}>
      <span className="flex items-center gap-2 text-sm font-semibold text-success">
        <CheckIcon /> {card.status === "cancelled" ? t("cancelled") : t("booked")} · {card.reference}
      </span>
      <dl className="flex flex-col gap-1.5">
        <Row k={t("package")} v={card.package} />
        <Row k={t("when")} v={card.slot?.local_time} />
        <Row k={t("where")} v={card.slot?.clinic} />
      </dl>
      {card.preparation && <p className="text-sm text-muted">{card.preparation}</p>}
    </div>
  );
}

function Ticket({ card }: { card: Card }) {
  const t = useT();
  return (
    <div className={box}>
      <span className="inline-flex w-fit rounded-full bg-tag px-2.5 py-0.5 text-xs font-medium text-tag-foreground">
        {t("ticket", { number: String(card.number) })}
      </span>
      <dl className="flex flex-col gap-1.5">
        <Row k={t("issue")} v={card.subject as string} />
        <Row k={t("team")} v={card.category === "billing" ? t("billingTeam") : t("patientServices")} />
        <Row k={t("weReply")} v={t("within", { time: card.reply_within as string })} />
        <Row k={t("contact")} v={card.contact as string | null} />
      </dl>
    </div>
  );
}

function ActionButtons({ buttons }: { buttons: { label: string; onClick: () => void; primary?: boolean }[] }) {
  return (
    <div className="flex flex-wrap gap-2">
      {buttons.map((b) => (
        <Button key={b.label} variant={b.primary ? "primary" : "secondary"} className="min-h-11" onClick={b.onClick}>
          {b.label}
        </Button>
      ))}
    </div>
  );
}

export function Cards({ cards, actions }: { cards: Card[]; actions: CardActions }) {
  const t = useT();
  return (
    <>
      {cards.map((card, i) => {
        const key = `${card.type}-${i}`;
        switch (card.type) {
          case "packages":
            return <PackagesCard key={key} card={card} actions={actions} />;
          case "slots":
            return (
              <SlotPicker
                key={key}
                slots={card.slots as Slot[]}
                packageId={(card.package_id as string | null) ?? null}
                actions={actions}
              />
            );
          case "hold":
            return <HoldSummary key={key} hold={card as unknown as HoldCard} actions={actions} />;
          case "booked":
          case "cancelled":
            return <Booked key={key} card={card as unknown as BookedCard} />;
          case "ticket":
            return <Ticket key={key} card={card} />;
          case "actions":
            return (
              <ActionButtons
                key={key}
                buttons={[
                  { label: t("bookConsult"), primary: true, onClick: () => actions.sendText(t("bookConsultText")) },
                  { label: t("talkToPerson"), onClick: actions.handoff },
                ]}
              />
            );
          case "offer_handoff":
            return (
              <ActionButtons
                key={key}
                buttons={[{ label: t("talkToPerson"), primary: true, onClick: actions.handoff }]}
              />
            );
          default:
            return null;
        }
      })}
    </>
  );
}
