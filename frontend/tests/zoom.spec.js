import { test, expect } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route(/https:\/\/(.*\.)?(tile\.openstreetmap\.org|tiles\.stadiamaps\.com|fonts\.googleapis\.com|fonts\.gstatic\.com)\//, (route) => route.abort());
  await page.goto("/");
  await expect(page.locator(".leaflet-container")).toBeVisible();
});

test("small wheel movements animate through fractional 2D zoom levels", async ({ page }) => {
  const map = page.locator(".leaflet-container");
  const box = await map.boundingBox();
  await page.mouse.move(box.x + box.width * 0.6, box.y + box.height * 0.55);
  const samples = page.evaluate(() => new Promise((resolve) => {
    const values = [];
    const started = performance.now();
    const sample = () => {
      const tiles = document.querySelector(".leaflet-tile-container");
      values.push(new DOMMatrix(getComputedStyle(tiles).transform).a);
      if (performance.now() - started < 650) requestAnimationFrame(sample);
      else resolve(values);
    };
    requestAnimationFrame(sample);
  }));
  await page.mouse.wheel(0, -20);
  const scales = await samples;
  // A visible tween, ending between integer tile zoom levels instead of snapping.
  expect(new Set(scales.map((scale) => scale.toFixed(4))).size).toBeGreaterThan(3);
  const finalScale = scales.at(-1);
  expect(finalScale).toBeGreaterThan(1);
  expect(finalScale).toBeLessThan(1.5);
  await expect(page.locator(".leaflet-zoom-anim")).toHaveCount(0);
});

test("rapid zoom-button presses all apply and stop at the map limit", async ({ page }) => {
  const zoomOut = page.getByRole("button", { name: "Zoom out", exact: true });
  await zoomOut.click();
  await zoomOut.click();
  await expect(zoomOut).toBeDisabled();
  await expect(page.locator(".leaflet-zoom-anim")).toHaveCount(0);
  await page.getByRole("button", { name: "Zoom in", exact: true }).click();
  await expect(zoomOut).toBeEnabled();
});

test("reduced-motion preference disables the 2D zoom animation", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.reload();
  const map = page.locator(".leaflet-container");
  await expect(map).toBeVisible();
  await page.getByRole("button", { name: "Zoom out", exact: true }).click();
  await page.getByRole("button", { name: "Zoom out", exact: true }).click();
  await expect(page.getByRole("button", { name: "Zoom out", exact: true })).toBeDisabled();
  await expect(page.locator(".leaflet-zoom-anim")).toHaveCount(0);
});

test("a location shortcut can interrupt a zoom without losing its destination", async ({ page }) => {
  await page.getByRole("button", { name: "Zoom in", exact: true }).click();
  await expect(page.locator(".leaflet-zoom-anim")).toHaveCount(1);
  await page.locator(".place-button").last().click();
  await expect(page.locator(".download-value")).toBeVisible();
  await expect(page.locator(".leaflet-zoom-anim")).toHaveCount(0);
  await page.locator(".leaflet-container").scrollIntoViewIfNeeded();
  await expect(page.locator(".selected-tooltip")).toBeInViewport();
  await expect(page.locator(".coordinates")).toContainText("20.97190");
});
