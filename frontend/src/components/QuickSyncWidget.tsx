import React, { useEffect, useId, useRef } from 'react';
import { MapPin, Navigation as RouteIcon, RefreshCw, X } from 'lucide-react';
import { useStravaSync } from '../hooks/useStravaSync';
import { ConfirmDialog } from './ConfirmDialog';
import { ErrorBanner } from './ErrorBanner';
import { QuickSyncOptions } from './QuickSyncOptions';
import { QuickSyncProgress } from './QuickSyncProgress';

interface QuickSyncWidgetProps {
  onSyncCompleted?: () => void | Promise<void>;
  showSecondaryActions?: boolean;
  detectingRoutes?: boolean;
  backfillingEndpoints?: boolean;
  onDetectRoutes?: () => void;
  onBackfillEndpoints?: () => void;
}

export const QuickSyncWidget: React.FC<QuickSyncWidgetProps> = ({
  onSyncCompleted,
  showSecondaryActions = true,
  detectingRoutes = false,
  backfillingEndpoints = false,
  onDetectRoutes,
  onBackfillEndpoints,
}) => {
  const sync = useStravaSync(onSyncCompleted);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const pressedOutsideRef = useRef(false);
  const titleId = useId();

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (sync.showSyncModal && !dialog.open) {
      if (typeof dialog.showModal === 'function') dialog.showModal();
      else dialog.setAttribute('open', '');
    } else if (!sync.showSyncModal && dialog.open) {
      if (typeof dialog.close === 'function') dialog.close();
      else dialog.removeAttribute('open');
    }
  }, [sync.showSyncModal]);

  const isOutside = (e: React.PointerEvent<HTMLDialogElement>, el: HTMLDialogElement) => {
    const r = el.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };

  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={sync.openSyncModal}
          className="min-h-[44px] flex items-center gap-2 px-4 py-2 bg-orange-600 hover:bg-orange-700 dark:bg-orange-600 dark:hover:bg-orange-500 text-white rounded-xl text-xs font-bold transition shadow-sm"
        >
          <RefreshCw className={`w-4 h-4 ${sync.isSyncing ? 'animate-spin' : ''}`} aria-hidden="true" />
          <span>Stravaから同期</span>
        </button>

        {showSecondaryActions && onDetectRoutes && (
          <button
            type="button"
            onClick={onDetectRoutes}
            disabled={detectingRoutes}
            className="min-h-[44px] flex items-center gap-2 px-3.5 py-2 bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-100 rounded-xl text-xs font-semibold transition border border-slate-200 dark:border-slate-700 disabled:opacity-50"
          >
            <RouteIcon
              className={`w-4 h-4 text-sky-600 dark:text-sky-400 ${detectingRoutes ? 'animate-spin' : ''}`}
              aria-hidden="true"
            />
            <span>定番ルート検出</span>
          </button>
        )}

        {showSecondaryActions && onBackfillEndpoints && (
          <button
            type="button"
            onClick={onBackfillEndpoints}
            disabled={backfillingEndpoints}
            className="min-h-[44px] flex items-center gap-2 px-3.5 py-2 bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-100 rounded-xl text-xs font-semibold transition border border-slate-200 dark:border-slate-700 disabled:opacity-50"
          >
            <MapPin
              className={`w-4 h-4 text-emerald-600 dark:text-emerald-400 ${backfillingEndpoints ? 'animate-spin' : ''}`}
              aria-hidden="true"
            />
            <span>発着点一括検出</span>
          </button>
        )}
      </div>

      <dialog
        ref={dialogRef}
        aria-labelledby={titleId}
        onCancel={(e) => {
          e.preventDefault();
          sync.closeSyncModal();
        }}
        onPointerDown={(e) => {
          if (dialogRef.current) pressedOutsideRef.current = isOutside(e, dialogRef.current);
        }}
        onPointerUp={(e) => {
          if (dialogRef.current && pressedOutsideRef.current && isOutside(e, dialogRef.current)) {
            sync.closeSyncModal();
          }
          pressedOutsideRef.current = false;
        }}
        className="m-auto w-[calc(100%-2rem)] max-w-lg max-h-[90vh] overflow-y-auto rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 p-6 text-slate-900 dark:text-slate-50 shadow-2xl space-y-4"
      >
        <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-700">
          <h1 id={titleId} className="text-base font-bold text-slate-900 dark:text-slate-50 flex items-center gap-2">
            <RefreshCw className={`w-4 h-4 text-orange-600 dark:text-orange-400 ${sync.isSyncing ? 'animate-spin' : ''}`} aria-hidden="true" />
            <span>Stravaアクティビティ同期</span>
          </h1>
          <button
            type="button"
            onClick={sync.closeSyncModal}
            aria-label="閉じる"
            className="min-w-[36px] min-h-[36px] flex items-center justify-center rounded-lg text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-700"
          >
            <X className="w-5 h-5" aria-hidden="true" />
          </button>
        </div>

        {sync.syncError && <ErrorBanner title="同期エラー" message={sync.syncError} />}

        {sync.jobStatus ? (
          <QuickSyncProgress
            jobStatus={sync.jobStatus}
            isSyncing={sync.isSyncing}
            onReset={sync.resetToIdle}
            onClose={sync.closeSyncModal}
          />
        ) : (
          <div className="space-y-4">
            <QuickSyncOptions
              syncMode={sync.syncMode}
              setSyncMode={sync.setSyncMode}
              afterDate={sync.afterDate}
              setAfterDate={sync.setAfterDate}
              beforeDate={sync.beforeDate}
              setBeforeDate={sync.setBeforeDate}
              maxActivities={sync.maxActivities}
              setMaxActivities={sync.setMaxActivities}
              skipExisting={sync.skipExisting}
              setSkipExisting={sync.setSkipExisting}
              detectStops={sync.detectStops}
              setDetectStops={sync.setDetectStops}
              detectEndpoints={sync.detectEndpoints}
              setDetectEndpoints={sync.setDetectEndpoints}
              fetchElevation={sync.fetchElevation}
              setFetchElevation={sync.setFetchElevation}
              fetchWeather={sync.fetchWeather}
              setFetchWeather={sync.setFetchWeather}
              matchRoutes={sync.matchRoutes}
              setMatchRoutes={sync.setMatchRoutes}
              showAdvanced={sync.showAdvanced}
              setShowAdvanced={sync.setShowAdvanced}
              disabled={sync.isSyncing}
            />

            <div className="flex gap-2 pt-2">
              <button
                type="button"
                onClick={sync.closeSyncModal}
                className="flex-1 min-h-[44px] py-2 bg-slate-100 dark:bg-slate-700 hover:bg-slate-200 dark:hover:bg-slate-600 text-slate-800 dark:text-slate-100 rounded-xl text-xs font-bold transition"
              >
                キャンセル
              </button>
              <button
                type="button"
                onClick={sync.handleExecuteSync}
                disabled={sync.isSyncing}
                className="flex-1 min-h-[44px] py-2 bg-orange-600 hover:bg-orange-700 dark:bg-orange-600 dark:hover:bg-orange-500 text-white rounded-xl text-xs font-bold transition disabled:opacity-50 flex items-center justify-center gap-2"
              >
                {sync.isSyncing && <RefreshCw className="w-4 h-4 animate-spin" aria-hidden="true" />}
                <span>{sync.isSyncing ? '処理中...' : '同期を実行'}</span>
              </button>
            </div>
          </div>
        )}
      </dialog>

      <ConfirmDialog
        isOpen={sync.dryRunConfirm !== null}
        title="大量同期の事前見積り確認"
        message={
          sync.dryRunConfirm
            ? `推定新規アクティビティ: ${sync.dryRunConfirm.preview.estimated_new_activities} 件\n推定 Strava API コール: ${sync.dryRunConfirm.preview.estimated_strava_requests} 回\n推定 Open-Meteo コール: ${sync.dryRunConfirm.preview.estimated_meteo_requests} 回\n\nこの内容で同期を実行しますか？`
            : ''
        }
        confirmLabel="同期を開始"
        isLoading={sync.isSyncing}
        onConfirm={sync.confirmDryRunSync}
        onCancel={sync.cancelDryRunSync}
      />
    </>
  );
};
