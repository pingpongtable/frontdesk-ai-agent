import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@workspace/ui";
import { Link, useParams } from "react-router";
import { api } from "../api";
import { Empty, ErrorNote, PageHeader, Panel, StatusBadge, Table } from "../components/ui";
import { formatDate } from "../format";
import type { KbDocument } from "../types";

interface Detail extends KbDocument {
  content: string | null;
  has_original: boolean;
  mime_type: string | null;
  uploaded_by: string | null;
  created_at: string | null;
  chunks_detail: { index: number; preview: string; characters: number; tokens: number; indexed: boolean }[];
  cited_in: { conversation_id: string; message_id: string; answer: string; created_at: string | null }[];
}

const TYPE: Record<string, string> = { file: "File", image: "Image", text: "Manual entry", url: "Web page" };

export function KnowledgeBaseDetail() {
  const { docId } = useParams();
  const qc = useQueryClient();
  const doc = useQuery({ queryKey: ["kb-doc", docId], queryFn: () => api.get<Detail>(`/api/kb/documents/${docId}`) });
  const download = useMutation({ mutationFn: (d: Detail) => api.download(`/api/kb/documents/${d.id}/download`, d.file_name ?? `${d.title}.txt`) });
  const reindex = useMutation({
    mutationFn: () => api.post(`/api/kb/documents/${docId}/reingest`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["kb-doc", docId] }),
  });
  const d = doc.data;
  if (!d) return <p className="text-sm text-muted">{doc.isError ? "Not found." : "Loading…"}</p>;
  const indexed = d.chunks_detail.filter((c) => c.indexed).length;
  return (
    <>
      <PageHeader
        title={d.title}
        description={`${TYPE[d.source_type] ?? d.source_type} in the knowledge base`}
        actions={
          <>
            <Link to="/knowledge-base" className="inline-flex min-h-10 items-center px-2 text-sm font-medium text-burgundy-800 underline">
              All items
            </Link>
            <Button variant="secondary" onClick={() => reindex.mutate()} disabled={reindex.isPending}>
              Re-index
            </Button>
            <Button onClick={() => download.mutate(d)} disabled={download.isPending}>
              {d.has_original ? "Download original" : "Download text"}
            </Button>
          </>
        }
      />
      <div className="mb-4">
        <ErrorNote error={download.error ?? reindex.error} />
      </div>
      <div className="grid gap-6 xl:grid-cols-[1fr_1.4fr]">
        <div className="flex flex-col gap-6">
          <Panel title="Details">
            <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
              <dt className="text-muted">Status</dt>
              <dd>
                <StatusBadge status={d.status} /> {d.error && <span className="text-xs text-danger">{d.error}</span>}
              </dd>
              <dt className="text-muted">Index</dt>
              <dd>
                {indexed} of {d.chunks} chunks searchable · {d.characters.toLocaleString()} characters
              </dd>
              {d.file_name && (
                <>
                  <dt className="text-muted">File</dt>
                  <dd>
                    {d.file_name}
                    {d.size_bytes ? ` · ${Math.ceil(d.size_bytes / 1024)} KB` : ""}
                    {d.mime_type ? ` · ${d.mime_type}` : ""}
                  </dd>
                </>
              )}
              {d.source_type === "url" && d.source_uri && (
                <>
                  <dt className="text-muted">Source</dt>
                  <dd>
                    <a href={d.source_uri} target="_blank" rel="noreferrer noopener" className="break-all text-burgundy-800 underline">
                      {d.source_uri}
                    </a>
                  </dd>
                </>
              )}
              <dt className="text-muted">Added by</dt>
              <dd>{d.uploaded_by ?? "—"}</dd>
              <dt className="text-muted">Added</dt>
              <dd>{formatDate(d.created_at)}</dd>
              <dt className="text-muted">Last indexed</dt>
              <dd>{formatDate(d.updated_at)}</dd>
            </dl>
          </Panel>
          <Panel title={`Cited in chats (${d.cited_in.length})`}>
            {d.cited_in.length === 0 ? (
              <Empty>No answers have used this yet.</Empty>
            ) : (
              <ul className="flex flex-col gap-2">
                {d.cited_in.map((c) => (
                  <li key={c.message_id}>
                    <Link to={`/inbox/${c.conversation_id}`} className="block rounded-xl border border-line px-3 py-2 hover:bg-surface">
                      <span className="line-clamp-2 text-sm text-ink">{c.answer}</span>
                      <span className="text-xs text-muted">{formatDate(c.created_at)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
        <div className="flex flex-col gap-6">
          <Panel title="Chunks the assistant searches">
            <Table head={["#", "Text", "Size", "Index"]} empty={d.chunks_detail.length === 0 && <Empty>No chunks yet.</Empty>}>
              {d.chunks_detail.map((c) => (
                <tr key={c.index}>
                  <td>{c.index + 1}</td>
                  <td className="max-w-lg text-xs">{c.preview}</td>
                  <td className="whitespace-nowrap text-xs">{c.characters} chars</td>
                  <td>
                    <StatusBadge status={c.indexed ? "ready" : "pending"} />
                  </td>
                </tr>
              ))}
            </Table>
          </Panel>
          <Panel title="Extracted text">
            <pre className="max-h-[480px] overflow-auto whitespace-pre-wrap rounded-xl bg-surface p-3 font-sans text-sm text-ink">{d.content ?? "(none)"}</pre>
          </Panel>
        </div>
      </div>
    </>
  );
}
