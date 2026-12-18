import React, { useEffect, useMemo, useRef } from 'react';
import { MapPin } from 'lucide-react';
import L from 'leaflet';
import { MAP_TILE_ATTRIBUTION, MAP_TILE_MAX_ZOOM, MAP_TILE_URL } from '../../config/mapConfig';
import type { SelectedElevationPoint } from '../../utils/elevationChart';
import { decodePolyline } from '../../utils/polyline';
import {
  type ActivityStayLogItem,
  type PlaceMapItem,
  renderActivityRouteLayer,
  renderPlaceDetailLayer,
  renderSelectedElevationMarker,
  renderStaySpotLayers,
} from '../../utils/itemDetailMapLayers';
import type { ItemDetailData } from '../../hooks/useItemDetail';

export type ItemDetailMapItem =
  | ItemDetailData
  | (PlaceMapItem & {
      summary_polyline?: string | null;
      stay_logs?: ActivityStayLogItem[];
    });

function hasActivityStayLogs(
  item: ItemDetailMapItem
): item is PlaceMapItem & { summary_polyline?: string | null; stay_logs?: ActivityStayLogItem[] } {
  return 'stay_logs' in item && Array.isArray(item.stay_logs) && item.stay_logs.every((s) => 'place_name' in s);
}

interface ItemDetailMapProps {
  item: ItemDetailMapItem;
  itemType: 'activity' | 'place';
  showSpots: boolean;
  setShowSpots: (val: boolean) => void;
  isGrayscale: boolean;
  setIsGrayscale: (val: boolean) => void;
  selectedElevationPoint?: SelectedElevationPoint | null;
}

export const ItemDetailMap: React.FC<ItemDetailMapProps> = ({
  item,
  itemType,
  showSpots,
  setShowSpots,
  isGrayscale,
  setIsGrayscale,
  selectedElevationPoint = null,
}) => {
  const mapContainerRef = useRef<HTMLDivElement>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);
  const tileLayerRef = useRef<L.TileLayer | null>(null);
  const elevationLayerRef = useRef<L.LayerGroup | null>(null);

  const summaryPolyline = 'summary_polyline' in item ? item.summary_polyline : undefined;

  const routeCoords = useMemo<[number, number][]>(
    () => (itemType === 'activity' && summaryPolyline ? decodePolyline(summaryPolyline) : []),
    [itemType, summaryPolyline]
  );

  useEffect(() => {
    if (!item || !mapContainerRef.current) return;

    if (mapInstanceRef.current) {
      mapInstanceRef.current.remove();
      mapInstanceRef.current = null;
      tileLayerRef.current = null;
      elevationLayerRef.current = null;
    }
    const container = mapContainerRef.current as HTMLDivElement & { _leaflet_id?: number | null };
    if (container._leaflet_id) {
      container._leaflet_id = null;
    }

    const map = L.map(mapContainerRef.current);
    mapInstanceRef.current = map;

    tileLayerRef.current = L.tileLayer(MAP_TILE_URL, {
      maxZoom: MAP_TILE_MAX_ZOOM,
      attribution: MAP_TILE_ATTRIBUTION,
      className: isGrayscale ? 'map-tiles-grayscale' : '',
    }).addTo(map);

    if (itemType === 'activity') {
      const activityStays = hasActivityStayLogs(item) ? (item.stay_logs ?? []) : [];
      const allPoints: [number, number][] = [
        ...renderActivityRouteLayer(map, routeCoords),
        ...(showSpots ? renderStaySpotLayers(map, activityStays) : []),
      ];
      if (allPoints.length > 0) {
        map.fitBounds(L.latLngBounds(allPoints), { padding: [40, 40] });
      } else {
        map.setView([35.6812, 139.7671], 12);
      }
      elevationLayerRef.current = L.layerGroup().addTo(map);
    } else {
      renderPlaceDetailLayer(map, item);
    }

    const resizeTimer = window.setTimeout(() => {
      if (mapInstanceRef.current === map) {
        map.invalidateSize();
      }
    }, 200);

    return () => {
      window.clearTimeout(resizeTimer);
      if (mapInstanceRef.current) {
        mapInstanceRef.current.stop();
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
        tileLayerRef.current = null;
        elevationLayerRef.current = null;
      }
      if (mapContainerRef.current) {
        (mapContainerRef.current as HTMLDivElement & { _leaflet_id?: number | null })._leaflet_id = null;
      }
    };
  }, [item, itemType, showSpots, routeCoords]);

  useEffect(() => {
    const map = mapInstanceRef.current;
    const elevationLayer = elevationLayerRef.current;
    if (!map || !elevationLayer) return;
    if (itemType !== 'activity') {
      elevationLayer.clearLayers();
      return;
    }
    renderSelectedElevationMarker(map, elevationLayer, routeCoords, selectedElevationPoint);
  }, [selectedElevationPoint, routeCoords, itemType, item, showSpots]);

  useEffect(() => {
    const el = tileLayerRef.current?.getContainer();
    if (!el) return;
    if (isGrayscale) {
      el.classList.add('map-tiles-grayscale');
    } else {
      el.classList.remove('map-tiles-grayscale');
    }
  }, [isGrayscale]);

  return (
    <div className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 p-4 shadow-sm">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4 px-2">
        <h2 className="text-lg font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <MapPin className="w-5 h-5 text-blue-600 dark:text-blue-400" aria-hidden="true" /> 位置情報・ルートマップ
        </h2>

        <div className="flex items-center gap-3 bg-slate-100 dark:bg-slate-900 px-3 py-1.5 rounded-xl border border-slate-200/60 dark:border-slate-700/60">
          {itemType === 'activity' && (
            <>
              <label className="flex items-center gap-1.5 text-xs font-bold text-slate-700 dark:text-slate-300 cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={showSpots}
                  onChange={(e) => setShowSpots(e.target.checked)}
                  className="rounded border-slate-300 text-emerald-600 focus:ring-emerald-500 w-4 h-4 cursor-pointer"
                />
                <span>スポット表示</span>
              </label>
              <span className="text-slate-300 dark:text-slate-700">|</span>
            </>
          )}
          <label className="flex items-center gap-1.5 text-xs font-bold text-slate-700 dark:text-slate-300 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={isGrayscale}
              onChange={(e) => setIsGrayscale(e.target.checked)}
              className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 w-4 h-4 cursor-pointer"
            />
            <span>グレースケール</span>
          </label>
        </div>
      </div>
      <div className="w-full h-96 rounded-xl overflow-hidden relative border border-slate-200 dark:border-slate-700 z-0">
        <div ref={mapContainerRef} className="w-full h-full" />
      </div>
    </div>
  );
};
