import { expect, test } from "@playwright/test";
import { resetSession, signIn } from "./helpers";

test.describe("auth and shell", () => {
  test("rejects a key shorter than 8 characters", async ({ page }) => {
    await resetSession(page);
    await page.getByLabel("API key").fill("short");
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByTestId("login-form")).toBeVisible();
    const valid = await page.locator("#api-key").evaluate((el: HTMLInputElement) => el.validity.valid);
    expect(valid).toBe(false);
  });

  test("rejects a wrong key and stays on the sign-in form", async ({ page }) => {
    await resetSession(page);
    await page.getByLabel("API key").fill("wrong-admin-key-value");
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByTestId("login-error")).toContainText(/invalid api key/i);
    await expect(page.getByRole("heading", { name: "Sign in to the control center" })).toBeVisible();
  });

  test("signs in, survives reload, toggles theme, and signs out", async ({ page }) => {
    await signIn(page);
    await page.reload();
    await expect(page.getByRole("heading", { name: "Playground" })).toBeVisible();
    await expect(page.getByTestId("login-form")).toHaveCount(0);

    const before = await page.evaluate(() => document.documentElement.dataset.theme);
    const toggle = before === "light" ? "Dark" : "Light";
    await page.getByRole("button", { name: toggle, exact: true }).click();
    await expect.poll(() => page.evaluate(() => document.documentElement.dataset.theme)).not.toBe(before);
    await expect(page.getByRole("button", { name: before === "light" ? "Light" : "Dark", exact: true })).toBeVisible();

    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByTestId("login-form")).toBeVisible();
  });
});
