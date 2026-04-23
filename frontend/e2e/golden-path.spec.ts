import { expect, test } from "@playwright/test";

/**
 * Slice 9 golden-path E2E — the machine-checkable version of the README.
 *
 * One test, runs against the live compose stack, covers every shipped
 * surface end-to-end:
 *
 *   login (seed) → forced password change → register a cluster →
 *   fleet sees it healthy → cluster overview populates four panels →
 *   node detail populates four panels → schema browser (databases →
 *   tables → column detail + CREATE statement) → run a SELECT and
 *   see real rows → run an INSERT and see the parser reject it →
 *   query history shows both → logout → /me redirects to /login.
 *
 * The assertions target real-world state — not "no exception". If a
 * field rename in a backend response breaks the UI, this test fails.
 * If a parser category regression lets an INSERT through, this test
 * fails. If an auth check is accidentally removed, this test fails.
 *
 * Expects a CLEAN compose stack (no prior admin password change, no
 * registered clusters). Run `./scripts/reset-demo.sh` first if state
 * is surprising — or just `docker compose down -v && up -d --wait`.
 */

const SEED_EMAIL = "admin@example.com";
const SEED_PASSWORD = process.env.HOIHO_SEED_PASSWORD ?? "change-me-please-12plus";
const NEW_PASSWORD = "slice-9-e2e-password-1234";

const CLUSTER_NAME = `e2e-${Date.now().toString(36)}`;

