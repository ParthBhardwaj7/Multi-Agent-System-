import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

test.describe("every page renders real data", () => {
  test.beforeEach(async ({ page }) => {
    await signIn(page);
  });

  test("overview shows live counts and dependencies", async ({ page }) => {
    await page.getByRole("button", { name: "Overview" }).click();
    await expect(page.getByTestId("page-overview")).toBeVisible();
    for (const label of ["Conversations", "Messages", "Agent runs", "Saved facts"]) {
      const card = page.getByRole("heading", { name: label }).locator("xpath=..");
      await expect(card.locator(".stat")).toHaveText(/^\d+$/);
    }
    for (const name of ["postgres", "redis", "llm_provider", "search"]) {
      await expect(page.getByText(new RegExp(`${name}:`))).toBeVisible();
    }
  });

  test("playground opens a persisted conversation", async ({ page }) => {
    await page.getByRole("button", { name: "Playground" }).click();
    const list = page.getByTestId("conversation-list");
    const first = list.getByRole("button").first();
    await expect(first).toBeVisible();
    const title = (await first.innerText()).split("\n")[0].trim();
    await first.click();
    await expect(page.getByTestId("messages")).toContainText(title.slice(0, 40));
  });

  test("agent runs filter and row detail", async ({ page }) => {
    await page.getByRole("button", { name: "Agent Runs" }).click();
    await expect(page.getByTestId("page-runs")).toBeVisible();
    await expect(page.locator("tbody tr").first()).toBeVisible();
    await page.getByTestId("agent-filter").selectOption("router");
    const agents = page.locator("tbody tr td:nth-child(2)");
    await expect(agents.first()).toHaveText("router");
    const count = await agents.count();
    for (let index = 0; index < count; index += 1) {
      await expect(agents.nth(index)).toHaveText("router");
    }
    await agents.first().click();
    await expect(page.getByTestId("run-detail")).toContainText("Prompt version");
    await expect(page.getByTestId("run-detail")).not.toContainText("Select a row");
  });

  test("memory lists facts and recalls a score", async ({ page }) => {
    await page.getByRole("button", { name: "Memory" }).click();
    await expect(page.getByText("local-hash-v1").first()).toBeVisible();
    await page.getByLabel("Query").fill("shipping method");
    await page.getByRole("button", { name: "Recall" }).click();
    await expect(page.getByText(/score \d+\.\d+/).first()).toBeVisible();
  });

  test("database inspector is read-only", async ({ page }) => {
    await page.getByRole("navigation", { name: "Primary" }).getByRole("button", { name: "Database" }).click();
    await expect(page.getByRole("heading", { name: "documents" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "faqs" })).toBeVisible();
    await expect(page.getByText("Your conversations")).toBeVisible();
    await expect(page.getByText("Checkpoint contents and database credentials are not exposed.")).toBeVisible();
    await expect(page.getByTestId("page-database").locator("textarea")).toHaveCount(0);
    await expect(page.getByText(/postgresql:\/\//)).toHaveCount(0);
  });

  test("security lab checks missing auth and compiler probes", async ({ page }) => {
    await page.getByRole("button", { name: "Security Lab" }).click();
    await page.getByRole("button", { name: "Check missing auth" }).click();
    await expect(page.getByTestId("auth-result")).toContainText("HTTP 401");
    await page.getByRole("button", { name: "Run probes" }).click();
    await expect(page.getByTestId("probe-summary")).toContainText("9 / 9 passed · SQL executed: false");
    await expect(page.getByTestId("probe-results").getByText("fail", { exact: true })).toHaveCount(0);
  });

  test("performance separates live readiness from the recorded benchmark", async ({ page }) => {
    await page.getByRole("button", { name: "Performance" }).click();
    await expect(page.getByText("FakeLLMProvider")).toBeVisible();
    await expect(page.getByText(/Recorded orchestration overhead/)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Live readiness" }).locator("xpath=..")).toContainText(/postgres|ready/);
  });

  test("evaluations show the recorded 450-case file", async ({ page }) => {
    await page.getByRole("button", { name: "Evaluations" }).click();
    await expect(page.getByText(/docs\/evaluation\//)).toBeVisible();
    await expect(page.getByText(/450 cases/)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Routing accuracy" }).locator("xpath=..").locator(".stat")).toContainText("%");
  });

  test("settings hides secrets", async ({ page }) => {
    await page.getByRole("button", { name: "Settings" }).click();
    await expect(page.getByText(/"status": "ok"/)).toBeVisible();
    const text = await page.getByTestId("page-settings").innerText();
    expect(text).not.toContain("gsk_");
    expect(text).not.toContain("tvly-");
    expect(text).not.toContain("postgresql://");
    expect(text).toContain("openai/gpt-oss-20b");
  });
});
