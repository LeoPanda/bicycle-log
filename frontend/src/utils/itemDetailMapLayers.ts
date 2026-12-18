import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import L from 'leaflet';
import { getCategoryIconComponent } from './categoryIcons';
import { getPointAtRatio } from './polyline';
import type { SelectedElevationPoint } from './elevationChart';
import type { components } from '../types/api.generated';

export type ActivityStayLogItem = components['schemas']['ActivityStayLogItem'];

export interface PlaceMapItem {
  name?: string;
  address?: string | null;
  latitude?: number;
  longitude?: number;
  category_icon?: string | null;
}

function buildIconHtml(iconName: string | null | undefined, sizePx: number, bgClass: string, iconClass: string): string {
  const IconComp = getCategoryIconComponent(iconName ?? undefined);
  return renderToStaticMarkup(
    createElement(
      'div',
      {
        className: `flex items-center justify-center rounded-full shadow-md border-2 border-white text-white transition-all duration-200 ${bgClass}`,
        style: { width: `${sizePx}px`, height: `${sizePx}px` },
      },
      createElement(IconComp, { className: iconClass })
    )
  );
}

function createStayPopupElement(stay: ActivityStayLogItem): HTMLElement {
  const root = document.createElement('div');
  root.style.fontFamily = 'sans-serif';
  root.style.fontSize = '13px';
  root.style.color = '#1e293b';

  const title = document.createElement('strong');
  title.style.fontSize = '14px';
  title.style.color = '#0f172a';
  title.textContent = stay.place_name || '滞在スポット';
  root.appendChild(title);

  const arrivedText = stay.arrived_at
    ? new Date(stay.arrived_at).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' })
    : '';
  const durationMin = stay.stay_duration_seconds ? Math.round(stay.stay_duration_seconds / 60) : 0;
  const metaText = `${arrivedText ? `到着: ${arrivedText}` : ''}${durationMin ? ` (${durationMin}分滞在)` : ''}`.trim();
  if (metaText) {
    const meta = document.createElement('div');
    meta.style.marginTop = '4px';
    meta.style.color = '#64748b';
    meta.style.fontSize = '11px';
    meta.textContent = metaText;
    root.appendChild(meta);
  }

  if (stay.place_address) {
    const addr = document.createElement('div');
    addr.style.marginTop = '2px';
    addr.style.color = '#64748b';
    addr.style.fontSize = '10px';
    addr.textContent = stay.place_address;
    root.appendChild(addr);
  }
  return root;
}

function createPlacePopupElement(item: PlaceMapItem): HTMLElement {
  const root = document.createElement('div');
  root.style.fontFamily = 'sans-serif';
  root.style.fontSize = '13px';
  root.style.color = '#1e293b';

  const title = document.createElement('strong');
  title.style.fontSize = '14px';
  title.style.color = '#0f172a';
  title.textContent = item.name || 'スポット';
  root.appendChild(title);

  if (item.address) {
    const addr = document.createElement('div');
    addr.style.marginTop = '4px';
    addr.style.color = '#64748b';
    addr.style.fontSize = '11px';
    addr.textContent = item.address;
    root.appendChild(addr);
  }
  return root;
}

function createElevationTooltipElement(point: SelectedElevationPoint): HTMLElement {
  const root = document.createElement('div');
  root.style.fontSize = '11px';
  root.style.fontWeight = '700';
  root.style.color = '#0f172a';
  root.style.whiteSpace = 'nowrap';
  root.textContent = `距離 ${point.distKm.toFixed(2)} km / 標高 ${point.altM.toFixed(1)} m / 勾配 ${point.gradePct.toFixed(1)}%`;
  return root;
}

export function renderActivityRouteLayer(map: L.Map, routeCoords: [number, number][]): [number, number][] {
  if (routeCoords.length === 0) return [];
  L.polyline(routeCoords, {
    color: '#2563eb',
    weight: 5,
    opacity: 0.85,
    lineCap: 'round',
    lineJoin: 'round',
  }).addTo(map);

  L.circleMarker(routeCoords[0], {
    radius: 7,
    fillColor: '#22c55e',
    color: '#ffffff',
    weight: 2,
    fillOpacity: 1,
  }).bindTooltip('スタート地点', { permanent: false }).addTo(map);

  L.circleMarker(routeCoords[routeCoords.length - 1], {
    radius: 7,
    fillColor: '#ef4444',
    color: '#ffffff',
    weight: 2,
    fillOpacity: 1,
  }).bindTooltip('ゴール地点', { permanent: false }).addTo(map);

  return routeCoords;
}

export function renderStaySpotLayers(map: L.Map, stayLogs: ActivityStayLogItem[]): [number, number][] {
  const points: [number, number][] = [];
  if (!Array.isArray(stayLogs)) return points;

  stayLogs.forEach((stay) => {
    if (typeof stay.latitude === 'number' && typeof stay.longitude === 'number') {
      const pt: [number, number] = [stay.latitude, stay.longitude];
      points.push(pt);
      const customIcon = L.divIcon({
        html: buildIconHtml(stay.category_icon, 28, 'p-1.5 bg-amber-500 hover:bg-amber-400', 'w-3.5 h-3.5'),
        className: 'custom-spot-marker',
        iconSize: [28, 28],
        iconAnchor: [14, 14],
      });
      L.marker(pt, { icon: customIcon }).addTo(map).bindPopup(createStayPopupElement(stay));
    }
  });
  return points;
}

export function renderPlaceDetailLayer(map: L.Map, item: PlaceMapItem): void {
  if (typeof item.latitude === 'number' && typeof item.longitude === 'number') {
    const pt: [number, number] = [item.latitude, item.longitude];
    map.setView(pt, 15);
    const customIcon = L.divIcon({
      html: buildIconHtml(item.category_icon, 34, 'p-2 bg-emerald-600 hover:bg-emerald-500 shadow-lg', 'w-4 h-4'),
      className: 'custom-spot-marker',
      iconSize: [34, 34],
      iconAnchor: [17, 17],
    });
    L.marker(pt, { icon: customIcon }).addTo(map).bindPopup(createPlacePopupElement(item)).openPopup();
  } else {
    map.setView([35.6812, 139.7671], 12);
  }
}

export function renderSelectedElevationMarker(
  map: L.Map,
  layerGroup: L.LayerGroup,
  routeCoords: [number, number][],
  point: SelectedElevationPoint | null | undefined
): void {
  layerGroup.clearLayers();
  if (!point || routeCoords.length === 0) return;

  const coords = getPointAtRatio(routeCoords, point.ratio);
  if (!coords) return;
  const latLng = L.latLng(coords[0], coords[1]);

  const halo = L.circleMarker(latLng, {
    radius: 14,
    color: point.color,
    weight: 1.5,
    opacity: 0.6,
    fillColor: point.color,
    fillOpacity: 0.25,
  }).addTo(layerGroup);
  halo.bringToFront();

  const inner = L.circleMarker(latLng, {
    radius: 7,
    color: '#ffffff',
    weight: 2.5,
    opacity: 1,
    fillColor: point.color,
    fillOpacity: 1,
  }).addTo(layerGroup);
  inner.bringToFront();
  inner.bindTooltip(createElevationTooltipElement(point), {
    permanent: true,
    direction: 'top',
    offset: [0, -10],
  }).openTooltip();

  if (!map.getBounds().contains(latLng)) {
    map.panTo(latLng, { animate: true });
  }
}
