import { expect, test } from "@playwright/test";

import { ask, canvasCount, getCamera, waitForAnswer, waitForMapReady } from "./helpers";

/**
 * End-to-end coverage of the journeys that define this product.
 *
 * These run against the real API and the real tile provider. Where a test
 * asserts on camera position it reads the live MapLibre instance, so a passing
 * run genuinely means the map moved.
 */

test.describe("Atlas workspace", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/");
  });

  test("A — shell and chat are usable, and exactly one map is created", async ({ page }) => {
    // The composer must be interactive before tiles finish loading.
    await expect(page.locator("#atlas-composer")).toBeVisible();

    await waitForMapReady(page);
    expect(await canvasCount(page)).toBe(1);

    // No blocking full-screen spinner once ready.
    await expect(page.getByText("Loading map…")).toBeHidden();
  });

  test("B — point lookup flies the camera to the verified coordinate", async ({ page }) => {
    await waitForMapReady(page);
    const before = await getCamera(page);

    await ask(page, "Show the Nathu La pass");
    await waitForAnswer(page);

    await expect(page.getByText(/Nathu La is a mountain pass/i)).toBeVisible();

    // Nathu La sits at 88.83E, 27.39N. The camera must land on it.
    await expect
      .poll(async () => (await getCamera(page)).center.lng, { timeout: 15_000 })
      .toBeGreaterThan(88.0);
    const after = await getCamera(page);
    expect(after.center.lat).toBeGreaterThan(26.5);
    expect(after.center.lat).toBeLessThan(28.5);
    // A pass gets a close zoom, not a country-level one.
    expect(after.zoom).toBeGreaterThan(before.zoom);
    expect(after.zoom).toBeGreaterThan(8);
  });

  test("C — line feature fits its full extent, not a point in the middle", async ({ page }) => {
    await waitForMapReady(page);

    await ask(page, "Show the Godavari");
    await waitForAnswer(page);

    await expect(page.getByText(/Godavari is a river/i)).toBeVisible();

    // The Godavari spans roughly 73.5E–82.3E; fitting it must leave the camera
    // well zoomed out compared with a point lookup.
    await expect
      .poll(async () => (await getCamera(page)).center.lng, { timeout: 15_000 })
      .toBeGreaterThan(74);
    const camera = await getCamera(page);
    expect(camera.center.lng).toBeLessThan(83);
    expect(camera.zoom).toBeLessThan(9);
  });

  test("D — category + region filter returns a bounded, selectable list", async ({ page }) => {
    await waitForMapReady(page);

    await ask(page, "Show national parks in Madhya Pradesh");
    await waitForAnswer(page);

    await expect(page.getByText(/national parks in Madhya Pradesh/i)).toBeVisible();
    await expect(page.getByRole("button", { name: /Kanha National Park/ })).toBeVisible();

    // Selecting a result focuses it and opens the detail panel.
    await page.getByRole("button", { name: /Bandhavgarh National Park/ }).first().click();
    await expect(
      page.getByRole("complementary", { name: "Entity details" }),
    ).toBeVisible();
  });

  test("E — relation query highlights the subject and its tributaries", async ({ page }) => {
    await waitForMapReady(page);

    await ask(page, "Show the tributaries of the Godavari");
    await waitForAnswer(page);

    await expect(page.getByText(/tributaries of the Godavari/i)).toBeVisible();
    await expect(page.getByRole("button", { name: /Indravati/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /Wainganga/ })).toBeVisible();
  });

  test("F — ambiguous query asks for clarification and does NOT move the map", async ({
    page,
  }) => {
    await waitForMapReady(page);
    const before = await getCamera(page);

    await ask(page, "Show Kanha");
    await waitForAnswer(page);

    await expect(page.getByText(/matches more than one feature/i)).toBeVisible();
    await expect(page.getByRole("button", { name: "Kanha National Park" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Kanha Tiger Reserve" })).toBeVisible();

    // The camera must be untouched: guessing is explicitly forbidden.
    const after = await getCamera(page);
    expect(after.center.lng).toBeCloseTo(before.center.lng, 3);
    expect(after.center.lat).toBeCloseTo(before.center.lat, 3);
    expect(after.zoom).toBeCloseTo(before.zoom, 3);
  });

  test("G — unknown entity does not fabricate anything or move the map", async ({ page }) => {
    await waitForMapReady(page);
    const before = await getCamera(page);

    await ask(page, "Show the Atlantis Mountains");
    await waitForAnswer(page);

    await expect(page.getByText(/could not find/i)).toBeVisible();
    await expect(page.getByText(/The map has not moved\./i)).toBeVisible();

    const after = await getCamera(page);
    expect(after.center.lng).toBeCloseTo(before.center.lng, 3);
    expect(after.zoom).toBeCloseTo(before.zoom, 3);
  });

  test("H — rapid successive queries: only the latest answer controls the map", async ({
    page,
  }) => {
    await waitForMapReady(page);

    const composer = page.locator("#atlas-composer");
    await composer.fill("Show the Himalayas");
    await composer.press("Enter");
    // Submit a second question immediately, before the first can resolve.
    await composer.fill("Show the Western Ghats");
    await composer.press("Enter");

    await waitForAnswer(page);
    await expect(page.getByText(/Western Ghats is a mountain range/i)).toBeVisible();

    // The Western Ghats sit around 75E/14N; the Himalayas around 84E/30N.
    // Landing in the north would mean a stale response won.
    await expect
      .poll(async () => (await getCamera(page)).center.lat, { timeout: 15_000 })
      .toBeLessThan(22);
    const camera = await getCamera(page);
    expect(camera.center.lng).toBeLessThan(80);
  });

  test("I — follow-up question resolves the pronoun from conversation context", async ({
    page,
  }) => {
    await waitForMapReady(page);

    await ask(page, "Show the Godavari");
    await waitForAnswer(page);

    await ask(page, "Which states does it flow through?");
    await waitForAnswer(page);

    await expect(page.getByText(/Godavari flows through/i)).toBeVisible();
    await expect(page.getByText(/Maharashtra/)).toBeVisible();
  });

  test("J — conceptual question answers text-first with verified examples", async ({
    page,
  }) => {
    await waitForMapReady(page);

    await ask(page, "What is the difference between a gulf and a strait?");
    await waitForAnswer(page);

    await expect(page.getByText(/A gulf is a large area of sea/i)).toBeVisible();
    await expect(page.getByText(/Verified examples in this atlas/i)).toBeVisible();
  });

  test("K — the map instance survives a full conversation and panel changes", async ({
    page,
  }) => {
    await waitForMapReady(page);

    const handleBefore = await page.evaluate(
      () => (window as unknown as { __atlasMap?: { _mapId?: number } }).__atlasMap?._mapId,
    );

    await ask(page, "Show the Western Ghats");
    await waitForAnswer(page);
    await ask(page, "Show the Nathu La pass");
    await waitForAnswer(page);

    // Open and close the layer panel and the details panel.
    await page.getByRole("button", { name: "Show layers" }).first().click();
    await expect(page.getByRole("group", { name: "Map layers" })).toBeVisible();
    await page.getByRole("button", { name: "Close layers" }).click();

    expect(await canvasCount(page)).toBe(1);
    const handleAfter = await page.evaluate(
      () => (window as unknown as { __atlasMap?: { _mapId?: number } }).__atlasMap?._mapId,
    );
    expect(handleAfter).toBe(handleBefore);
  });

  test("L — layer toggling filters without reloading the map", async ({ page }) => {
    await waitForMapReady(page);

    await page.getByRole("button", { name: "Show layers" }).first().click();
    const panel = page.getByRole("group", { name: "Map layers" });
    await expect(panel).toBeVisible();

    await panel.getByRole("button", { name: "Hide all" }).click();
    await expect(panel.getByRole("button", { name: "Show all" })).toBeVisible();

    // Still exactly one map, still ready.
    expect(await canvasCount(page)).toBe(1);
    await waitForMapReady(page);
  });

  test("M — keyboard: the composer is reachable and Enter submits", async ({ page }) => {
    await waitForMapReady(page);

    await page.locator("#atlas-composer").focus();
    await page.keyboard.type("Show the Thar Desert");
    await page.keyboard.press("Enter");
    await waitForAnswer(page);

    await expect(page.getByText(/Thar Desert is a desert/i)).toBeVisible();
  });
});

test.describe("Backend failure handling", () => {
  test("N — an API failure shows a retryable error and keeps the draft", async ({ page }) => {
    await page.goto("/");
    await waitForMapReady(page);

    await page.route("**/api/v1/chat", (route) => route.abort("failed"));

    await ask(page, "Show the Godavari");

    await expect(page.getByText(/Could not reach the atlas service/i)).toBeVisible();
    await expect(page.getByRole("button", { name: /Try again/ })).toBeVisible();
    // The question the student typed must not be lost.
    await expect(page.locator("#atlas-composer")).toHaveValue("Show the Godavari");
  });
});
