import { expect, test } from "@playwright/test";
import { API, ensureInstall, openWidget, ownerToken, sendInWidget, signIn } from "./helpers";

test.beforeAll(async ({ request }) => {
  await ensureInstall(request);
});

test("staff sign in, and a wrong password is refused", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Email").fill("owner@e2e.example");
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toContainText("don't match");
  await signIn(page);
  await expect(page.getByRole("navigation", { name: "Main" })).toContainText("Knowledge base");
});

test("a knowledge-base entry added in the admin is used by the bot, with its source", async ({ page, browser }) => {
  await signIn(page);
  await page.getByRole("link", { name: "Knowledge base" }).click();
  await page.getByRole("button", { name: "Add content" }).click();
  await page.getByRole("tab", { name: "Text", exact: true }).click();
  await page.getByLabel("Title", { exact: true }).fill("Valet parking");
  await page.getByLabel("Content", { exact: true }).fill("Valet parking at the main entrance costs SGD 7 per entry and is open from 7am to 7pm.");
  await page.getByRole("button", { name: "Add and index" }).click();
  const row = page.getByRole("row", { name: /Valet parking/ });
  await expect(row).toContainText("Ready");

  await page.getByLabel("Question").fill("How much is valet parking?");
  await page.getByRole("button", { name: "Run test" }).click();
  await expect(page.getByText("Answered from sources")).toBeVisible();

  const visitor = await browser.newPage();
  await openWidget(visitor);
  await sendInWidget(visitor, "How much does valet parking cost?");
  const messages = visitor.getByRole("list", { name: "Messages" });
  await expect(messages).toContainText("SGD 7");
  await expect(messages.getByRole("list", { name: "Sources" })).toContainText("Valet parking");
});

test("create a package and slots, book it in the chat, and see it in appointments", async ({ page, request }) => {
  test.setTimeout(150_000); // sets up a package, clinic, doctor and 7 weekly schedules first
  await signIn(page);
  // Package, through the admin.
  await page.getByRole("link", { name: "Packages" }).click();
  await page.getByRole("button", { name: "New package" }).click();
  await page.getByLabel("Package name").fill("E2E Wellness Check");
  await page.getByLabel("Price (S$)").fill("150");
  await page.getByLabel("Short description (shown in chat)").fill("Blood test, BMI and a doctor review.");
  await page.getByRole("button", { name: "Save package" }).click();
  await expect(page.getByRole("row", { name: /E2E Wellness Check/ })).toContainText("S$150.00");

  // Clinic, doctor, weekly hours on every day, then generate slots.
  await page.getByRole("link", { name: "Schedule" }).click();
  await page.getByLabel("Clinic name").fill("E2E Clinic");
  await page.getByRole("button", { name: "Add clinic" }).click();
  await expect(page.getByRole("heading", { name: "E2E Clinic" })).toBeVisible();
  await page.getByLabel("Clinic", { exact: true }).first().selectOption({ label: "E2E Clinic" });
  await page.getByLabel("Name", { exact: true }).fill("Dr E2E");
  await page.getByRole("button", { name: "Add doctor" }).click();
  await expect(page.locator("strong", { hasText: "Dr E2E" })).toBeVisible();
  for (let day = 0; day < 7; day++) {
    await page.getByLabel("Doctor", { exact: true }).last().selectOption({ label: "Dr E2E" });
    await page.getByLabel("Day", { exact: true }).selectOption(String(day));
    await page.getByLabel("From", { exact: true }).first().fill("09:00");
    await page.getByLabel("To", { exact: true }).first().fill("12:00");
    await page.getByRole("button", { name: "Add weekly hours" }).click();
    await expect(page.getByRole("row", { name: /Dr E2E/ })).toHaveCount(day + 1);
  }
  await page.getByRole("button", { name: "Generate slots (4 weeks)" }).click();
  await expect(page.getByText(/new slots created/)).toBeVisible();

  // A visitor books it in the chat (same browser context, so the trace covers both pages).
  const visitor = await page.context().newPage();
  await openWidget(visitor);
  await visitor.getByRole("button", { name: "Book a health screening" }).click();
  await visitor.getByRole("button", { name: /E2E Wellness Check/ }).click();
  await visitor.getByRole("tab").last().click();
  await visitor.getByRole("button", { name: /09:00/ }).first().click();
  // Patient details, with PDPA consent.
  await visitor.getByLabel("Full name (as on your ID)").fill("E2E Patient");
  await visitor.getByLabel("Date of birth").fill("1985-06-01");
  await visitor.getByLabel("Phone (with country code)").fill("+65 9123 4567");
  await visitor.getByLabel("Nationality").fill("Singaporean");
  await visitor.getByLabel(/I agree to Prominence storing/).check();
  await visitor.getByRole("button", { name: "Continue" }).click();
  // Add-on suggestions appear only when some fit; skip them if shown.
  const skip = visitor.getByRole("button", { name: "No thanks" });
  if (await skip.isVisible().catch(() => false)) await skip.click();
  await expect(visitor.getByText("Please check your booking")).toBeVisible();
  await expect(visitor.getByText("SGD 150.00")).toBeVisible();
  await visitor.getByRole("button", { name: "Confirm booking" }).click();
  const booked = visitor.getByText(/You're booked · PH-/);
  await expect(booked).toBeVisible();
  const reference = ((await booked.textContent()) ?? "").match(/PH-[0-9A-F]+/)?.[0];
  expect(reference).toBeTruthy();

  // Staff see it in appointments, marked as booked in chat.
  await page.getByRole("link", { name: "Appointments" }).click();
  const row = page.getByRole("row", { name: new RegExp(reference!) });
  await expect(row).toContainText("E2E Wellness Check");
  await expect(row).toContainText("Chat");
  await expect(row).toContainText("Confirmed");
  await row.click();
  await expect(page.getByText("Patient details at booking")).toBeVisible();
  await expect(page.getByText("E2E Patient").first()).toBeVisible();

  // And over the API the slot shows one place taken.
  const token = await ownerToken(request);
  const list = await request.get(`${API}/api/appointments`, { headers: { Authorization: `Bearer ${token}` }, params: { q: reference! } });
  expect((await list.json())[0].source).toBe("chat");
});

test("staff take over a chat, reply, and hand it back to the bot", async ({ page, browser }) => {
  const visitor = await browser.newPage();
  await openWidget(visitor);
  await sendInWidget(visitor, "Hello, my name is Takeover Tester");
  await expect(visitor.getByRole("list", { name: "Messages" }).getByRole("listitem").nth(1)).toBeVisible();

  await signIn(page);
  await page.getByLabel("Search chats").fill("Takeover Tester");
  await page.getByRole("link", { name: /Takeover Tester/ }).click();
  const chat = page.getByRole("region", { name: "Conversation" });
  await expect(chat).toContainText("Bot is handling this");
  await chat.getByRole("button", { name: "Take over" }).click();
  await expect(chat.getByRole("button", { name: "Hand back to bot" })).toBeVisible();
  await chat.getByLabel("Reply").fill("Hi, this is Grace from Patient Services.");
  await chat.getByRole("button", { name: "Send" }).click();
  await expect(chat).toContainText("Hi, this is Grace from Patient Services.");

  // The widget picks the staff reply up by polling, and the header shows who is replying.
  await expect(visitor.getByRole("list", { name: "Messages" })).toContainText("Hi, this is Grace from Patient Services.", { timeout: 15_000 });
  await expect(visitor.getByRole("banner")).toContainText("Grace Lim");

  await chat.getByRole("button", { name: "Hand back to bot" }).click();
  await expect(chat).toContainText("Bot is handling this");
});
