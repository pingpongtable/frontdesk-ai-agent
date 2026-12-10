import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

/** The assistant's name from the agent settings (public widget config), so pages never
 * hard-code it. Falls back to "the assistant" while loading. */
export function useBotName(): string {
  const config = useQuery({
    queryKey: ["widget-config"],
    queryFn: () => api.get<{ bot_name: string }>("/api/widget/config"),
    retry: false,
    staleTime: 60_000,
  });
  return config.data?.bot_name ?? "the assistant";
}
