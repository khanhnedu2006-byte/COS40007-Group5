import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef } from "react";
import { GeoJSON, MapContainer, Polygon, ScaleControl, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { HANOI_BOUNDS, HANOI_CENTER } from "../hanoi.js";
import { BASEMAPS } from "../basemaps.js";
import ClickHandler from "./ClickHandler.jsx";
import TowerLayer from "./TowerLayer.jsx";
import SelectedPoint from "./SelectedPoint.jsx";

const BOUNDARY_STYLE = { color: "#468b7b", weight: 2, dashArray: "6 6", fill: false };
const MASK_STYLE = { stroke: false, fillColor: "#eee9e1", fillOpacity: 0.76, fillRule: "evenodd" };

function MapActions({ navigation, mapRef, cameraRef, area, onZoomChange, animateZoom }) {
  const map = useMap();
  const lastNavigation = useRef(navigation);
  const zoomTarget = useRef(null);
  const finishZoom = useCallback(() => {
    zoomTarget.current = null;
    map.stop();
    // Leaflet 1.9 keeps a CSS-zoom timeout alive on remove(), and ignores a new
    // destination mid-transition. Finish it before navigation or removing panes.
    if (map._animatingZoom) map._onZoomTransitionEnd();
  }, [map]);
  useMapEvents({
    zoomend: () => {
      // Keep rapid button presses instead of dropping them during a transition.
      if (zoomTarget.current !== null && Math.abs(zoomTarget.current - map.getZoom()) > 0.001) {
        map.setZoom(zoomTarget.current, { animate: animateZoom });
        return;
      }
      zoomTarget.current = null;
      onZoomChange(map.getZoom());
    },
    moveend: () => { const { lat, lng } = map.getCenter(); cameraRef.current = { latlng: [lat, lng], zoom: map.getZoom() }; },
  });
  useLayoutEffect(() => finishZoom, [finishZoom]);
  useEffect(() => {
    const zoomBy = (delta) => {
      zoomTarget.current = Math.max(map.getMinZoom(), Math.min(map.getMaxZoom(), (zoomTarget.current ?? map.getZoom()) + delta));
      map.setZoom(zoomTarget.current, { animate: animateZoom });
    };
    mapRef.current = {
      zoomIn: () => zoomBy(1), zoomOut: () => zoomBy(-1),
      setView: (center, zoom) => {
        finishZoom();
        map.setView(center, zoom, { animate: animateZoom });
      },
    };
    onZoomChange(map.getZoom());
    const container = map.getContainer();
    let width = container.clientWidth;
    let height = container.clientHeight;
    let frame;
    const observer = new ResizeObserver(([entry]) => {
      const nextWidth = Math.round(entry.contentRect.width);
      const nextHeight = Math.round(entry.contentRect.height);
      if (width === nextWidth && height === nextHeight) return;
      width = nextWidth;
      height = nextHeight;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => map.invalidateSize({ pan: true, debounceMoveend: true }));
    });
    observer.observe(container);
    return () => { observer.disconnect(); cancelAnimationFrame(frame); mapRef.current = null; };
  }, [map, mapRef, onZoomChange, animateZoom, finishZoom]);
  useEffect(() => {
    if (navigation && navigation !== lastNavigation.current && area?.contains(navigation.lat, navigation.lon)) {
      finishZoom();
      map.setView([navigation.lat, navigation.lon], 14, { animate: animateZoom });
      lastNavigation.current = navigation;
    }
  }, [map, navigation, area, animateZoom, finishZoom]);
  return null;
}

// Form keystrokes and popovers must never update Leaflet's layers.
const MapScene = memo(function MapScene({ towers, boundary, area, showTowers, showBoundary, mapStyle, result, selected, navigation, onMapClick, disabled, mapRef, cameraRef, onTileError, onZoomChange }) {
  const tileFailures = useRef(0);
  const animateZoom = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const tileEvents = useMemo(() => ({
    tileerror: () => { if (++tileFailures.current >= 3) onTileError(true); },
    tileload: () => { tileFailures.current = 0; onTileError(false); },
  }), [onTileError]);
  return <MapContainer center={cameraRef.current?.latlng ?? HANOI_CENTER} zoom={cameraRef.current?.zoom ?? 12} minZoom={10} maxZoom={18}
    maxBounds={HANOI_BOUNDS} maxBoundsViscosity={1} inertia={false}
    zoomAnimation={animateZoom} fadeAnimation={animateZoom} markerZoomAnimation={animateZoom}
    zoomSnap={0} zoomDelta={1} wheelDebounceTime={20} wheelPxPerZoomLevel={120}
    preferCanvas zoomControl={false} className="map">
    <TileLayer key={mapStyle} url={BASEMAPS[mapStyle].url}
      attribution={BASEMAPS[mapStyle].attribution}
      bounds={HANOI_BOUNDS} noWrap updateWhenIdle updateWhenZooming={false} keepBuffer={1}
      eventHandlers={tileEvents} />
    <MapActions navigation={navigation} mapRef={mapRef} cameraRef={cameraRef} area={area} onZoomChange={onZoomChange} animateZoom={animateZoom} />
    <ClickHandler onMapClick={onMapClick} disabled={disabled} />
    {area && <Polygon positions={area.mask} interactive={false} pathOptions={MASK_STYLE} />}
    {showBoundary && boundary && <GeoJSON data={boundary} interactive={false} style={BOUNDARY_STYLE} />}
    {showTowers && <TowerLayer towers={towers} />}

    {selected && !selected.outside && <SelectedPoint result={result} selected={selected} showTowers={showTowers} />}
    <ScaleControl position="bottomleft" imperial={false} />
  </MapContainer>;
});

export default MapScene;