test.describe("hoiho golden path", () => {
  test("login → forced change → every surface → logout", async ({ page }) => {
    // -------- 1. login with seed creds --------
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: /sign in/i })).toBeVisible();

    await page.getByLabel(/email/i).fill(SEED_EMAIL);
    await page.getByLabel(/password/i).fill(SEED_PASSWORD);
    await page.getByRole("button", { name: /sign in/i }).click();

    // must_change_password=true → redirect to /change-password
    await page.waitForURL(/\/change-password$/);
    await expect(
      page.getByRole("heading", { name: /set a new password/i }),
    ).toBeVisible();

    // -------- 2. forced change --------
    await page.getByLabel(/current password/i).fill(SEED_PASSWORD);
    await page.getByLabel(/new password/i).first().fill(NEW_PASSWORD);
    await page.getByLabel(/confirm new password/i).fill(NEW_PASSWORD);
    await page.getByRole("button", { name: /set new password/i }).click();
    await page.waitForURL(/\/me$/);
    await expect(page.getByRole("heading", { name: /profile/i })).toBeVisible();

    // -------- 3. register a cluster --------
    await page.goto("/clusters/new");
    await expect(
      page.getByRole("heading", { name: /register a cluster/i }),
    ).toBeVisible();

    await page.getByLabel(/^name$/i).fill(CLUSTER_NAME);
    await page.getByLabel(/^tier$/i).selectOption("dev");
    await page.getByLabel(/^read url$/i).fill("http://clickhouse:8123");
    await page.getByLabel(/^read user$/i).fill("hoiho_ro");
    await page.getByLabel(/^read password$/i).fill("hoiho_ro_password");
    await page.getByRole("button", { name: /create cluster/i }).click();
    await page.waitForURL(/\/clusters$/);
    await expect(page.getByText(CLUSTER_NAME)).toBeVisible();

    // -------- 4. fleet view sees it healthy --------
    await page.goto("/fleet");
    await expect(page.getByRole("heading", { name: /^fleet$/i })).toBeVisible();

    const card = page
      .getByRole("list", { name: "clusters" })
      .locator("li")
      .filter({ hasText: CLUSTER_NAME });
    await expect(card).toBeVisible();
    await expect(card.getByText(/healthy/i).first()).toBeVisible();

    // -------- 5. cluster overview — four panels populated --------
    await card.getByRole("link", { name: /overview/i }).click();
    await page.waitForURL(/\/clusters\/[a-f0-9-]+\/overview$/);
    await expect(
      page.getByRole("heading", { name: CLUSTER_NAME }),
    ).toBeVisible();

    for (const panel of [/resources/i, /replication/i, /nodes/i, /active queries/i]) {
      await expect(page.getByRole("heading", { name: panel })).toBeVisible();
    }
    // Nodes panel carries at least one host row (system.clusters always has
    // the local server).
    await expect(page.getByRole("link", { name: /^localhost$/i })).toBeVisible();

    // -------- 6. node detail — four panels populated --------
    await page.getByRole("link", { name: /^localhost$/i }).click();
    await page.waitForURL(/\/clusters\/[a-f0-9-]+\/nodes\/localhost$/);
    for (const panel of [
      /^metrics$/i,
      /^recent errors$/i,
      /^active merges$/i,
      /^replication queue$/i,
    ]) {
      await expect(page.getByRole("heading", { name: panel })).toBeVisible();
    }
    // Uptime row in Metrics panel (label then value).
    await expect(page.getByText(/^uptime$/i).first()).toBeVisible();

    // -------- 7. schema browser: databases → tables → columns + CREATE --------
    await page.getByRole("link", { name: /^clusters$/i }).first().click();
    await page.waitForURL(/\/clusters$/);

    await page
      .getByRole("link", { name: new RegExp(`Browse schema of ${CLUSTER_NAME}`, "i") })
      .click();
    await page.waitForURL(/\/clusters\/[a-f0-9-]+\/schema$/);
    await expect(page.getByRole("heading", { name: /databases/i })).toBeVisible();
    await expect(page.getByText("demo").first()).toBeVisible();
    await expect(page.getByText("system").first()).toBeVisible();

    await page.getByRole("link", { name: "demo" }).first().click();
    await page.waitForURL(/\/clusters\/[a-f0-9-]+\/schema\/demo$/);
    await expect(
      page.getByRole("link", { name: "events", exact: true }),
    ).toBeVisible();

    await page.getByRole("link", { name: "events", exact: true }).click();
    await page.waitForURL(/\/clusters\/[a-f0-9-]+\/schema\/demo\/events$/);
    await expect(page.getByRole("heading", { name: /^columns$/i })).toBeVisible();
    await expect(
      page.getByRole("heading", { name: /create statement/i }),
    ).toBeVisible();
    // CREATE TABLE block must include the four seeded columns.
    for (const col of ["id", "ts", "user_id", "kind"]) {
      await expect(page.getByText(col).first()).toBeVisible();
    }

    // -------- 8. run a SELECT (sample-rows flow, pre-filled editor) --------
    await page.getByRole("link", { name: /sample 10 rows/i }).click();
    await page.waitForURL(/\/clusters\/[a-f0-9-]+\/query\?sql=/);
    // Editor pre-filled. Clear + replace with a count query so we assert on
    // a known exact number (1000) rather than 10 arbitrary rows.
    const editor = page.getByLabel(/^sql/i);
    await editor.fill("SELECT count(*) AS n FROM demo.events");
    await page.getByRole("button", { name: /^run$/i }).click();

    // Result panel shows 1 row with the value 1000.
    await expect(page.getByText(/1 rows/i)).toBeVisible();
    await expect(page.getByText(/^1000$/)).toBeVisible();

    // -------- 9. parser rejects INSERT loudly --------
    await editor.fill("INSERT INTO demo.events VALUES (1, now(), 1, 'click')");
    await page.getByRole("button", { name: /^run$/i }).click();
    await expect(page.getByText(/READ_ONLY_VIOLATION/i)).toBeVisible();
    await expect(
      page.getByText(/top-level statement type Insert is not permitted/i),
    ).toBeVisible();

    // -------- 10. query history shows both runs --------
    await page.goto("/queries");
    await expect(
      page.getByRole("heading", { name: /query history/i }),
    ).toBeVisible();
    // The executed row (SELECT count) and the rejected row (INSERT) both
    // need to show up. Look for badge text rather than full SQL — the SQL
    // preview is truncated in the UI.
    await expect(page.getByText(/executed/i).first()).toBeVisible();
    await expect(page.getByText(/rejected/i).first()).toBeVisible();

    // -------- 11. logout → /me 401s --------
    await page.goto("/me");
    await page.getByRole("button", { name: /sign out/i }).click();
    await page.waitForURL(/\/login$/);

    // /me should redirect unauthenticated users back to /login.
    await page.goto("/me");
    await page.waitForURL(/\/login$/);
  });
});
