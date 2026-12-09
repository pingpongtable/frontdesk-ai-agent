import { useQuery } from "@tanstack/react-query";
import { Button, OnlineDot, cn } from "@workspace/ui";
import { useState, type FormEvent } from "react";
import { api } from "./api";

interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  text: string;
}

export function ChatPage({ botName = "Assistant" }: { botName?: string }) {
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, retry: false });
  const [messages, setMessages] = useState<ChatMessage[]>([
    { id: 0, role: "assistant", text: "Hi! How can I help you today?" },
  ]);
  const [draft, setDraft] = useState("");

  function send(e: FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text) return;
    // TODO: post to /api/widget/conversations/{id}/messages and stream the reply.
    setMessages((m) => [...m, { id: m.length, role: "user", text }]);
    setDraft("");
  }

  return (
    <div className="mx-auto flex h-screen max-w-md flex-col bg-white shadow">
      <header className="flex items-center gap-2 bg-primary px-4 py-3 text-primary-foreground">
        <h1 className="font-semibold">{botName}</h1>
        <OnlineDot online={health.isSuccess} />
      </header>
      <ol className="flex-1 space-y-2 overflow-y-auto p-4" aria-label="Messages">
        {messages.map((m) => (
          <li
            key={m.id}
            className={cn(
              "max-w-[80%] rounded-lg px-3 py-2 text-sm",
              m.role === "user"
                ? "ml-auto bg-burgundy-700 text-white"
                : "bg-burgundy-50 text-gray-900",
            )}
          >
            {m.text}
          </li>
        ))}
      </ol>
      {health.isError && (
        <p role="alert" className="bg-danger-soft px-4 py-2 text-sm text-danger">
          Can't reach the assistant right now.
        </p>
      )}
      <form onSubmit={send} className="flex gap-2 border-t p-3">
        <label htmlFor="chat-input" className="sr-only">
          Message
        </label>
        <input
          id="chat-input"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Type your message…"
          className="flex-1 rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none"
        />
        <Button type="submit">Send</Button>
      </form>
    </div>
  );
}
