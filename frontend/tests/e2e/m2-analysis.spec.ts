import { expect, test } from "@playwright/test";

// M2 end-to-end: run the reference analysis, see a problem, go from its quote to the provision.
// Needs a running stack with a worker that can reach api.sejm.gov.pl (or acts already synced).
const username = process.env.PLAAI_E2E_USERNAME ?? "owner";
const password = process.env.PLAAI_E2E_PASSWORD ?? "";

test("analysis → problem → provision", async ({ page }) => {
  test.skip(!password, "PLAAI_E2E_PASSWORD is not set");
  test.setTimeout(6 * 60_000);

  await page.goto("/login");
  await page.getByLabel("Nazwa użytkownika").fill(username);
  await page.getByLabel("Hasło").fill(password);
  await page.getByRole("button", { name: "Zaloguj" }).click();
  await expect(page.getByRole("link", { name: "Analizy" })).toBeVisible();

  // Sync the starter acts if the corpus is empty.
  await page.goto("/acts");
  await expect(page.getByRole("heading", { name: "Akty prawne" })).toBeVisible();
  if ((await page.locator("a[href^='/acts/']").count()) === 0) {
    await page.goto("/analyses");
    await page.getByRole("button", { name: "Synchronizuj akty Fazy A z API Sejmu" }).click();
    // the page refreshes every 5 s; wait until the sync job has finished
    await expect(page.getByText(/sync_corpus · Zakończone/)).toBeVisible({ timeout: 4 * 60_000 });
  }

  await page.goto("/analyses");
  await page.getByLabel("Rodzaj analizy").selectOption("BROKEN_REFERENCE");
  await expect(page.getByTestId("estimate")).toBeVisible();
  await page.getByRole("button", { name: "Uruchom analizę" }).click();
  await expect(page.getByText("Analiza dodana do kolejki.")).toBeVisible();
  await expect(page.getByText("Zakończona").first()).toBeVisible({ timeout: 60_000 });

  await page.goto("/issues?issue_type=BROKEN_REFERENCE");
  const firstIssue = page.locator("table a[href^='/issues/']").first();
  await expect(firstIssue).toBeVisible();
  await firstIssue.click();

  await expect(page.getByRole("heading", { name: "Dowody i cytaty" })).toBeVisible();
  await expect(page.getByText("Cytat zweryfikowany").first()).toBeVisible();
  const provisionLink = page.locator("a[href*='/acts/'][href*='#p-']").first();
  const logicalId = (await provisionLink.textContent())?.trim() ?? "";
  expect(logicalId).toMatch(/^DU\/\d{4}\/\d+:/);
  await provisionLink.click();

  await expect(page).toHaveURL(/\/acts\/[^#]+#p-/);
  const provision = page.locator(`[data-logical-id="${logicalId}"]`);
  await expect(provision).toBeVisible();
  await expect(provision).toBeInViewport();
});
