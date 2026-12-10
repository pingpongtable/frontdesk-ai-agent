import { Button, cn } from "@workspace/ui";
import { useMemo, useState } from "react";
import { useT } from "../I18nContext";
import type { BookedCard, Card, HoldCard, PatientForm, Slot } from "../types";
import { CheckIcon } from "./icons";

export interface CardActions {
  pickPackage: (packageId: string, name: string) => void;
  pickSlot: (slot: Slot, packageId: string | null) => Promise<void>;
  confirmHold: (holdId: string) => Promise<void>;
  saveDetails: (holdId: string, details: PatientForm | { use_saved: true }) => Promise<void>;
  setAddOns: (holdId: string, addOnIds: string[]) => Promise<void>;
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

const fieldClass =
  "min-h-11 w-full rounded-xl border-[1.5px] border-line bg-surface px-3 text-sm text-ink focus:border-burgundy-500 focus:outline-none";

function FormField({ id, label, error, children }: { id: string; label: string; error?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-xs font-medium text-ink">
        {label}
      </label>
      {children}
      {error && (
        <span id={`${id}-error`} className="text-xs text-danger">
          {error}
        </span>
      )}
    </div>
  );
}

const LOCAL = ["singapore", "singaporean", "singapore pr", "singapore permanent resident"];

function DetailsStep({ hold, actions }: { hold: HoldCard; actions: CardActions }) {
  const t = useT();
  const saved = hold.patient?.saved ?? false;
  const [editing, setEditing] = useState(!saved);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [form, setForm] = useState<PatientForm>({
    full_name: hold.patient.full_name ?? "",
    date_of_birth: hold.patient.date_of_birth ?? "",
    gender: hold.patient.gender ?? "",
    phone: hold.patient.phone ?? "",
    email: hold.patient.email ?? "",
    nationality: hold.patient.nationality ?? "",
    passport_number: "",
    consent: false,
  });
  const international = form.nationality.trim() !== "" && !LOCAL.includes(form.nationality.trim().toLowerCase());
  const set = (k: keyof PatientForm, v: string | boolean) => setForm({ ...form, [k]: v });

  async function submit(body: PatientForm | { use_saved: true }) {
    setBusy(true);
    setErrors({});
    try {
      await actions.saveDetails(hold.hold_id, body);
    } catch (e) {
      const detail = (e as { detail?: unknown }).detail;
      setErrors(detail && typeof detail === "object" ? (detail as Record<string, string>) : { form: String((e as Error).message) });
    } finally {
      setBusy(false);
    }
  }

  if (!editing) {
    const p = hold.patient;
    return (
      <div className={box}>
        <span className={label}>{t("bookingFor")}</span>
        <dl className="flex flex-col gap-1.5">
          <Row k={t("fullName")} v={p.full_name} />
          <Row k={t("dob")} v={p.date_of_birth} />
          <Row k={t("phone")} v={p.phone} />
          <Row k={t("nationality")} v={p.nationality} />
          <Row k={t("passport")} v={p.passport_number} />
        </dl>
        {errors.date_of_birth && <p className="text-xs text-danger">{errors.date_of_birth}</p>}
        <div className="flex flex-wrap gap-2">
          <Button className="min-h-11" disabled={busy} onClick={() => submit({ use_saved: true })}>
            {t("useSaved")}
          </Button>
          <Button variant="secondary" className="min-h-11" onClick={() => setEditing(true)}>
            {t("editDetails")}
          </Button>
        </div>
      </div>
    );
  }
  const id = (k: string) => `${hold.hold_id}-${k}`;
  return (
    <form
      className={box}
      onSubmit={(e) => {
        e.preventDefault();
        void submit(form);
      }}
    >
      <span className={label}>{t("yourDetails")}</span>
      <p className="text-xs text-muted">{t("detailsHint")}</p>
      <FormField id={id("name")} label={t("fullName")} error={errors.full_name}>
        <input id={id("name")} className={fieldClass} autoComplete="name" required value={form.full_name} onChange={(e) => set("full_name", e.target.value)} aria-invalid={!!errors.full_name} />
      </FormField>
      <div className="grid grid-cols-2 gap-2">
        <FormField id={id("dob")} label={t("dob")} error={errors.date_of_birth}>
          <input id={id("dob")} type="date" className={fieldClass} autoComplete="bday" required value={form.date_of_birth} onChange={(e) => set("date_of_birth", e.target.value)} aria-invalid={!!errors.date_of_birth} />
        </FormField>
        <FormField id={id("gender")} label={hold.package_needs_gender ? t("gender") : `${t("gender")} (${t("optional")})`} error={errors.gender}>
          <select id={id("gender")} className={fieldClass} required={hold.package_needs_gender} value={form.gender} onChange={(e) => set("gender", e.target.value)}>
            <option value="" />
            <option value="female">{t("female")}</option>
            <option value="male">{t("male")}</option>
            <option value="other">{t("other")}</option>
          </select>
        </FormField>
      </div>
      <FormField id={id("phone")} label={t("phone")} error={errors.phone}>
        <input id={id("phone")} type="tel" className={fieldClass} autoComplete="tel" required value={form.phone} onChange={(e) => set("phone", e.target.value)} aria-invalid={!!errors.phone} />
      </FormField>
      <FormField id={id("email")} label={`${t("email")} (${t("optional")})`} error={errors.email}>
        <input id={id("email")} type="email" className={fieldClass} autoComplete="email" value={form.email} onChange={(e) => set("email", e.target.value)} />
      </FormField>
      <FormField id={id("nationality")} label={t("nationality")} error={errors.nationality}>
        <input id={id("nationality")} list={id("nationalities")} className={fieldClass} required value={form.nationality} onChange={(e) => set("nationality", e.target.value)} />
        <datalist id={id("nationalities")}>
          {["Singaporean", "Singapore PR", "Malaysian", "Indonesian", "Chinese", "Indian", "Filipino", "Vietnamese", "British", "Australian"].map((n) => (
            <option key={n} value={n} />
          ))}
        </datalist>
      </FormField>
      {international && (
        <FormField id={id("passport")} label={`${t("passport")} · ${t("passportHint")}`} error={errors.passport_number}>
          <input id={id("passport")} className={fieldClass} required autoComplete="off" value={form.passport_number} onChange={(e) => set("passport_number", e.target.value)} />
        </FormField>
      )}
      <label className="flex items-start gap-2 text-xs text-ink">
        <input type="checkbox" className="mt-0.5 size-4 accent-burgundy-700" checked={form.consent} onChange={(e) => set("consent", e.target.checked)} />
        <span>{t("consentDetails")}</span>
      </label>
      {(errors.consent || errors.form) && <p className="text-xs text-danger">{errors.consent ?? errors.form}</p>}
      <Button type="submit" className="min-h-11" disabled={busy || !form.consent}>
        {t("continueLabel")}
      </Button>
    </form>
  );
}

function AddOnsStep({ hold, actions }: { hold: HoldCard; actions: CardActions }) {
  const t = useT();
  const [picked, setPicked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const save = async (ids: string[]) => {
    setBusy(true);
    try {
      await actions.setAddOns(hold.hold_id, ids);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className={box}>
      <span className={label}>{t("addOnsTitle")}</span>
      <p className="text-xs text-muted">{t("addOnsHint")}</p>
      <ul className="flex flex-col gap-2">
        {hold.suggestions.map((a) => {
          const on = picked.includes(a.id);
          return (
            <li key={a.id}>
              <button
                type="button"
                aria-pressed={on}
                onClick={() => setPicked(on ? picked.filter((x) => x !== a.id) : [...picked, a.id])}
                className={cn(
                  "flex min-h-11 w-full items-start justify-between gap-3 rounded-xl border px-3 py-2 text-left",
                  on ? "border-primary bg-burgundy-50" : "border-line bg-surface hover:border-burgundy-300",
                )}
              >
                <span className="flex flex-col">
                  <span className="text-sm font-semibold text-ink">{a.name}</span>
                  {a.reason && <span className="text-xs text-muted">{a.reason}</span>}
                </span>
                <span className="flex-none text-sm font-semibold text-burgundy-800">+ {a.price}</span>
              </button>
            </li>
          );
        })}
      </ul>
      <div className="flex flex-wrap gap-2">
        <Button className="min-h-11" disabled={busy || picked.length === 0} onClick={() => save(picked)}>
          {t("addSelected")}
        </Button>
        <Button variant="secondary" className="min-h-11" disabled={busy} onClick={() => save([])}>
          {t("noThanks")}
        </Button>
      </div>
    </div>
  );
}

const NO_PATIENT: HoldCard["patient"] = {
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

/** Hold cards saved before booking steps existed (or from an older API) have no step,
 * patient or add-on fields: show them as a plain summary instead of failing. */
function normalizeHold(raw: Partial<HoldCard> & { hold_id: string }): HoldCard {
  return {
    expires_at: new Date().toISOString(),
    slot: null,
    package: null,
    package_needs_gender: false,
    total: "",
    ...raw,
    step: raw.step ?? "confirm",
    patient: raw.patient ?? NO_PATIENT,
    add_ons: raw.add_ons ?? [],
    suggestions: raw.suggestions ?? [],
  };
}

function HoldSummary({ hold: raw, actions }: { hold: HoldCard; actions: CardActions }) {
  const t = useT();
  const hold = normalizeHold(raw);
  const [state, setState] = useState<"idle" | "busy" | "error">("idle");
  if (hold.step === "details") return <DetailsStep hold={hold} actions={actions} />;
  if (hold.step === "add_ons") return <AddOnsStep hold={hold} actions={actions} />;
  const until = new Date(hold.expires_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return (
    <div className={box}>
      <span className={label}>{t("checkBooking")}</span>
      <dl className="flex flex-col gap-1.5">
        <Row k={t("package")} v={hold.package} />
        <Row k={t("date")} v={hold.slot ? `${hold.slot.local_time} · ${t("heldUntil", { time: until })}` : null} />
        <Row k={t("doctor")} v={hold.slot?.doctor} />
        <Row k={t("where")} v={hold.slot?.clinic} />
        <Row k={t("patient")} v={hold.patient?.full_name} />
        <Row k={t("addOnsLabel")} v={(hold.add_ons ?? []).map((a) => a.name).join(", ") || null} />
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
