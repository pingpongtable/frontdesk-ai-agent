import { ListEditor } from "../components/ListEditor";
import { ErrorNote, Notice, PageHeader, Panel, SaveBar, Select, TextArea, TextInput, Toggle } from "../components/ui";
import { useAgentConfig } from "../useAgentConfig";

const TONES = ["warm, professional and concise", "friendly and concise", "formal and precise", "casual and upbeat"];
const widgetUrl = import.meta.env.VITE_WIDGET_URL ?? "https://chat.example.com";

export function ChatWidgetSettings() {
  const { draft, setDraft, save, dirty, reset } = useAgentConfig();
  if (!draft) return <p className="text-sm text-muted">Loading…</p>;
  const tones = TONES.includes(draft.tone) ? TONES : [draft.tone, ...TONES];
  return (
    <>
      <PageHeader
        title="Chat widget"
        description="What patients see: name, icon, tone, greeting, starter questions and web access."
        actions={
          <SaveBar
            dirty={dirty}
            saving={save.isPending}
            onDiscard={reset}
            onSave={() =>
              save.mutate({
                bot_name: draft.bot_name,
                icon: draft.icon_url,
                tone: draft.tone,
                extra_instructions: draft.extra_instructions,
                greeting: draft.greeting,
                starters: draft.starters,
                allow_web: draft.allow_web,
                allowed_domains: draft.allowed_domains,
              } as never)
            }
          />
        }
      />
      <div className="mb-4 flex flex-col gap-2">
        {save.isSuccess && !dirty && <Notice>Saved and published to the widget.</Notice>}
        <ErrorNote error={save.error} />
      </div>
      <div className="grid gap-6 xl:grid-cols-[1.4fr_1fr]">
        <div className="flex flex-col gap-6">
          <Panel title="Identity and voice">
            <div className="grid gap-4 md:grid-cols-2">
              <TextInput label="Assistant name" value={draft.bot_name} onChange={(e) => setDraft({ ...draft, bot_name: e.target.value })} />
              <TextInput label="Icon" hint="Image URL or a short name; the widget shows the first letter when empty." value={draft.icon_url ?? ""} onChange={(e) => setDraft({ ...draft, icon_url: e.target.value || null })} />
              <Select label="Tone" value={draft.tone} onChange={(e) => setDraft({ ...draft, tone: e.target.value })}>
                {tones.map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </Select>
              <div className="md:col-span-2">
                <TextArea label="Extra instructions (optional)" value={draft.extra_instructions ?? ""} onChange={(e) => setDraft({ ...draft, extra_instructions: e.target.value || null })} />
              </div>
              <div className="md:col-span-2">
                <TextArea label="Greeting" value={draft.greeting} onChange={(e) => setDraft({ ...draft, greeting: e.target.value })} />
              </div>
            </div>
            <div className="mt-4">
              <ListEditor label="Starter questions" addLabel="Add question" items={draft.starters} onChange={(starters) => setDraft({ ...draft, starters })} />
            </div>
          </Panel>
          <Panel title="Web access">
            <div className="flex flex-col gap-3">
              <Toggle label="Let the agent use the web" hint="Off by default. Web results pass the same safety and grounding checks. (Web search isn't wired up in this build yet.)" checked={draft.allow_web} onChange={(allow_web) => setDraft({ ...draft, allow_web })} />
              <ListEditor label="Allowed domains" addLabel="Add domain" placeholder="moh.gov.sg" items={draft.allowed_domains} onChange={(allowed_domains) => setDraft({ ...draft, allowed_domains })} />
            </div>
          </Panel>
          <Panel title="Install on your site">
            <pre className="overflow-x-auto rounded-xl bg-surface p-3 text-xs">{`<iframe src="${widgetUrl}" title="Chat with ${draft.bot_name}" style="width:400px;height:720px;border:0"></iframe>`}</pre>
          </Panel>
        </div>
        <Panel title="Live preview">
          <div className="overflow-hidden rounded-[20px] border border-line">
            <div className="flex items-center gap-3 bg-primary px-4 py-3 text-white">
              <span aria-hidden="true" className="flex size-9 items-center justify-center rounded-full bg-avatar text-sm font-semibold text-avatar-foreground">
                {(draft.bot_name || "A").charAt(0).toUpperCase()}
              </span>
              <div>
                <div className="font-semibold">{draft.bot_name || "Assistant"}</div>
                <div className="text-xs">Online</div>
              </div>
            </div>
            <div className="flex flex-col gap-2 bg-surface p-4">
              <p className="max-w-[85%] rounded-[16px_16px_16px_4px] border border-line bg-white px-3 py-2 text-sm">{draft.greeting}</p>
              <div className="flex flex-wrap gap-2">
                {draft.starters.filter(Boolean).map((s) => (
                  <span key={s} className="rounded-full border border-burgundy-200 bg-white px-3 py-1.5 text-xs text-burgundy-800">
                    {s}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </Panel>
      </div>
    </>
  );
}
