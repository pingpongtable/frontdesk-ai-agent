import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createWidgetApi } from "./api";
import { ChatWidget } from "./ChatWidget";
import "./index.css";

const queryClient = new QueryClient();
const api = createWidgetApi(import.meta.env.VITE_API_URL ?? "http://localhost:8000");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ChatWidget api={api} />
    </QueryClientProvider>
  </StrictMode>,
);
