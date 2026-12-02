import { useEffect, useMemo, useRef, useState } from "react";
import { HANOI_BOUNDS, HANOI_CENTER } from "../hanoi.js";
import { create3DStyle, EMPTY_COLLECTION, maskFeature, radiusFeature, rasterTiles, towerFeatures, towerModelFeatures, TOWER_COLOR } from "../map3d.js";
import { QUALITY } from "./Legend.jsx";
import { formatDistance } from "./SelectedPoint.jsx";

export default function MapScene3D(props) {
  const host = useRef(null);
  const instance = useRef(null);
  const live = useRef(props);
  const refresh = useRef(null);
  const [ready, setReady] = useState(false);
  const { navigation, area } = props;
  const lastNavigation = useRef(navigation);
  const towerModels = useMemo(() => props.showTowers ? towerModelFeatures(props.towers) : EMPTY_COLLECTION, [props.showTowers, props.towers]);
  useEffect(() => { live.current = { ...props, towerModels }; });

  useEffect(() => {
    let disposed = false;
    let map;
    let observer;
    let popup;
    async function start() {
      try {
        const [gl, worker] = await Promise.all([
          import("maplibre-gl"), import("maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url"),
          import("maplibre-gl/dist/maplibre-gl.css"),
        ]);
        if (disposed) return;
        gl.setWorkerUrl(worker.default);
        const initial = live.current;
        const camera = initial.cameraRef.current;
        const centre = initial.selected && !initial.selected.outside ? initial.selected : null;
        map = new gl.Map({
          container: host.current, style: create3DStyle(initial.mapStyle),
          center: centre ? [centre.lon, centre.lat] : camera ? [camera.latlng[1], camera.latlng[0]] : [...HANOI_CENTER].reverse(),
          zoom: Math.max(camera?.zoom ?? 12, 15.5), pitch: 55, bearing: camera?.bearing ?? -20,
          minZoom: 10, maxZoom: 18, maxPitch: 70,
          maxBounds: [[HANOI_BOUNDS[0][1], HANOI_BOUNDS[0][0]], [HANOI_BOUNDS[1][1], HANOI_BOUNDS[1][0]]],
          canvasContextAttributes: { antialias: true }, attributionControl: false,
        });
        instance.current = map;
        map.addControl(new gl.AttributionControl({ compact: true }), "bottom-right");
        map.addControl(new gl.ScaleControl({ maxWidth: 100, unit: "metric" }), "bottom-left");
        initial.mapRef.current = {
          zoomIn: () => map.zoomIn({ duration: 300 }), zoomOut: () => map.zoomOut({ duration: 300 }),
          setView: ([lat, lon], zoom) => map.easeTo({ center: [lon, lat], zoom, pitch: 55, bearing: -20, duration: 450 }),
          resetOrientation: () => map.jumpTo({ bearing: 0, pitch: 55 }),
        };
        const remember = () => {
          const { lat, lng } = map.getCenter();
          live.current.cameraRef.current = { latlng: [lat, lng], zoom: map.getZoom(), bearing: map.getBearing() };
          live.current.onZoomChange(map.getZoom());
        };
        map.on("moveend", remember);
        remember();
        map.on("click", ({ lngLat }) => {
          if (!live.current.disabled) live.current.onMapClick(lngLat.lat, lngLat.lng);
        });
        map.on("error", (event) => {
          console.warn("3D map data:", event.error?.message ?? "Unknown map error");
          live.current.onTileError(true);
        });
        map.on("idle", () => { if (map.areTilesLoaded()) live.current.onTileError(false); });
        map.on("webglcontextlost", () => live.current.onUnsupported("3D graphics became unavailable. Returned to 2D view."));
        map.on("load", () => {
          if (disposed) return;
          for (const id of ["mask", "boundary", "radius", "towers", "tower-models", "selected", "connections"]) {
            map.addSource(id, { type: "geojson", data: EMPTY_COLLECTION });
          }
          const layers = [
            { id: "study-mask", type: "fill", source: "mask", paint: { "fill-color": "#eee9e1", "fill-opacity": 0.65 } },
            { id: "study-boundary", type: "line", source: "boundary", paint: { "line-color": "#468b7b", "line-width": 2, "line-dasharray": [3, 3] } },
            { id: "prediction-radius", type: "fill", source: "radius", paint: { "fill-color": "#167665", "fill-opacity": 0.12 } },
            { id: "prediction-radius-outline", type: "line", source: "radius", paint: { "line-color": "#167665", "line-width": 2, "line-dasharray": [3, 2] } },
            { id: "tower-connections", type: "line", source: "connections", paint: { "line-color": "#087f73", "line-width": 1.5, "line-dasharray": [4, 3] } },
            { id: "tower-locations", type: "circle", source: "towers", paint: { "circle-radius": 4, "circle-color": TOWER_COLOR, "circle-stroke-color": "#fff", "circle-stroke-width": 1 } },
            { id: "tower-models", type: "fill-extrusion", source: "tower-models", minzoom: 14, paint: {
              "fill-extrusion-color": TOWER_COLOR, "fill-extrusion-opacity": 1,
              "fill-extrusion-base": ["get", "base"], "fill-extrusion-height": ["get", "height"],
            } },
            { id: "selected-point", type: "circle", source: "selected", paint: { "circle-radius": 8, "circle-color": "#167665", "circle-stroke-color": "#fff", "circle-stroke-width": 3 } },
          ];
          layers.forEach((layer) => map.addLayer(layer));
          refresh.current = () => {
            const p = live.current;
            const selected = p.selected && !p.selected.outside ? p.selected : null;
            map.getSource("mask").setData(p.boundary ? maskFeature(p.boundary) : EMPTY_COLLECTION);
            map.getSource("boundary").setData(p.boundary ?? EMPTY_COLLECTION);
            map.setLayoutProperty("study-boundary", "visibility", p.showBoundary ? "visible" : "none");
            map.getSource("towers").setData(p.showTowers ? towerFeatures(p.towers) : EMPTY_COLLECTION);
            map.getSource("tower-models").setData(p.towerModels);
            map.setLayoutProperty("tower-models", "visibility", p.showTowers ? "visible" : "none");
            map.getSource("selected").setData(selected ? towerFeatures([{ latitude: selected.lat, longitude: selected.lon, tower_id: "selected" }]) : EMPTY_COLLECTION);
            map.getSource("radius").setData(selected && p.result ? radiusFeature(p.result.latitude, p.result.longitude, p.result.area_radius_m ?? 500) : EMPTY_COLLECTION);
            map.getSource("connections").setData(selected && p.showTowers && p.result ? {
              type: "FeatureCollection", features: p.result.nearest_towers.map((tower) => ({
                type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[selected.lon, selected.lat], [tower.longitude, tower.latitude]] },
              })),
            } : EMPTY_COLLECTION);
            const color = QUALITY.find((quality) => quality.name === p.result?.area_quality_level)?.color ?? "#167665";
            map.setPaintProperty("selected-point", "circle-color", color);
            map.setPaintProperty("prediction-radius", "fill-color", color);
            map.setPaintProperty("prediction-radius-outline", "line-color", color);
            popup?.remove();
            if (selected) {
              const content = document.createElement("div");
              content.className = "map-signal-reading";
              if (p.result?.area_download_mbps != null) {
                const value = document.createElement("strong");
                value.textContent = `${p.result.area_download_mbps.toFixed(1)} Mbps`;
                const detail = document.createElement("span");
                detail.textContent = `${p.result.area_quality_level} connection · ${formatDistance(p.result.area_radius_m)} radius${p.result.source === "demo" ? " · simulated" : ""}`;
                content.append(value, detail);
              } else content.textContent = selected.name;
              popup = new gl.Popup({ closeButton: false, closeOnClick: false, offset: 18, className: "prediction-popup" })
                .setLngLat([selected.lon, selected.lat]).setDOMContent(content).addTo(map);
            }
          };
          refresh.current();
          setReady(true);
        });
        observer = new ResizeObserver(() => map.resize());
        observer.observe(host.current);
      } catch {
        if (!disposed) live.current.onUnsupported("3D view could not start on this browser. You can continue in 2D.");
      }
    }
    start();
    return () => {
      disposed = true;
      observer?.disconnect();
      popup?.remove();
      refresh.current = null;
      instance.current = null;
      if (map) {
        live.current.mapRef.current = null;
        map.remove();
      }
    };
  }, []);

  useEffect(() => {
    if (ready) refresh.current?.();
  }, [ready, props.boundary, props.showBoundary, props.towers, props.showTowers, props.selected, props.result, towerModels]);

  useEffect(() => {
    if (ready) instance.current.getSource("basemap").setTiles(rasterTiles(props.mapStyle));
  }, [ready, props.mapStyle]);

  useEffect(() => {
    if (ready && navigation && navigation !== lastNavigation.current && area?.contains(navigation.lat, navigation.lon)) {
      instance.current.easeTo({ center: [navigation.lon, navigation.lat], zoom: 15.5, pitch: 55, duration: 450 });
      lastNavigation.current = navigation;
    }
  }, [ready, navigation, area]);

  return <div className="map-3d-shell">
    <div ref={host} className="map-3d" aria-label="3D map of Hanoi" />
    {!ready && <div className="map-3d-loading" role="status">Preparing 3D view…</div>}
  </div>;
}
