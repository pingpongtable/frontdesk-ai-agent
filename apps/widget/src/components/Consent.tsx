import { Button, cn } from "@workspace/ui";
import { useState } from "react";
import type { WidgetConfig } from "../types";

export function Consent({
  config,
  onAgree,
  busy,
}: {
  config: WidgetConfig;
  onAgree: (language: string) => void;
  busy: boolean;
}) {
  const [language, setLanguage] = useState("en");
  return (
    <section aria-labelledby="consent-title" className="flex flex-1 flex-col justify-end gap-4 p-4">
      <div className="flex flex-col gap-3 rounded-2xl border border-line bg-white p-4">
        <h2 id="consent-title" className="text-base font-semibold text-ink">
          Before we chat
        </h2>
        <p className="text-sm leading-relaxed text-muted">
          We use your messages to help with your booking and keep records as required by
          Singapore&apos;s PDPA. Please don&apos;t share medical details here.
        </p>
        <a href="#privacy" className="text-sm font-medium text-burgundy-800 underline">
          Privacy notice
        </a>
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">
            Language
          </legend>
          <div className="flex flex-wrap gap-2">
            {config.languages.map((l) => (
              <button
                key={l.code}
                type="button"
                aria-pressed={language === l.code}
                onClick={() => setLanguage(l.code)}
                className={cn(
                  "min-h-11 rounded-full border px-3.5 text-sm",
                  language === l.code
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-line bg-surface text-ink hover:border-burgundy-300",
                )}
              >
                {l.label}
              </button>
            ))}
          </div>
        </fieldset>
        <Button className="min-h-11" disabled={busy} onClick={() => onAgree(language)}>
          Agree and start chatting
        </Button>
      </div>
    </section>
  );
}
