import React from 'react';
import { AlertTriangle, CheckCircle2, RefreshCw } from 'lucide-react';
import type { SyncJobResponse } from '../types';

interface QuickSyncProgressProps {
  jobStatus: SyncJobResponse;
  isSyncing: boolean;
  onReset: () => void;
  onClose: () => void;
}

export const QuickSyncProgress: React.FC<QuickSyncProgressProps> = ({
  jobStatus,
  isSyncing,
  onReset,
  onClose,
}) => {
  const totalItems = jobStatus.total_items ?? 0;
  const processedItems = jobStatus.processed_items ?? 0;
  const progressPct = totalItems > 0 ? Math.min(100, Math.round((processedItems / totalItems) * 100)) : 0;
  const isFinished =
    jobStatus.status === 'completed' ||
    jobStatus.status === 'failed' ||
    jobStatus.status === 'paused_rate_limit';

  const statusLabel =
    jobStatus.status === 'completed'
      ? '同期が完了しました'
      : jobStatus.status === 'paused_rate_limit'
      ? 'レート制限により一時停止'
      : jobStatus.status === 'failed'
      ? '同期に失敗しました'
      : '同期処理を実行中...';

  const barColor =
    jobStatus.status === 'failed'
      ? 'bg-red-600 dark:bg-red-500'
      : jobStatus.status === 'completed'
      ? 'bg-emerald-600 dark:bg-emerald-500'
      : 'bg-orange-600 dark:bg-orange-500';

  return (
    <div className="space-y-4 py-1">
      <div className="p-4 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 space-y-3">
        <div className="flex items-center justify-between text-xs font-bold">
          <span className="flex items-center gap-1.5 text-slate-800 dark:text-slate-100">
            {jobStatus.status === 'completed' ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
            ) : jobStatus.status === 'paused_rate_limit' || jobStatus.status === 'failed' ? (
              <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400" aria-hidden="true" />
            ) : (
              <RefreshCw className="w-4 h-4 animate-spin text-orange-600 dark:text-orange-400" aria-hidden="true" />
            )}
            <span>{statusLabel}</span>
          </span>
          <span className="font-mono text-slate-600 dark:text-slate-300">
            {processedItems} / {totalItems} ({progressPct}%)
          </span>
        </div>

        <div className="w-full h-2.5 bg-slate-200 dark:bg-slate-700 rounded-full overflow-hidden">
          <div
            className={`h-full transition-all duration-300 ${barColor}`}
            style={{ width: `${jobStatus.status === 'completed' ? 100 : progressPct}%` }}
          />
        </div>

        {jobStatus.current_activity_name && (
          <p className="text-xs text-slate-600 dark:text-slate-300 truncate">
            処理中: {jobStatus.current_activity_name}
          </p>
        )}

        <div className="grid grid-cols-3 gap-2 pt-1 text-center text-xs">
          <div className="p-2 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
            <div className="text-[11px] text-slate-500 dark:text-slate-400">新規追加</div>
            <div className="font-bold text-slate-900 dark:text-slate-50">{jobStatus.new_count} 件</div>
          </div>
          <div className="p-2 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
            <div className="text-[11px] text-slate-500 dark:text-slate-400">滞在検知</div>
            <div className="font-bold text-slate-900 dark:text-slate-50">{jobStatus.detected_stops} 件</div>
          </div>
          <div className="p-2 rounded-lg bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
            <div className="text-[11px] text-slate-500 dark:text-slate-400">新規スポット</div>
            <div className="font-bold text-slate-900 dark:text-slate-50">{jobStatus.created_places} 件</div>
          </div>
        </div>
      </div>

      <div className="flex justify-end gap-2">
        {isFinished && (
          <button
            type="button"
            onClick={onReset}
            className="min-h-[44px] px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-600 text-xs font-bold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700"
          >
            条件を変えて再実行
          </button>
        )}
        <button
          type="button"
          onClick={onClose}
          className="min-h-[44px] px-5 py-2 rounded-xl bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 text-xs font-bold"
        >
          {isSyncing ? 'バックグラウンドで継続して閉じる' : '閉じる'}
        </button>
      </div>
    </div>
  );
};
