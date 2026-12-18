import React, { useMemo, useRef, useState } from 'react';
import { Loader2, Mountain, RefreshCw } from 'lucide-react';
import type { ElevationProfileResponse } from '../types';
import {
  computeElevationGeometry,
  ELEV_PAD,
  ELEV_PLOT_H,
  ELEV_SVG_H,
  ELEV_SVG_W,
  formatElevationKm,
  GRADE_BANDS,
  type SelectedElevationPoint,
} from '../utils/elevationChart';
import { ErrorBanner } from './ErrorBanner';

interface ElevationProfileChartProps {
  profile: ElevationProfileResponse | null | undefined;
  onFetch?: (force?: boolean) => void;
  isFetching?: boolean;
  errorMessage?: string | null;
  title?: string;
  emptyMessage?: string;
  selectedIndex?: number | null;
  onPointSelect?: (point: SelectedElevationPoint | null) => void;
}

export const ElevationProfileChart: React.FC<ElevationProfileChartProps> = ({
  profile,
  onFetch,
  isFetching = false,
  errorMessage,
  title = '高低差断面グラフ',
  emptyMessage = '高低差断面データは未取得です。',
  selectedIndex = null,
  onPointSelect,
}) => {
  const svgRef = useRef<SVGSVGElement>(null);
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const points = profile?.status === 'ok' && profile.points ? profile.points : [];
  const geometry = useMemo(
    () => (points.length >= 2 ? computeElevationGeometry(points) : null),
    [points]
  );

  const findNearestIndex = (clientX: number): number | null => {
    if (!svgRef.current || !geometry) return null;
    const rect = svgRef.current.getBoundingClientRect();
    if (rect.width <= 0) return null;
    const svgX = ((clientX - rect.left) / rect.width) * ELEV_SVG_W;
    let bestIdx = 0;
    let bestDist = Infinity;
    for (let i = 0; i < geometry.chartPoints.length; i++) {
      const diff = Math.abs(geometry.chartPoints[i].x - svgX);
      if (diff < bestDist) {
        bestDist = diff;
        bestIdx = i;
      }
    }
    return bestIdx;
  };

  const handlePointer = (clientX: number) => {
    const idx = findNearestIndex(clientX);
    if (idx !== null) setHoverIdx(idx);
  };

  const handleClick = (clientX: number) => {
    if (!geometry || !onPointSelect) return;
    const idx = findNearestIndex(clientX);
    if (idx === null) return;
    if (selectedIndex === idx) {
      onPointSelect(null);
      return;
    }
    const pt = geometry.chartPoints[idx];
    if (!pt) return;
    const ratio = geometry.totalKm > 0 ? Math.min(1, Math.max(0, pt.distKm / geometry.totalKm)) : 0;
    onPointSelect({
      index: idx,
      ratio,
      distKm: pt.distKm,
      altM: pt.altM,
      gradePct: pt.gradePct,
      color: pt.color,
    });
  };

  const hoverPt = geometry && hoverIdx !== null ? geometry.chartPoints[hoverIdx] ?? null : null;
  const selectedPt =
    geometry && selectedIndex !== null && selectedIndex !== undefined
      ? geometry.chartPoints[selectedIndex] ?? null
      : null;
  const displayPt = hoverPt ?? selectedPt;

  return (
    <section
      aria-label={title}
      className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 p-4 sm:p-6 shadow-sm space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-bold text-slate-900 dark:text-slate-50 flex items-center gap-2">
          <Mountain className="w-5 h-5 text-sky-600 dark:text-sky-400" aria-hidden="true" />
          <span>{title}</span>
        </h2>

        {onFetch && profile?.status === 'ok' && (
          <button
            type="button"
            disabled={isFetching}
            onClick={() => onFetch(true)}
            className="min-h-[44px] inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 text-xs font-semibold text-slate-900 dark:text-slate-50 hover:bg-slate-100 dark:hover:bg-slate-700 transition disabled:opacity-50"
          >
            {isFetching ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> : <RefreshCw className="w-4 h-4" aria-hidden="true" />}
            <span>再取得</span>
          </button>
        )}
      </div>

      {errorMessage && (
        <ErrorBanner
          title="高低差断面の取得に失敗しました"
          message={errorMessage}
          onRetry={onFetch ? () => onFetch(true) : undefined}
        />
      )}

      {!profile || profile.status === 'no_data' || profile.status === 'error' || !geometry ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <p className="text-sm text-slate-700 dark:text-slate-300">
            {profile?.status === 'no_data'
              ? '高度データなし（このアクティビティには高度ストリームが含まれていません）'
              : profile?.status === 'error'
                ? '高低差断面の取得に失敗しました。再取得をお試しください。'
                : emptyMessage}
          </p>
          {onFetch && profile?.status !== 'no_data' && (
            <button
              type="button"
              disabled={isFetching}
              onClick={() => onFetch(profile?.status === 'error')}
              className="min-h-[44px] shrink-0 inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 text-sm font-semibold transition disabled:opacity-50"
            >
              {isFetching ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> : <Mountain className="w-4 h-4" aria-hidden="true" />}
              <span>{profile?.status === 'error' ? '再取得' : '高低差断面を取得'}</span>
            </button>
          )}
        </div>
      ) : (
        <>
          <div className="grid grid-cols-3 gap-3">
            {[
              { label: '最低標高', val: profile.min_elevation_m != null ? `${profile.min_elevation_m.toFixed(0)} m` : '--' },
              { label: '最高標高', val: profile.max_elevation_m != null ? `${profile.max_elevation_m.toFixed(0)} m` : '--' },
              { label: '最大勾配', val: profile.max_grade_pct != null ? `${profile.max_grade_pct.toFixed(1)} %` : '--' },
            ].map((s) => (
              <div key={s.label} className="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700 p-3">
                <div className="text-xs font-medium text-slate-600 dark:text-slate-300">{s.label}</div>
                <div className="text-base sm:text-lg font-bold text-slate-900 dark:text-slate-50">{s.val}</div>
              </div>
            ))}
          </div>

          <div className="relative select-none">
            <svg
              ref={svgRef}
              viewBox={`0 0 ${ELEV_SVG_W} ${ELEV_SVG_H}`}
              role="img"
              aria-label="累積距離と標高の高低差断面グラフ"
              onPointerMove={(e) => handlePointer(e.clientX)}
              onClick={(e) => handleClick(e.clientX)}
              onPointerLeave={() => setHoverIdx(null)}
              className="w-full h-auto touch-pan-y cursor-crosshair overflow-visible"
            >
              {geometry.yTicks.map((t, idx) => (
                <g key={idx}>
                  <line x1={ELEV_PAD.left} y1={t.y} x2={ELEV_SVG_W - ELEV_PAD.right} y2={t.y} className="stroke-slate-200 dark:stroke-slate-700" strokeDasharray="3 3" />
                  <text x={ELEV_PAD.left - 6} y={t.y + 4} textAnchor="end" className="fill-slate-600 dark:fill-slate-300 text-[11px] font-medium">{t.label}</text>
                </g>
              ))}
              {geometry.xTicks.map((t, idx) => (
                <text key={idx} x={t.x} y={ELEV_SVG_H - 8} textAnchor={idx === 0 ? 'start' : idx === 4 ? 'end' : 'middle'} className="fill-slate-600 dark:fill-slate-300 text-[11px] font-medium">
                  {t.label}
                </text>
              ))}
              {geometry.segments.map((seg, idx) => (
                <g key={idx}>
                  <path d={seg.fillPath} fill={seg.color} fillOpacity={0.28} />
                  <path d={seg.strokePath} fill="none" stroke={seg.color} strokeWidth={2.5} strokeLinecap="round" />
                </g>
              ))}
              {selectedPt && (
                <g>
                  <line x1={selectedPt.x} y1={ELEV_PAD.top} x2={selectedPt.x} y2={ELEV_PAD.top + ELEV_PLOT_H} stroke={selectedPt.color} strokeWidth={2} />
                  <circle cx={selectedPt.x} cy={selectedPt.y} r={9} fill={selectedPt.color} fillOpacity={0.25} stroke={selectedPt.color} strokeWidth={1.5} />
                  <circle cx={selectedPt.x} cy={selectedPt.y} r={5} fill={selectedPt.color} stroke="#FFFFFF" strokeWidth={2} />
                </g>
              )}
              {hoverPt && (
                <g>
                  <line x1={hoverPt.x} y1={ELEV_PAD.top} x2={hoverPt.x} y2={ELEV_PAD.top + ELEV_PLOT_H} className="stroke-slate-500 dark:stroke-slate-300" strokeWidth={1.5} strokeDasharray="4 2" />
                  <circle cx={hoverPt.x} cy={hoverPt.y} r={5} fill={hoverPt.color} stroke="#FFFFFF" strokeWidth={2} />
                </g>
              )}
            </svg>

            {displayPt && (
              <div
                role="status"
                className="mt-2 inline-flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs text-slate-900 dark:text-slate-50 shadow-sm"
              >
                <span className="inline-block w-3 h-3 rounded-sm shrink-0" style={{ backgroundColor: displayPt.color }} aria-hidden="true" />
                <span className="font-semibold">距離: {formatElevationKm(displayPt.distKm, geometry.totalKm)} km</span>
                <span className="font-semibold">標高: {displayPt.altM.toFixed(1)} m</span>
                <span className="font-semibold">勾配: {displayPt.gradePct.toFixed(1)} %</span>
                {selectedPt && onPointSelect && (
                  <button
                    type="button"
                    onClick={() => onPointSelect(null)}
                    className="min-h-[28px] px-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-100 font-semibold hover:bg-slate-200 dark:hover:bg-slate-700 transition"
                  >
                    選択解除
                  </button>
                )}
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-4 pt-1 border-t border-slate-100 dark:border-slate-700">
            {GRADE_BANDS.map((band) => (
              <div key={band.short} className="flex items-center gap-1.5 text-xs font-medium text-slate-900 dark:text-slate-50">
                <span className="inline-block w-3 h-3 rounded-sm shrink-0" style={{ backgroundColor: band.color }} aria-hidden="true" />
                <span>{band.label}</span>
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  );
};
