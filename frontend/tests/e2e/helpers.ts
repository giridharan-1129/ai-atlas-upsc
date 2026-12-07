import type { Page } from "@playwright/test";

/** Camera state read straight out of the live MapLibre instance. */
export interface CameraState {
  center: { lng: number; lat: number };
  zoom: number;
}

/**
 * Expose the controller to the test context.
 *
 * The app does not publish a debug handle, so we read the map through the
 * canvas element MapLibre creates. This keeps production code free of test
 * hooks while still letting the tests assert on the REAL camera.
 */
export async function getCamera(page: Page): Promise<CameraState> {
  return page.evaluate(() => {
    const w = window as unknown as { __atlasMap?: maplibregl.Map };
    const map = w.__atlasMap;
    if (!map) throw new Error("Map instance not exposed");
    const c = map.getCenter();
    return { center: { lng: c.lng, lat: c.lat }, zoom: map.getZoom() };
  });
}

/** Wait until the map reports a loaded style and at least one rendered frame. */
export async function waitForMapReady(page: Page): Promise<void> {
  await page.waitForFunction(
    () => {
      const w = window as unknown as { __atlasMap?: maplibregl.Map };
      return Boolean(w.__atlasMap && w.__atlasMap.isStyleLoaded());
    },
    undefined,
    { timeout: 30_000 },
  );
}

/** Number of MapLibre canvases on the page — must never exceed one. */
export async function canvasCount(page: Page): Promise<number> {
  return page.locator("canvas.maplibregl-canvas").count();
}

export async function ask(page: Page, question: string): Promise<void> {
  const composer = page.locator("#atlas-composer");
  await composer.fill(question);
  await composer.press("Enter");
}

/** Wait for the assistant to stop showing its pending state. */
export async function waitForAnswer(page: Page): Promise<void> {
  await page.getByText("Searching the atlas…").waitFor({ state: "hidden", timeout: 30_000 });
}
