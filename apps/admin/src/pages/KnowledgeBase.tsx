import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@workspace/ui";
import { useRef, useState } from "react";
import { Link } from "react-router";
import { api } from "../api";
import { useBotName } from "../useBotName";
import { Empty, ErrorNote, PageHeader, Panel, StatusBadge, Table, Tabs, TextArea, TextInput } from "../components/ui";
import { formatDate } from "../format";
import type { KbDocument } from "../types";

type Kind = "all" | "file" | "image" | "text" | "url";
type AddMode = "file" | "text" | "url";

interface TestResult {
  answer: string;
  outcome: "answered" | "not_sure" | "handoff" | "guardrail";
  grounded: boolean | null;
  confidence?: number | null;
  sources: { id: string; title: string; snippet: string }[];
  retrieved?: { id: string; title: string; score: number }[];
  model: string;
  seconds: number;
}

const OUTCOME_LABELS: Record<TestResult["outcome"], string> = {
  answered: "Answered from sources",
  not_sure: "Not sure — offers a person",
  handoff: "Handed to a person",
  guardrail: "Safety reply (no diagnosis)",
};

function AddContent({ onDone }: { onDone: () => void }) {
  const qc = useQueryClient();
  const [mode, setMode] = useState<AddMode>("file");
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [url, setUrl] = useState("");
  const [description, setDescription] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const add = useMutation({
    mutationFn: async () => {
      if (mode === "text") return api.post<KbDocument>("/api/kb/documents", { title, content: text });
      if (mode === "url") return api.post<KbDocument>("/api/kb/url", { url, title: title || null });
      const form = new FormData();
      const f = file.current?.files?.[0];
      if (!f) throw new Error("Choose a file first.");
      form.append("file", f);
      if (title) form.append("title", title);
      if (description) form.append("description", description);
      return api.upload<KbDocument>("/api/kb/upload", form);
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["kb"] });
      setTitle("");
      setText("");
      setUrl("");
      setDescription("");
      if (file.current) file.current.value = "";
      onDone();
    },
  });
  return (
    <Panel title="Add content">
      <div className="mb-4">
        <Tabs label="Content type" value={mode} onChange={setMode} items={[{ value: "file", label: "File or image" }, { value: "text", label: "Text" }, { value: "url", label: "URL" }]} />
      </div>
      <div className="flex flex-col gap-3">
        {mode === "file" && (
          <>
            <div className="flex flex-col gap-1.5">
              <label htmlFor="kb-file" className="text-sm font-medium text-ink">
                File
              </label>
              <input id="kb-file" ref={file} type="file" accept=".pdf,.docx,.txt,.md,.csv,.html,.png,.jpg,.jpeg,.webp" className="text-sm" />
              <span className="text-xs text-muted">PDF, DOCX, TXT, MD, CSV or HTML up to 10 MB, or an image (PNG, JPG, WEBP).</span>
            </div>
            <TextInput label="Title (optional)" value={title} onChange={(e) => setTitle(e.target.value)} />
            <TextArea label="Image description" hint="For images: what the picture shows. With live models a vision model also reads it." value={description} onChange={(e) => setDescription(e.target.value)} />
          </>
        )}
        {mode === "text" && (
          <>
            <TextInput label="Title" value={title} onChange={(e) => setTitle(e.target.value)} required />
            <TextArea label="Content" value={text} onChange={(e) => setText(e.target.value)} rows={8} required />
          </>
        )}
        {mode === "url" && (
          <>
            <TextInput label="Page address" type="url" placeholder="https://" value={url} onChange={(e) => setUrl(e.target.value)} required />
            <TextInput label="Title (optional)" hint="Defaults to the page title." value={title} onChange={(e) => setTitle(e.target.value)} />
          </>
        )}
        <div className="flex gap-2">
          <Button onClick={() => add.mutate()} disabled={add.isPending || (mode === "text" && (!title || !text)) || (mode === "url" && !url)}>
            {add.isPending ? "Adding…" : "Add and index"}
          </Button>
          <Button variant="secondary" onClick={onDone}>
            Cancel
          </Button>
        </div>
        <ErrorNote error={add.error} />
        {add.data?.status === "failed" && <ErrorNote error={`Could not index: ${add.data.error}`} />}
      </div>
    </Panel>
  );
}

