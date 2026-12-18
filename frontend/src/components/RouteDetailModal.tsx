import React, { useEffect, useId, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { Check, CloudSun, ExternalLink, Navigation as RouteIcon, Pencil, RefreshCw, X } from 'lucide-react';
import { useRouteDetail } from '../hooks/useRouteDetail';
import type { RouteWeatherSummary } from '../types';
import { ElevationProfileChart } from './ElevationProfileChart';
import { ErrorBanner } from './ErrorBanner';

interface RouteDetailModalProps {
  routeId: number | null;
  onClose: () => void;
  onUpdated?: () => void;
}

function formatWeatherBadge(weather: RouteWeatherSummary | null | undefined): string | null {
  if (!weather) return null;
  const parts: string[] = [];
  if (weather.weather_label) parts.push(weather.weather_label);
  if (weather.temp_max_c != null || weather.temp_min_c != null) {
    const maxStr = weather.temp_max_c != null ? `${weather.temp_max_c.toFixed(1)}℃` : '--';
    const minStr = weather.temp_min_c != null ? `${weather.temp_min_c.toFixed(1)}℃` : '--';
    parts.push(`${maxStr} / ${minStr}`);
  }
  return parts.length > 0 ? parts.join(' ') : null;
}

export const RouteDetailModal: React.FC<RouteDetailModalProps> = ({ routeId, onClose, onUpdated }) => {
  const navigate = useNavigate();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const pressedOutsideRef = useRef(false);
  const titleId = useId();
  const {
    routeDetail,
    loading,
    errorMessage,
    refetch,
    isEditingName,
    editingNameValue,
    setEditingNameValue,
    savingName,
    routeMapRef,
    handleStartEditName,
    handleCancelEditName,
    handleSaveName,
  } = useRouteDetail(routeId, onUpdated);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (routeId !== null && !dialog.open) {
      if (typeof dialog.showModal === 'function') dialog.showModal();
      else dialog.setAttribute('open', '');
    } else if (routeId === null && dialog.open) {
      if (typeof dialog.close === 'function') dialog.close();
      else dialog.removeAttribute('open');
    }
  }, [routeId]);

  if (!routeId) return null;

  const isOutside = (e: React.PointerEvent<HTMLDialogElement>, el: HTMLDialogElement) => {
    const r = el.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onPointerDown={(e) => {
        if (dialogRef.current) pressedOutsideRef.current = isOutside(e, dialogRef.current);
      }}
      onPointerUp={(e) => {
        if (dialogRef.current && pressedOutsideRef.current && isOutside(e, dialogRef.current)) {
          onClose();
        }
        pressedOutsideRef.current = false;
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-3xl max-h-[90vh] overflow-y-auto rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 p-6 text-slate-900 dark:text-slate-50 shadow-2xl space-y-5"
    >
      <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-700">
        <div className="flex items-center gap-2 min-w-0">
          <RouteIcon className="w-5 h-5 text-sky-600 dark:text-sky-400 shrink-0" aria-hidden="true" />
          {loading ? (
            <h1 id={titleId} className="text-lg font-bold text-slate-900 dark:text-slate-50">読み込み中...</h1>
          ) : routeDetail ? (
            isEditingName ? (
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={editingNameValue}
                  onChange={(e) => setEditingNameValue(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') handleSaveName();
                    if (e.key === 'Escape') handleCancelEditName();
                  }}
                  autoFocus
                  aria-label="定番ルート名"
                  className="px-2.5 py-1.5 border border-sky-400 rounded-lg text-sm bg-white dark:bg-slate-900 font-bold focus:outline-none focus:ring-2 focus:ring-sky-500 text-slate-900 dark:text-slate-50"
                />
                <button type="button" onClick={handleSaveName} disabled={savingName} aria-label="保存" className="min-w-[36px] min-h-[36px] flex items-center justify-center bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg transition">
                  <Check className="w-4 h-4" aria-hidden="true" />
                </button>
                <button type="button" onClick={handleCancelEditName} disabled={savingName} aria-label="キャンセル" className="min-w-[36px] min-h-[36px] flex items-center justify-center bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200 rounded-lg hover:bg-slate-300 transition">
                  <X className="w-4 h-4" aria-hidden="true" />
                </button>
              </div>
            ) : (
              <button type="button" onClick={handleStartEditName} title="クリックして定番ルート名を編集" className="flex items-center gap-2 group text-left min-w-0">
                <h1 id={titleId} className="text-lg font-bold text-slate-900 dark:text-slate-50 group-hover:text-sky-600 dark:group-hover:text-sky-400 transition flex items-center gap-1.5 truncate">
                  <span className="truncate">{routeDetail.name}</span>
                  <Pencil className="w-3.5 h-3.5 opacity-60 group-hover:opacity-100 shrink-0" aria-hidden="true" />
                </h1>
                <span className="text-xs text-slate-500 dark:text-slate-400 font-normal shrink-0">#{routeDetail.id}</span>
              </button>
            )
          ) : (
            <h1 id={titleId} className="text-lg font-bold text-slate-900 dark:text-slate-50">定番ルート詳細</h1>
          )}
        </div>
        <button type="button" onClick={onClose} aria-label="閉じる" className="min-w-[44px] min-h-[44px] flex items-center justify-center rounded-lg text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-50 hover:bg-slate-100 dark:hover:bg-slate-700 transition">
          <X className="w-5 h-5" aria-hidden="true" />
        </button>
      </div>

      {errorMessage && <ErrorBanner message={errorMessage} onRetry={refetch} />}

      {loading ? (
        <div className="flex items-center justify-center py-16">
          <RefreshCw className="w-8 h-8 animate-spin text-sky-600 dark:text-sky-400" aria-label="読み込み中" />
        </div>
      ) : routeDetail ? (
        <>
          <div className="space-y-2">
            <span className="text-xs font-bold text-slate-600 dark:text-slate-300">代表コース Polyline プレビュー</span>
            <div className="w-full h-60 rounded-xl border border-slate-200 dark:border-slate-700 overflow-hidden relative shadow-inner z-0">
              <div ref={routeMapRef} className="w-full h-full" />
            </div>
          </div>

          {routeDetail.representative_elevation_profile?.status === 'ok' ? (
            <ElevationProfileChart
              profile={routeDetail.representative_elevation_profile}
              title="代表コース 高低差断面"
            />
          ) : (
            <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 p-4 text-xs text-slate-700 dark:text-slate-300">
              代表コースの高低差断面データはまだ取得されていません。配下のアクティビティ詳細または一括補完から高度データを取得すると表示されます。
            </div>
          )}

          <div className="space-y-3 pt-1">
            <h2 className="text-sm font-bold text-slate-900 dark:text-slate-50">
              走行アクティビティ一覧 ({routeDetail.activities?.length || 0} 件)
            </h2>
            <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
              {routeDetail.activities && routeDetail.activities.length > 0 ? (
                routeDetail.activities.map((act) => {
                  const weatherText = formatWeatherBadge(act.weather);
                  return (
                    <div key={act.id} className="p-3.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/50 flex flex-wrap items-center justify-between gap-3">
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="font-bold text-slate-900 dark:text-slate-50 text-xs">{act.name}</h3>
                          {weatherText && (
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-sky-50 dark:bg-sky-900/50 text-sky-900 dark:text-sky-100 border border-sky-200 dark:border-sky-700">
                              <CloudSun className="w-3 h-3 text-sky-600 dark:text-sky-400" aria-hidden="true" />
                              <span>{weatherText}</span>
                            </span>
                          )}
                        </div>
                        <p className="text-[11px] text-slate-600 dark:text-slate-300">
                          {new Date(act.start_date).toLocaleDateString('ja-JP')} • {act.distance_km} km
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            onClose();
                            navigate(`/items/${act.id}?type=activity`);
                          }}
                          className="min-h-[36px] px-3 py-1.5 bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 rounded-lg text-xs font-semibold transition"
                        >
                          アクティビティ詳細
                        </button>
                        {act.strava_url && (
                          <a
                            href={act.strava_url}
                            target="_blank"
                            rel="noreferrer"
                            className="min-w-[36px] min-h-[36px] flex items-center justify-center rounded-lg border border-orange-300 dark:border-orange-700 text-orange-700 dark:text-orange-300 hover:bg-orange-50 dark:hover:bg-orange-950/40 transition"
                            aria-label="Stravaで表示"
                          >
                            <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
                          </a>
                        )}
                      </div>
                    </div>
                  );
                })
              ) : (
                <p className="text-center py-4 text-slate-500 dark:text-slate-400 text-xs">紐付いているアクティビティがありません</p>
              )}
            </div>
          </div>
        </>
      ) : null}

      <div className="flex justify-end pt-4 border-t border-slate-200 dark:border-slate-700">
        <button type="button" onClick={onClose} className="min-h-[44px] px-4 py-2 bg-slate-200 dark:bg-slate-700 text-slate-900 dark:text-slate-50 rounded-xl text-xs font-semibold hover:bg-slate-300 dark:hover:bg-slate-600 transition">
          閉じる
        </button>
      </div>
    </dialog>
  );
};
