import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { radiusFeature, towerModelFeatures } from "../src/map3d.js";

// Real WebGL rendering with a deterministic 60 m building vector-tile fixture.
test.use({ launchOptions: { args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] } });
const buildingTile = readFileSync(new URL("./fixtures/building.pbf", import.meta.url));
const transparentTile = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABpfZFQAAAAABJRU5ErkJggg==", "base64");

test.beforeEach(async ({ page }) => {
  await page.route(/https:\/\/.*(tile\.openstreetmap\.org|tiles\.stadiamaps\.com)\//, (route) => route.fulfill({ contentType: "image/png", body: transparentTile }));
  await page.route("https://tiles.openfreemap.org/planet", (route) => route.fulfill({ json: {
    tilejson: "3.0.0", tiles: ["https://tiles.openfreemap.org/test/{z}/{x}/{y}.pbf"], minzoom: 0, maxzoom: 14,
    vector_layers: [{ id: "building", fields: { render_height: "Number", render_min_height: "Number" } }],
  } }));
  await page.route("https://tiles.openfreemap.org/test/**", (route) => route.fulfill({ contentType: "application/x-protobuf", body: buildingTile }));
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Hoàn Kiếm", exact: true })).toBeEnabled();
});

test("3D preserves predictions, renders buildings, and returns to 2D", async ({ page }) => {
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => { if (message.text().startsWith("3D map data:")) errors.push(message.text()); });
  await page.getByRole("button", { name: "Hoàn Kiếm", exact: true }).click();
  await expect(page.locator(".download-value")).toBeVisible();
  const prediction = await page.locator(".download-value").textContent();
  const tiles = [];
  page.on("requestfinished", (request) => { if (request.url().includes("/test/")) tiles.push(request.url()); });
  await page.getByRole("button", { name: "3D", exact: true }).click();
  await expect(page.getByRole("button", { name: "3D", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".maplibregl-canvas")).toBeVisible();
  await expect(page.locator(".map-3d-loading")).toHaveCount(0, { timeout: 15000 });
  await expect.poll(() => tiles.length).toBeGreaterThan(0);
  await expect(page.locator(".prediction-popup")).toContainText("500 m radius");
  await expect(page.locator(".download-value")).toHaveText(prediction);
  await page.getByRole("button", { name: "Map layers", exact: true }).click();
  await page.getByRole("checkbox", { name: "Tower locations", exact: true }).check();
  await expect(page.getByText("Tower models · illustrative heights", { exact: true })).toBeVisible();
  await page.getByRole("checkbox", { name: "Tower locations", exact: true }).uncheck();
  await expect(page.getByText("Tower models · illustrative heights", { exact: true })).toHaveCount(0);
  await page.getByRole("checkbox", { name: "Tower locations", exact: true }).check();
  await page.getByRole("radio", { name: "Detailed streets", exact: true }).check();
  await page.getByRole("button", { name: "Map layers", exact: true }).click();
  await page.getByRole("button", { name: "Cầu Giấy", exact: true }).click();
  await expect(page.locator(".coordinates")).toContainText("21.03620");
  await expect(page.locator(".prediction-popup")).toContainText("Mbps");
  await page.getByRole("button", { name: "Reset 3D orientation", exact: true }).click();
  await expect(page.locator(".download-value")).toBeVisible();
  const canvas = page.locator(".maplibregl-canvas");
  const box = await canvas.boundingBox();
  const response = page.waitForResponse((res) => res.url().includes("/api/predict?"));
  await canvas.click({ position: { x: box.width * 0.7, y: box.height * 0.7 } });
  expect((await response).status()).toBe(200);
  await expect(page.locator(".prediction-popup")).toContainText("Mbps");
  await page.screenshot({ path: test.info().outputPath("3d-map.png") });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("button", { name: "2D", exact: true }).click();
  await expect(page.locator(".leaflet-container")).toBeVisible();
  await expect(page.locator(".selected-tooltip")).toContainText("Mbps");
  await expect(page.getByText("Tower models · illustrative heights", { exact: true })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("tower models have closed footprints and elevated antenna panels at each cell location", () => {
  const towers = [{ tower_id: "a", latitude: 21.0285, longitude: 105.8542 }, { tower_id: "b", latitude: 21.0362, longitude: 105.7906 }];
  const models = towerModelFeatures(towers);
  expect(models.features).toHaveLength(14);
  for (const tower of towers) {
    const parts = models.features.filter((feature) => feature.properties.id === tower.tower_id);
    expect(parts).toHaveLength(7);
    expect(parts.filter((part) => part.properties.base === 31)).toHaveLength(3);
    for (const part of parts) {
      expect(part.properties.height).toBeGreaterThan(part.properties.base);
      const ring = part.geometry.coordinates[0];
      expect(ring[0]).toEqual(ring.at(-1));
      for (const [lon, lat] of ring) {
        expect(Math.abs(lat - tower.latitude)).toBeLessThan(0.0001);
        expect(Math.abs(lon - tower.longitude)).toBeLessThan(0.0001);
      }
    }
  }
  expect(towerModelFeatures([]).features).toEqual([]);
});

test("a browser without WebGL returns to usable 2D", async ({ page }) => {
  await page.addInitScript(() => {
    const getContext = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (type, ...args) {
      if (type.startsWith("webgl") || type === "experimental-webgl") return null;
      return getContext.call(this, type, ...args);
    };
  });
  await page.reload();
  await page.getByRole("button", { name: "3D", exact: true }).click();
  await expect(page.locator(".map-notice")).toContainText("continue in 2D");
  await expect(page.getByRole("button", { name: "2D", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".leaflet-container")).toBeVisible();
  await page.getByRole("button", { name: "Hoàn Kiếm", exact: true }).click();
  await expect(page.locator(".download-value")).toBeVisible();
});

test("the 3D prediction circle uses metres and stays closed", () => {
  const lat = 21.0285;
  const lon = 105.8542;
  const ring = radiusFeature(lat, lon, 500).geometry.coordinates[0];
  expect(ring[0]).toEqual(ring.at(-1));
  for (const [x, y] of ring) {
    const radians = (degrees) => degrees * Math.PI / 180;
    const a = Math.sin(radians(y - lat) / 2) ** 2 + Math.cos(radians(lat)) * Math.cos(radians(y)) * Math.sin(radians(x - lon) / 2) ** 2;
    const distance = 6371000 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
    expect(distance).toBeCloseTo(500, 3);
  }
});
