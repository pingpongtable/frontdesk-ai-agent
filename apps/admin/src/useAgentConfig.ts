import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "./api";
import type { AgentConfig } from "./types";

/** Load the agent config into an editable draft; save sends only what the page edits. */
export function useAgentConfig() {
  const qc = useQueryClient();
  const query = useQuery({ queryKey: ["agent-config"], queryFn: () => api.get<AgentConfig>("/api/agent-config") });
  const [draft, setDraft] = useState<AgentConfig | null>(null);
  useEffect(() => {
    if (query.data) setDraft(query.data);
  }, [query.data]);
  const save = useMutation({
    mutationFn: (body: Partial<AgentConfig>) => api.put<AgentConfig>("/api/agent-config", body),
    onSuccess: (data) => qc.setQueryData(["agent-config"], data),
  });
  const dirty = JSON.stringify(draft) !== JSON.stringify(query.data);
  return { draft, setDraft, save, dirty, reset: () => setDraft(query.data ?? null), error: query.error };
}
