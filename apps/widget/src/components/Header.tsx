import { OnlineDot } from "@workspace/ui";
import { useT } from "../I18nContext";

export function Header({
  botName,
  business,
  online,
  staffName,
}: {
  botName: string;
  business: string;
  online: boolean;
  staffName?: string | null;
}) {
  const t = useT();
  const initial = (staffName ?? botName).charAt(0).toUpperCase();
  return (
    <header className="flex items-center gap-3 bg-primary px-4 py-3.5 text-primary-foreground">
      <span
        aria-hidden="true"
        className="inline-flex size-[38px] flex-none items-center justify-center rounded-full bg-avatar text-sm font-semibold text-avatar-foreground"
      >
        {initial}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <h1 className="text-base font-semibold">
          {botName} · {business.split(" ")[0]}
        </h1>
        <span className="flex items-center gap-1.5 text-xs">
          {staffName ? (
            <>{t("fromTeam", { name: staffName })}</>
          ) : (
            <>
              <OnlineDot online={online} />
              {online ? t("online") : t("offline")} · English, 中文, Melayu, தமிழ், Indonesia
            </>
          )}
        </span>
      </div>
    </header>
  );
}
