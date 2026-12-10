// Retake the README screenshots and the booking GIF from a running demo.
//
//   ADMIN_PASSWORD=... node scripts/capture-screenshots.mjs
//   python scripts/make_gif.py      # builds docs/images/widget-booking.gif from the frames
//
// Needs the seeded demo running: API (default http://localhost:8000), admin on :5173 and
// widget on :5174. Live models give the most realistic replies. Creates a few demo chats and
// one booking. The admin password is read from the environment and never written anywhere.
import { chromium } from "@playwright/test";
import { mkdirSync, rmSync } from "node:fs";
import { join } from "node:path";

const ADMIN = process.env.ADMIN_URL ?? "http://localhost:5173";
const WIDGET = process.env.WIDGET_URL ?? "http://localhost:5174";
const EMAIL = process.env.ADMIN_EMAIL ?? "owner@prominence-hospital.example";
const PASSWORD = process.env.ADMIN_PASSWORD;
if (!PASSWORD) throw new Error("Set ADMIN_PASSWORD to the demo owner's password");

const OUT = "docs/images";
const FRAMES = join("test-results", "gif-frames");
rmSync(FRAMES, { recursive: true, force: true });
mkdirSync(FRAMES, { recursive: true });

const browser = await chromium.launch();
const widgetContext = () => browser.newContext({ viewport: { width: 420, height: 760 } });
let frame = 0;
const snap = async (page, name) => page.screenshot({ path: join(OUT, `${name}.png`) });
const gifFrame = async (page, repeat = 1) => {
  for (let i = 0; i < repeat; i++) await page.screenshot({ path: join(FRAMES, `${String(frame++).padStart(3, "0")}.png`) });
};
const reply = (page) => page.locator("ol[aria-label='Messages'] > li").last();

async function openWidget(lang = "English") {
  const context = await widgetContext();
  const page = await context.newPage();
  await page.goto(WIDGET);
  await page.getByRole("button", { name: lang }).click();
  return page;
}

async function ask(page, text, wait) {
  await page.locator("#chat-input").fill(text);
  await page.locator("form button[type=submit]").click();
  await wait(page);
  await page.waitForTimeout(600);
}

// --- widget ------------------------------------------------------------------------------
{
  const page = await openWidget();
  await snap(page, "widget-consent");
  await page.getByRole("button", { name: "Agree and start chatting" }).click();
  await ask(page, "How much is the Essential screening, and do I need to fast?", (p) =>
    p.getByRole("list", { name: "Sources" }).last().waitFor({ timeout: 60_000 }),
  );
  await snap(page, "widget-answer-sources");
}
{
  const page = await openWidget();
  await page.getByRole("button", { name: "Agree and start chatting" }).click();
  await ask(page, "I have chest pain right now. What could it be?", (p) => p.getByText(/995/).first().waitFor({ timeout: 30_000 }));
  await snap(page, "widget-medical-guardrail");
}
{
  const page = await openWidget("中文");
  await page.getByRole("button", { name: "同意并开始聊天" }).click();
  await ask(page, "体检前需要空腹吗？", (p) => p.getByRole("list", { name: "资料来源" }).last().waitFor({ timeout: 60_000 }));
  await snap(page, "widget-multilingual");
}
{
  // The booking, recorded for the GIF as well.
  const page = await openWidget();
  await gifFrame(page, 3);
  await page.getByRole("button", { name: "Agree and start chatting" }).click();
  await gifFrame(page, 2);
  await page.locator("#chat-input").fill("Do I need to fast for the Comprehensive screening?");
  await gifFrame(page, 2);
  await page.locator("form button[type=submit]").click();
  await page.getByRole("list", { name: "Sources" }).last().waitFor({ timeout: 60_000 });
  await page.waitForTimeout(600);
  await gifFrame(page, 5);
  await page.locator("#chat-input").fill("Great, I'd like to book it");
  await gifFrame(page, 2);
  await page.locator("form button[type=submit]").click();
  // The assistant offers packages (pick Comprehensive) or goes straight to the slots.
  const pick = page.getByRole("button", { name: /Comprehensive Health Screening/ });
  const slot = page.getByRole("button", { name: /left$/ }).first();
  await Promise.race([pick.first().waitFor({ timeout: 60_000 }), slot.waitFor({ timeout: 60_000 })]);
  await page.waitForTimeout(600);
  await gifFrame(page, 4);
  if (await pick.first().isVisible()) {
    await pick.first().click();
    await slot.waitFor();
    await gifFrame(page, 3);
  }
  await slot.click();
  await page.getByLabel("Full name (as on your ID)").waitFor();
  await gifFrame(page, 2);
  await page.getByLabel("Full name (as on your ID)").fill("Aisha Rahman");
  await page.getByLabel("Date of birth").fill("1984-03-15");
  await page.getByLabel(/^Gender/).selectOption("female");
  await page.getByLabel("Phone (with country code)").fill("+65 9123 4567");
  await page.getByLabel(/^Email/).fill("aisha@example.com");
  await page.getByLabel("Nationality").fill("Singaporean");
  await page.getByLabel(/I agree to Prominence storing/).check();
  await snap(page, "widget-details");
  await gifFrame(page, 4);
  await page.getByRole("button", { name: "Continue" }).click();
  const addOns = page.getByText("Add to your visit?");
  const summary = page.getByText("Please check your booking");
  await Promise.race([addOns.waitFor(), summary.waitFor()]);
  if (await addOns.isVisible()) {
    await snap(page, "widget-addons");
    await gifFrame(page, 4);
    await page.locator("button[aria-pressed]").first().click();
    await gifFrame(page, 2);
    await page.getByRole("button", { name: "Add and continue" }).click();
    await summary.waitFor();
  }
  await page.waitForTimeout(400);
  await snap(page, "widget-summary");
  await gifFrame(page, 4);
  await page.getByRole("button", { name: "Confirm booking" }).click();
  await page.getByText(/You're booked · PH-/).waitFor();
  await page.waitForTimeout(500);
  await snap(page, "widget-booked");
  await gifFrame(page, 8);
}

// --- admin -------------------------------------------------------------------------------
{
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  await page.goto(ADMIN);
  await page.getByRole("button", { name: "Sign in" }).waitFor();
  await page.waitForTimeout(500); // the assistant's name loads from the settings
  await snap(page, "admin-signin");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("heading", { name: "Inbox" }).waitFor();

  // Inbox: open the most recent chat that ended in a booking.
  await page.getByRole("link", { name: /Aisha Rahman/ }).first().click();
  await page.getByRole("region", { name: "Conversation" }).getByText(/Booked PH-/).waitFor();
  await page.waitForTimeout(800);
  await snap(page, "admin-inbox");

  const pages = [
    ["models", "admin-models", "Models & budget"],
    ["usage", "admin-usage", "Usage"],
    ["knowledge-base", "admin-knowledge-base", "Knowledge base"],
    ["appointments", "admin-appointments", "Appointments"],
    ["schedule", "admin-schedule", "Schedule"],
    ["packages", "admin-packages", "Packages"],
    ["tickets", "admin-tickets", "Tickets"],
    ["patients", "admin-patients", "Patients"],
    ["chat-widget", "admin-chat-widget", "Chat widget"],
  ];
  for (const [path, name, heading] of pages) {
    await page.goto(`${ADMIN}/${path}`);
    await page.getByRole("heading", { name: heading, level: 1 }).waitFor();
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(700);
    await snap(page, name);
  }
}

await browser.close();
console.log(`Saved screenshots to ${OUT} and ${frame} GIF frames to ${FRAMES}`);
