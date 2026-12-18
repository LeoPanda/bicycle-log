import React, { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { renderToStaticMarkup } from 'react-dom/server';
import L from 'leaflet';
import 'leaflet.markercluster';
import { Maximize2, Minimize2 } from 'lucide-react';
import { decodePolyline } from '../../utils/polyline';
import { getCategoryIconComponent } from '../../utils/categoryIcons';
import { HeatmapPolyline, HeatmapRoute, HeatmapMarker } from '../../hooks/useAnalytics';
import { MAP_TILE_ATTRIBUTION, MAP_TILE_MAX_ZOOM, MAP_TILE_URL } from '../../config/mapConfig';
import { createActivityPopup, createPlacePopup, createRoutePopup } from '../../utils/leafletPopup';

interface HeatmapMapSectionProps {
  heatmapData: {
    polylines: HeatmapPolyline[];
    routes: HeatmapRoute[];
    markers: HeatmapMarker[];
  };
  availableYears: string[];
  selectedYear: string;
  onYearChange: (year: string) => void;
  showSpots: boolean;
  setShowSpots: (val: boolean) => void;
  isGrayscale: boolean;
  setIsGrayscale: (val: boolean) => void;
  isFullscreenMap: boolean;
  setIsFullscreenMap: (val: boolean) => void;
  onSelectRoute: (route: HeatmapRoute) => void;
}

export const HeatmapMapSection: React.FC<HeatmapMapSectionProps> = ({
  heatmapData,
  availableYears,
  selectedYear,
  onYearChange,
  showSpots,
  setShowSpots,
  isGrayscale,
  setIsGrayscale,
  isFullscreenMap,
  setIsFullscreenMap,
  onSelectRoute,
}) => {
  const navigate = useNavigate();
  const mapContainerRef = useRef<HTMLDivElement>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  const clusterGroupRef = useRef<L.MarkerClusterGroup | null>(null);
  const tileLayerRef = useRef<L.TileLayer | null>(null);
  const onSelectRouteRef = useRef(onSelectRoute);

  onSelectRouteRef.current = onSelectRoute;

  useEffect(() => {
    return () => {
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
        layerGroupRef.current = null;
        clusterGroupRef.current = null;
        tileLayerRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      mapInstanceRef.current?.invalidateSize();
    }, 150);
    return () => window.clearTimeout(timer);
  }, [isFullscreenMap]);

  useEffect(() => {
    const el = tileLayerRef.current?.getContainer();
    if (!el) return;
    if (isGrayscale) {
      el.classList.add('map-tiles-grayscale');
    } else {
      el.classList.remove('map-tiles-grayscale');
    }
  }, [isGrayscale]);

  useEffect(() => {
    if (!mapContainerRef.current) return;
    if (!mapInstanceRef.current) {
      const map = L.map(mapContainerRef.current).setView([34.9, 135.5], 11);
      const tile = L.tileLayer(MAP_TILE_URL, {
        maxZoom: MAP_TILE_MAX_ZOOM,
        attribution: MAP_TILE_ATTRIBUTION,
        className: isGrayscale ? 'map-tiles-grayscale' : '',
      }).addTo(map);
      tileLayerRef.current = tile;
      layerGroupRef.current = L.layerGroup().addTo(map);
      clusterGroupRef.current = L.markerClusterGroup().addTo(map);
      mapInstanceRef.current = map;
    }

    const map = mapInstanceRef.current;
    const layerGroup = layerGroupRef.current;
    const clusterGroup = clusterGroupRef.current;
    if (!map || !layerGroup || !clusterGroup) return;

    layerGroup.clearLayers();
    clusterGroup.clearLayers();
    const allCoords: [number, number][] = [];

    heatmapData.polylines.forEach((p) => {
      const coords = decodePolyline(p.polyline);
      if (coords.length > 0) {
        const line = L.polyline(coords, { color: '#3b82f6', weight: 3.5, opacity: 0.75 });
        const popupEl = createActivityPopup({
          name: p.name,
          distanceKm: p.distance_km ?? 0,
          onDetailClick: () => navigate(`/items/${p.activity_id}?type=activity`),
        });
        line.bindPopup(popupEl).addTo(layerGroup);
        allCoords.push(...coords);
      }
    });

    heatmapData.routes.forEach((r) => {
      const coords = decodePolyline(r.summary_polyline);
      if (coords.length > 0) {
        const line = L.polyline(coords, { color: '#10b981', weight: 5.0, opacity: 0.85 });
        const popupEl = createRoutePopup({
          name: r.name,
          activityCount: r.activity_count,
          onDetailClick: () => onSelectRouteRef.current(r),
        });
        line.bindPopup(popupEl).addTo(layerGroup);
        allCoords.push(...coords);
      }
    });

    if (showSpots) {
      heatmapData.markers.forEach((m) => {
        const pt: [number, number] = [m.latitude, m.longitude];
        const IconComp = getCategoryIconComponent(m.category_icon);
        const iconHtml = renderToStaticMarkup(
          <div
            className="flex items-center justify-center rounded-full p-1.5 shadow-md border-2 bg-amber-500 border-white text-white hover:bg-amber-400 transition"
            style={{ width: '28px', height: '28px' }}
          >
            <IconComp className="w-3.5 h-3.5" />
          </div>
        );
        const customIcon = L.divIcon({
          html: iconHtml,
          className: 'custom-spot-marker',
          iconSize: [28, 28],
          iconAnchor: [14, 14],
        });
        const marker = L.marker(pt, { icon: customIcon });
        const safePlaceId = encodeURIComponent(m.place_id);
        const popupEl = createPlacePopup({
          name: m.name,
          categoryName: m.category_name,
          visitCount: m.visit_count,
          address: m.address,
          onDetailClick: () => navigate(`/items/${safePlaceId}?type=place`),
        });
        marker.bindPopup(popupEl);
        clusterGroup.addLayer(marker);
        allCoords.push(pt);
      });
    }

    if (allCoords.length > 0) {
      map.fitBounds(L.latLngBounds(allCoords), { padding: [30, 30] });
    }
    const resizeTimer = window.setTimeout(() => {
      mapInstanceRef.current?.invalidateSize();
    }, 200);
    return () => window.clearTimeout(resizeTimer);
  }, [heatmapData, showSpots, navigate]);

  return (
    <div
      className={`bg-white dark:bg-slate-800 rounded-3xl border border-slate-200 dark:border-slate-700/80 p-5 sm:p-7 shadow-sm space-y-4 ${
        isFullscreenMap ? 'fixed inset-0 z-50 p-4 rounded-none border-none flex flex-col' : ''
      }`}
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-2 border-b border-slate-100 dark:border-slate-700/60">
        <div>
          <h3 className="font-bold text-slate-900 dark:text-white">走行ヒートマップ＆定番ルート</h3>
          <p className="text-xs text-slate-600 dark:text-slate-300">
            アクティビティのGPS軌跡と滞在スポットのオーバーレイ表示
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select
            aria-label="表示対象年を選択"
            value={selectedYear}
            onChange={(e) => onYearChange(e.target.value)}
            className="min-h-[40px] px-3 py-1.5 bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl text-xs font-semibold text-slate-800 dark:text-slate-100"
          >
            <option value="all">全期間</option>
            {availableYears.map((y) => (
              <option key={y} value={y}>
                {y}年
              </option>
            ))}
          </select>

          <label className="min-h-[40px] flex items-center gap-1.5 text-xs text-slate-700 dark:text-slate-200 font-semibold cursor-pointer">
            <input
              type="checkbox"
              checked={showSpots}
              onChange={(e) => setShowSpots(e.target.checked)}
              className="rounded text-amber-500 focus:ring-amber-500"
            />
            スポット表示
          </label>

          <label className="min-h-[40px] flex items-center gap-1.5 text-xs text-slate-700 dark:text-slate-200 font-semibold cursor-pointer">
            <input
              type="checkbox"
              checked={isGrayscale}
              onChange={(e) => setIsGrayscale(e.target.checked)}
              className="rounded text-slate-700 focus:ring-slate-700"
            />
            グレースケール
          </label>

          <button
            type="button"
            onClick={() => setIsFullscreenMap(!isFullscreenMap)}
            title="Toggle fullscreen"
            aria-label={isFullscreenMap ? '全画面表示を終了' : '地図を全画面表示'}
            className="min-w-[40px] min-h-[40px] flex items-center justify-center p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700"
          >
            {isFullscreenMap ? <Minimize2 className="w-4 h-4" aria-hidden="true" /> : <Maximize2 className="w-4 h-4" aria-hidden="true" />}
          </button>
        </div>
      </div>

      <div
        className={`w-full rounded-2xl overflow-hidden border border-slate-200 dark:border-slate-700/80 ${
          isFullscreenMap ? 'flex-1 min-h-0' : 'h-[450px]'
        }`}
      >
        <div ref={mapContainerRef} className="w-full h-full z-0" />
      </div>
    </div>
  );
};
