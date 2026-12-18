import type { ElevationPoint } from '../types';

export const ELEV_SVG_W = 720;
export const ELEV_SVG_H = 220;
export const ELEV_PAD = { top: 16, right: 16, bottom: 32, left: 50 };
export const ELEV_PLOT_W = ELEV_SVG_W - ELEV_PAD.left - ELEV_PAD.right;
export const ELEV_PLOT_H = ELEV_SVG_H - ELEV_PAD.top - ELEV_PAD.bottom;

export const GRADE_BANDS = [
  { label: '< 5% (平地・緩斜面)', short: '< 5%', color: '#3B82F6' },
  { label: '5–10% (中勾配)', short: '5–10%', color: '#EAB308' },
  { label: '10–15% (急勾配)', short: '10–15%', color: '#EF4444' },
  { label: '≥ 15% (激坂)', short: '≥ 15%', color: '#9333EA' },
] as const;

export function getGradeColor(grade: number): string {
  if (grade < 5) return '#3B82F6';
  if (grade < 10) return '#EAB308';
  if (grade < 15) return '#EF4444';
  return '#9333EA';
}

export function formatElevationKm(km: number, totalKm: number): string {
  if (totalKm >= 20) return `${km.toFixed(0)}`;
  if (totalKm >= 2) return `${km.toFixed(1)}`;
  return `${km.toFixed(2)}`;
}

export interface ChartPoint {
  x: number;
  y: number;
  distKm: number;
  altM: number;
  gradePct: number;
  color: string;
}

export interface SelectedElevationPoint {
  index: number;
  ratio: number;
  distKm: number;
  altM: number;
  gradePct: number;
  color: string;
}

export interface ChartSegment {
  fillPath: string;
  strokePath: string;
  color: string;
}

export interface ChartGeometry {
  chartPoints: ChartPoint[];
  segments: ChartSegment[];
  xTicks: { x: number; label: string }[];
  yTicks: { y: number; label: string }[];
  totalKm: number;
}

const MAX_CACHE_ENTRIES = 32;
const GEOMETRY_CACHE = new Map<string, ChartGeometry>();

function buildGeometryKey(points: ElevationPoint[]): string {
  return `${ELEV_SVG_W}x${ELEV_SVG_H}:${points.map((p) => `${p.d},${p.a},${p.g}`).join(';')}`;
}

export function computeElevationGeometry(points: ElevationPoint[]): ChartGeometry {
  const key = buildGeometryKey(points);
  const cached = GEOMETRY_CACHE.get(key);
  if (cached) return cached;

  const baseDist = points[0].d;
  const maxDistM = Math.max(points[points.length - 1].d - baseDist, 1);
  const totalKm = maxDistM / 1000;

  let rawMin = Infinity;
  let rawMax = -Infinity;
  for (const p of points) {
    if (p.a < rawMin) rawMin = p.a;
    if (p.a > rawMax) rawMax = p.a;
  }
  const span = Math.max(rawMax - rawMin, 10);
  const minAlt = rawMin - span * 0.08;
  const maxAlt = rawMax + span * 0.1;
  const altRange = Math.max(maxAlt - minAlt, 1);
  const baselineY = ELEV_PAD.top + ELEV_PLOT_H;

  const chartPoints: ChartPoint[] = points.map((p) => {
    const relD = Math.max(0, p.d - baseDist);
    return {
      x: ELEV_PAD.left + (relD / maxDistM) * ELEV_PLOT_W,
      y: ELEV_PAD.top + (1 - (p.a - minAlt) / altRange) * ELEV_PLOT_H,
      distKm: relD / 1000,
      altM: p.a,
      gradePct: p.g,
      color: getGradeColor(p.g),
    };
  });

  const segments: ChartSegment[] = [];
  for (let i = 0; i < chartPoints.length - 1; i++) {
    const p0 = chartPoints[i];
    const p1 = chartPoints[i + 1];
    const color = getGradeColor(p1.gradePct);
    const strokePath = `M${p0.x.toFixed(1)},${p0.y.toFixed(1)} L${p1.x.toFixed(1)},${p1.y.toFixed(1)}`;
    const fillPath = `${strokePath} L${p1.x.toFixed(1)},${baselineY} L${p0.x.toFixed(1)},${baselineY} Z`;
    segments.push({ fillPath, strokePath, color });
  }

  const xTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => ({
    x: ELEV_PAD.left + t * ELEV_PLOT_W,
    label: `${formatElevationKm(totalKm * t, totalKm)} km`,
  }));

  const yTicks = [0, 0.33, 0.67, 1].map((t) => ({
    y: ELEV_PAD.top + (1 - t) * ELEV_PLOT_H,
    label: `${Math.round(minAlt + t * altRange)} m`,
  }));

  const geometry: ChartGeometry = { chartPoints, segments, xTicks, yTicks, totalKm };
  if (GEOMETRY_CACHE.size >= MAX_CACHE_ENTRIES) {
    const oldestKey = GEOMETRY_CACHE.keys().next().value;
    if (oldestKey !== undefined) GEOMETRY_CACHE.delete(oldestKey);
  }
  GEOMETRY_CACHE.set(key, geometry);
  return geometry;
}
