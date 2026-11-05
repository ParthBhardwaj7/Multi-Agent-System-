import { expect, test } from "@playwright/test";
import { signIn } from "./helpers";

test.describe.configure({ mode: "serial" });

test.describe("playground actions", () => {
  test.beforeEach(async ({ page }) => {
    await signIn(page);
    await page.getByRole("button", { name: "Playground" }).click();
  });

  test("example chips fill the composer and send stays disabled when empty", async ({ page }) => {
    await expect(page.getByRole("button", { name: "Send" })).toBeDisabled();
    await page.getByTestId("page-playground").getByRole("button", { name: "Database" }).click();
    await expect(page.getByTestId("composer")).toHaveValue(/return policy/i);
    await page.getByRole("button", { name: "New conversation" }).click();
    await expect(page.getByTestId("messages")).toContainText("Ask a question");
    await expect(page.getByTestId("graph-router")).toContainText("pending");
  });

  test("JSON transport routes a database question and completes the graph", async ({ page }) => {
    test.setTimeout(180_000);
    await page.getByLabel("Transport").selectOption("json");
    await page.getByTestId("composer").fill("Look up the return policy in our documents.");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.getByTestId("messages")).toContainText(/database · database/, { timeout: 90_000 });
    await expect(page.getByTestId("graph-end")).not.toContainText("pending");
    await expect(page.getByTestId("messages")).toContainText("30 days");
  });

  test("SSE transport streams a greeting and the turn can be deleted", async ({ page }) => {
    test.setTimeout(180_000);
    const greeting = `Hello, how are you today? suite-${Date.now()}`;
    const listed = page.getByTestId("conversation-list").getByRole("button", { name: greeting });
    await page.getByLabel("Transport").selectOption("sse");
    await page.getByTestId("composer").fill(greeting);
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.getByTestId("graph-router")).not.toContainText("pending", { timeout: 90_000 });
    await expect(page.getByTestId("messages").locator("article").nth(1)).toBeVisible({ timeout: 90_000 });
    await expect(listed).toBeVisible();
    await page.getByTestId("delete-conversation").click();
    await expect(listed).toHaveCount(0);
  });
});
