import fs from "node:fs";
import path from "node:path";
import { expect, type Page } from "@playwright/test";

export function adminKey(): string {
  if (process.env.BOOTSTRAP_ADMIN_API_KEY) return process.env.BOOTSTRAP_ADMIN_API_KEY;
  const envPath = path.resolve(process.cwd(), "../.env");
  const text = fs.readFileSync(envPath, "utf8");
  const match = text.match(/^BOOTSTRAP_ADMIN_API_KEY=(.*)$/m);
  if (!match?.[1]) throw new Error("BOOTSTRAP_ADMIN_API_KEY is not set");
  return match[1].trim();
}

export async function resetSession(page: Page): Promise<void> {
  await page.goto("/");
  await page.evaluate(() => sessionStorage.clear());
  await page.reload();
}

export async function signIn(page: Page): Promise<void> {
  await resetSession(page);
  await page.getByLabel("API key").fill(adminKey());
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByRole("heading", { name: "Control Center" })).toBeVisible();
  await expect(page.getByText("admin", { exact: true })).toBeVisible();
}
