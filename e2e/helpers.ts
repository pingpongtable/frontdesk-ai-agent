import { expect, type APIRequestContext, type Page } from "@playwright/test";

export const API = "http://localhost:8766";
export const WIDGET = "http://localhost:5274";
export const OWNER = { email: "owner@e2e.example", password: "e2e-owner-pass-1", full_name: "Grace Lim" };

/** First-run setup through the API (ignored if the install is already set up). */
export async function ensureInstall(request: APIRequestContext) {
  const r = await request.post(`${API}/api/setup`, {
    data: { workspace: { name: "Prominence Hospital", timezone: "Asia/Singapore" }, owner: OWNER },
  });
  expect([201, 409]).toContain(r.status());
}

export async function ownerToken(request: APIRequestContext): Promise<string> {
  const r = await request.post(`${API}/api/auth/login`, { data: { email: OWNER.email, password: OWNER.password } });
  return (await r.json()).access_token;
}

export async function signIn(page: Page) {
  await page.goto("/");
  await page.getByLabel("Email").fill(OWNER.email);
  await page.getByLabel("Password").fill(OWNER.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Inbox" })).toBeVisible();
}

/** Open the widget as a new visitor and accept the PDPA notice. */
export async function openWidget(page: Page) {
  await page.goto(WIDGET);
  await page.getByRole("button", { name: "English" }).click();
  await page.getByRole("button", { name: "Agree and start chatting" }).click();
  await expect(page.getByPlaceholder("Type a message…")).toBeVisible();
}

export async function sendInWidget(page: Page, text: string) {
  await page.getByPlaceholder("Type a message…").fill(text);
  await page.getByRole("button", { name: "Send message" }).click();
}
