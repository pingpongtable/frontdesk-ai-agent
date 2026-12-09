import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { ChatPage } from "./ChatPage";

describe("widget chat page", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ status: "ok", version: "test" }))),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows the greeting and appends a sent message", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ChatPage botName="Mira" />
      </QueryClientProvider>,
    );
    expect(screen.getByRole("heading", { name: "Mira" })).toBeInTheDocument();
    expect(await screen.findByLabelText("online")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Message"), { target: { value: "Hello" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(screen.getByRole("list", { name: "Messages" })).toHaveTextContent("Hello");
  });
});
