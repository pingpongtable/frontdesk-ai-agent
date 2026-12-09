import { expect, test } from "@playwright/test";

test("widget shows the chat input", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByLabel("Message")).toBeVisible();
});
