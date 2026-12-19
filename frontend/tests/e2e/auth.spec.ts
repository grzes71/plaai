import { expect, test } from "@playwright/test";

const username = process.env.PLAAI_E2E_USERNAME ?? "owner";
const password = process.env.PLAAI_E2E_PASSWORD ?? "";

test("anonymous user is redirected to login", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
});

test("login shows the dashboard, logout returns to login", async ({ page }) => {
  test.skip(!password, "PLAAI_E2E_PASSWORD is not set");

  await page.goto("/login");
  await page.getByLabel("Nazwa użytkownika").fill(username);
  await page.getByLabel("Hasło").fill(password);
  await page.getByRole("button", { name: "Zaloguj" }).click();

  await expect(
    page.getByRole("heading", { name: "TOP 10 potencjalnych problemów legislacyjnych" }),
  ).toBeVisible();

  await page.getByRole("button", { name: "Wyloguj" }).click();
  await expect(page).toHaveURL(/\/login$/);
});

test("wrong password shows an error", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Nazwa użytkownika").fill(username);
  await page.getByLabel("Hasło").fill("definitely-wrong-password");
  await page.getByRole("button", { name: "Zaloguj" }).click();
  await expect(page.getByText("Niepoprawna nazwa użytkownika lub hasło")).toBeVisible();
});
