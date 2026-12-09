import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { App } from "./App";
import { routes } from "./routes";

describe("admin app", () => {
  it("renders the navigation and a placeholder page", () => {
    render(
      <MemoryRouter initialEntries={["/appointments"]}>
        <App />
      </MemoryRouter>,
    );
    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const r of routes) expect(nav).toHaveTextContent(r.label);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Appointments");
  });
});