function TestQuestion() {
  const [question, setQuestion] = useState("");
  const run = useMutation({ mutationFn: () => api.post<TestResult>("/api/kb/test", { question }) });
  const r = run.data;
  return (
    <Panel title="Test a question">
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (question.trim()) run.mutate();
        }}
      >
        <label htmlFor="kb-question" className="sr-only">
          Question
        </label>
        <input
          id="kb-question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask like a patient would"
          className="min-h-11 flex-1 rounded-xl border-[1.5px] border-line bg-surface px-3 text-sm focus:border-burgundy-500 focus:outline-none"
        />
        <Button type="submit" disabled={run.isPending}>
          {run.isPending ? "Running…" : "Run test"}
        </Button>
      </form>
      <ErrorNote error={run.error} />
      {r && (
        <div className="mt-4 flex flex-col gap-3" aria-live="polite">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <StatusBadge status={r.outcome === "answered" ? "ready" : r.outcome === "guardrail" ? "pending" : "failed"} />
            <span className="font-medium text-ink">{OUTCOME_LABELS[r.outcome]}</span>
            {r.confidence != null && <span className="text-muted">confidence {r.confidence.toFixed(2)}</span>}
            <span className="text-muted">
              {r.model} · {r.seconds} s
            </span>
          </div>
          <p className="rounded-2xl bg-primary px-4 py-3 text-sm text-white">{r.answer}</p>
          {r.sources.length > 0 && (
            <div>
              <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">Sources used</h3>
              <ul className="flex flex-col gap-2">
                {r.sources.map((s) => (
                  <li key={s.id} className="rounded-xl border border-line p-3 text-sm">
                    <strong className="text-burgundy-800">{s.title}</strong>
                    <p className="mt-1 text-xs text-muted">“{s.snippet}”</p>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {r.retrieved && r.retrieved.length > 0 && (
            <details className="text-xs text-muted">
              <summary className="cursor-pointer">What the search found ({r.retrieved.length})</summary>
              <ul className="mt-1">
                {r.retrieved.map((s) => (
                  <li key={s.id}>
                    {s.title} · similarity {s.score}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
    </Panel>
  );
}

const TYPE_LABEL: Record<string, string> = { file: "File", image: "Image", text: "Manual entry", url: "URL" };

export function KnowledgeBase() {
  const bot = useBotName();
  const qc = useQueryClient();
  const [kind, setKind] = useState<Kind>("all");
  const [adding, setAdding] = useState(false);
  const docs = useQuery({ queryKey: ["kb"], queryFn: () => api.get<{ counts: Record<string, number>; items: KbDocument[] }>("/api/kb/documents") });
  const reindex = useMutation({ mutationFn: (id: string) => api.post(`/api/kb/documents/${id}/reingest`), onSuccess: () => qc.invalidateQueries({ queryKey: ["kb"] }) });
  const remove = useMutation({ mutationFn: (id: string) => api.del(`/api/kb/documents/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["kb"] }) });
  const reindexAll = useMutation({
    mutationFn: () => api.post<{ ready: number; failed: number }>("/api/kb/reindex-all"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["kb"] }),
  });
  const counts = docs.data?.counts ?? {};
  const items = (docs.data?.items ?? []).filter((d) => kind === "all" || d.source_type === kind);
  return (
    <>
      <PageHeader
        title="Knowledge base"
        description={`Everything ${bot} may answer from. Answers without a source here are never sent, and ${bot} never gives a diagnosis.`}
        actions={
          <>
            <Button variant="secondary" onClick={() => reindexAll.mutate()} disabled={reindexAll.isPending}>
              {reindexAll.isPending ? "Re-indexing…" : "Re-index all"}
            </Button>
            <Button onClick={() => setAdding(true)}>Add content</Button>
          </>
        }
      />
      <div className="grid gap-6 xl:grid-cols-[1.5fr_1fr]">
        <div className="flex flex-col gap-4">
          {adding && <AddContent onDone={() => setAdding(false)} />}
          <Tabs
            label="Type"
            value={kind}
            onChange={setKind}
            items={[
              { value: "all", label: "All", count: docs.data?.items.length },
              { value: "file", label: "Files", count: counts.file ?? 0 },
              { value: "image", label: "Images", count: counts.image ?? 0 },
              { value: "text", label: "Text", count: counts.text ?? 0 },
              { value: "url", label: "URLs", count: counts.url ?? 0 },
            ]}
          />
          <Table head={["Item", "Status", "Chunks", "Updated", ""]} empty={items.length === 0 && <Empty>Nothing here yet. Add a file, text or a web page.</Empty>}>
            {items.map((d) => (
              <tr key={d.id}>
                <td>
                  <Link to={`/knowledge-base/${d.id}`} className="font-medium text-burgundy-800 underline">
                    {d.title}
                  </Link>
                  <div className="text-xs text-muted">
                    {TYPE_LABEL[d.source_type]}
                    {d.source_type === "url" && d.source_uri ? ` · ${d.source_uri}` : ""}
                    {d.size_bytes ? ` · ${Math.ceil(d.size_bytes / 1024)} KB` : ""}
                  </div>
                  {d.error && <div className="text-xs text-danger">{d.error}</div>}
                </td>
                <td>
                  <StatusBadge status={d.status} />
                </td>
                <td>{d.chunks || "—"}</td>
                <td className="whitespace-nowrap">{formatDate(d.updated_at)}</td>
                <td className="whitespace-nowrap text-right">
                  <button type="button" className="mr-3 text-sm font-medium text-burgundy-800 underline" onClick={() => reindex.mutate(d.id)}>
                    {d.status === "failed" ? "Retry" : "Re-index"}
                  </button>
                  <button
                    type="button"
                    className="text-sm text-danger underline"
                    onClick={() => {
                      if (window.confirm(`Remove “${d.title}” from the knowledge base?`)) remove.mutate(d.id);
                    }}
                  >
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </Table>
          <ErrorNote error={reindex.error ?? remove.error ?? reindexAll.error} />
          {reindexAll.data && (
            <p role="status" className="text-sm text-muted">
              Re-indexed: {reindexAll.data.ready} ready, {reindexAll.data.failed} failed.
            </p>
          )}
        </div>
        <TestQuestion />
      </div>
    </>
  );
}
