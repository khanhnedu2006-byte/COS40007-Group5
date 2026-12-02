import { BASEMAPS } from "./basemaps.js";

export const BUILDINGS_URL = "https://tiles.openfreemap.org/planet";
export const EMPTY_COLLECTION = { type: "FeatureCollection", features: [] };
export const TOWER_COLOR = "#bd4c36";

// Representative antenna masts: the dataset supplies locations, not measured heights.
export function towerModelFeatures(towers) {
  const features = [];
  for (const tower of towers) {
    const { latitude: lat, longitude: lon } = tower;
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue;
    const rectangle = (east, north, width, depth, base, height, angle = 0) => {
      const corners = [[-width / 2, -depth / 2], [width / 2, -depth / 2], [width / 2, depth / 2], [-width / 2, depth / 2]];
      const ring = corners.map(([x, y]) => {
        const dx = east + x * Math.cos(angle) - y * Math.sin(angle);
        const dy = north + x * Math.sin(angle) + y * Math.cos(angle);
        return [lon + dx / (111320 * Math.cos(lat * Math.PI / 180)), lat + dy / 111320];
      });
      ring.push([...ring[0]]);
      features.push({ type: "Feature", properties: { id: String(tower.tower_id), base, height }, geometry: { type: "Polygon", coordinates: [ring] } });
    };
    rectangle(0, 0, 5, 5, 0, 2); // Footing.
    rectangle(0, 0, 1.8, 1.8, 2, 42); // Mast.
    rectangle(0, 0, 9, 1.4, 30, 32); // Antenna crossarm.
    rectangle(0, 0, 1.4, 9, 30, 32);
    for (let i = 0; i < 3; i += 1) {
      const angle = i * 2 * Math.PI / 3;
      rectangle(3.5 * Math.cos(angle), 3.5 * Math.sin(angle), 1.4, 3, 31, 39, angle);
    }
  }
  return { type: "FeatureCollection", features };
}

export function rasterTiles(style) {
  const url = BASEMAPS[style].url;
  return url.includes("{s}") ? ["a", "b", "c"].map((host) => url.replace("{s}", host)) : [url];
}

export function create3DStyle(style) {
  return {
    version: 8,
    sources: {
      basemap: { type: "raster", tiles: rasterTiles(style), tileSize: 256, attribution: BASEMAPS[style].attribution },
      buildings: { type: "vector", url: BUILDINGS_URL, attribution: '<a href="https://openfreemap.org/">OpenFreeMap</a> &copy; <a href="https://openmaptiles.org/">OpenMapTiles</a>' },
    },
    layers: [
      { id: "background", type: "background", paint: { "background-color": "#e8e5de" } },
      { id: "basemap", type: "raster", source: "basemap" },
      {
        id: "3d-buildings", type: "fill-extrusion", source: "buildings", "source-layer": "building", minzoom: 14,
        filter: ["!=", ["get", "hide_3d"], true],
        paint: {
          "fill-extrusion-color": "#c6c0b5", "fill-extrusion-opacity": 0.85,
          "fill-extrusion-height": ["coalesce", ["get", "render_height"], 6],
          "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0],
        },
      },
    ],
  };
}

export function radiusFeature(lat, lon, metres) {
  const angular = metres / 6371000;
  const latitude = lat * Math.PI / 180;
  const longitude = lon * Math.PI / 180;
  const ring = Array.from({ length: 73 }, (_, i) => {
    const bearing = i % 72 * 2 * Math.PI / 72;
    const y = Math.asin(Math.sin(latitude) * Math.cos(angular) + Math.cos(latitude) * Math.sin(angular) * Math.cos(bearing));
    const x = longitude + Math.atan2(Math.sin(bearing) * Math.sin(angular) * Math.cos(latitude), Math.cos(angular) - Math.sin(latitude) * Math.sin(y));
    return [x * 180 / Math.PI, y * 180 / Math.PI];
  });
  return { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [ring] } };
}

export function towerFeatures(towers) {
  return {
    type: "FeatureCollection",
    features: towers.map((tower) => ({
      type: "Feature", properties: { id: String(tower.tower_id) },
      geometry: { type: "Point", coordinates: [tower.longitude, tower.latitude] },
    })),
  };
}

export function maskFeature(boundary) {
  const polygons = boundary.features.flatMap(({ geometry }) => geometry.type === "MultiPolygon" ? geometry.coordinates : [geometry.coordinates]);
  // The same even-odd mask as the Leaflet view; reverse outer rings for GeoJSON holes.
  const outer = [[104, 19], [108, 19], [108, 23], [104, 23], [104, 19]];
  return { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [outer, ...polygons.map(([ring]) => [...ring].reverse())] } };
}
