import { ListEditor } from "../components/ListEditor";
import { ErrorNote, Notice, PageHeader, Panel, SaveBar, TextInput } from "../components/ui";
import { useAgentConfig } from "../useAgentConfig";

export function Models() {
  const { draft, setDraft, save, dirty, reset } = useAgentConfig();
  if (!draft) return <p className="text-sm text-muted">Loading…</p>;
  return (
    <>
      <PageHeader
        title="Models & budget"
        description="Which models answer, what happens when one fails, and how much they may spend."
        actions={
          <SaveBar
            dirty={dirty}
            saving={save.isPending}
            onDiscard={reset}
            onSave={() =>
              save.mutate({
                primary_model: draft.primary_model,
                fallback_models: draft.fallback_models,
                monthly_token_budget: draft.monthly_token_budget,
                alert_percent: draft.alert_percent,
                handoff_confidence: draft.handoff_confidence,
              })
            }
          />
        }
      />
      <div className="mb-4 flex flex-col gap-2">
        {save.isSuccess && !dirty && <Notice>Saved. New chats use these settings right away.</Notice>}
        <ErrorNote error={save.error} />
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <Panel title="Reply models">
          <div className="flex flex-col gap-4">
            <p className="text-sm text-muted">Writes every answer. The agent tries the primary first, then each fallback in order.</p>
            <TextInput label="Primary model" hint="Any model id on OpenRouter, e.g. anthropic/claude-haiku-5.5" value={draft.primary_model} onChange={(e) => setDraft({ ...draft, primary_model: e.target.value })} />
            <ListEditor ordered label="Fallbacks, in order" addLabel="Add fallback" placeholder="openai/gpt-4o-mini" items={draft.fallback_models} onChange={(fallback_models) => setDraft({ ...draft, fallback_models })} />
            <div className="rounded-xl bg-surface p-3 text-sm text-ink">
              <p className="font-medium">Switch to the next model when</p>
              <ul className="mt-1 list-disc pl-5 text-muted">
                <li>the monthly token budget is spent (primary only)</li>
                <li>the provider returns a rate limit or an error</li>
                <li>the reply takes longer than the timeout (set on the server, default 30 s)</li>
              </ul>
            </div>
          </div>
        </Panel>
        <div className="flex flex-col gap-6">
          <Panel title="Token budget">
            <div className="grid gap-4 sm:grid-cols-2">
              <TextInput
                label="Monthly tokens"
                type="number"
                min={0}
                value={draft.monthly_token_budget ?? ""}
                onChange={(e) => setDraft({ ...draft, monthly_token_budget: e.target.value ? Number(e.target.value) : null })}
                hint="Empty means no limit."
              />
              <TextInput label="Alert at (%)" type="number" min={1} max={100} value={draft.alert_percent} onChange={(e) => setDraft({ ...draft, alert_percent: Number(e.target.value) })} hint="Shown as a banner on the usage page." />
            </div>
          </Panel>
          <Panel title="Decision model (Jev)">
            <p className="mb-3 text-sm text-muted">Picks the intent and checks each answer is supported by your sources. The model is set on the server (TRIAGE_MODEL), with a small-model fallback.</p>
            <TextInput
              label="Hand off below confidence"
              type="number"
              step={0.05}
              min={0}
              max={1}
              value={draft.handoff_confidence}
              onChange={(e) => setDraft({ ...draft, handoff_confidence: Number(e.target.value) })}
              hint="Higher means more “I'm not sure” answers and handoffs, fewer risky answers."
            />
          </Panel>
        </div>
      </div>
    </>
  );
}
