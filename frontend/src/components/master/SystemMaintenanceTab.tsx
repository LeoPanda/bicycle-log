import React, { useState } from 'react';
import { ChevronDown, ChevronUp, Database, ExternalLink, KeyRound, Loader2 } from 'lucide-react';
import { useSystemMaintenance } from '../../hooks/useSystemMaintenance';
import { ConfirmDialog } from '../ConfirmDialog';
import { ErrorBanner } from '../ErrorBanner';
import { ExclusionZonesSection } from './ExclusionZonesSection';

export const SystemMaintenanceTab: React.FC = () => {
  const m = useSystemMaintenance();
  const [showBackfillAdvanced, setShowBackfillAdvanced] = useState(false);

  return (
    <div className="space-y-6">
      {/* 1. Strava OAuth 再連携 */}
      <section className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 p-6 shadow-sm space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="space-y-1">
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-50 flex items-center gap-2">
              <KeyRound className="w-4 h-4 text-orange-600 dark:text-orange-400" aria-hidden="true" />
              <span>Strava OAuth 再連携</span>
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Strava API トークンの有効状態を確認し、必要に応じて再認可を実行します。
            </p>
          </div>
          <button
            type="button"
            onClick={m.handleAuthorizeStrava}
            disabled={m.authorizing}
            className="min-h-[44px] px-4 py-2 rounded-xl bg-orange-600 hover:bg-orange-700 dark:bg-orange-600 dark:hover:bg-orange-500 text-white text-xs font-bold inline-flex items-center justify-center gap-2 disabled:opacity-50 transition"
          >
            {m.authorizing ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> : <ExternalLink className="w-4 h-4" aria-hidden="true" />}
            <span>Strava と再連携する</span>
          </button>
        </div>

        {m.oauthError && <ErrorBanner title="連携状態エラー" message={m.oauthError} onRetry={m.fetchOAuthStatus} />}

        {m.oauthLoading ? (
          <div className="text-xs text-slate-500 dark:text-slate-400 flex items-center gap-2">
            <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> 連携状態を確認中...
          </div>
        ) : m.oauthStatus ? (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700">
              <div className="text-slate-500 dark:text-slate-400">連携ステータス</div>
              <div className="font-bold text-slate-900 dark:text-slate-50 mt-0.5">
                {m.oauthStatus.configured ? '連携済み' : '未設定'}
              </div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700">
              <div className="text-slate-500 dark:text-slate-400">トークンソース</div>
              <div className="font-mono font-bold text-slate-900 dark:text-slate-50 mt-0.5">{m.oauthStatus.source}</div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700">
              <div className="text-slate-500 dark:text-slate-400">有効期限</div>
              <div className="font-mono text-slate-800 dark:text-slate-200 mt-0.5">
                {m.oauthStatus.expires_at ? new Date(m.oauthStatus.expires_at).toLocaleString('ja-JP') : '-'}
              </div>
            </div>
          </div>
        ) : null}
      </section>

      {/* 2. 除外拠点管理 ＆ 一括集約 */}
      <ExclusionZonesSection />

      {/* 3. 過去データ一括補完 */}
      <section className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 p-6 shadow-sm space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="space-y-1">
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-50 flex items-center gap-2">
              <Database className="w-4 h-4 text-sky-600 dark:text-sky-400" aria-hidden="true" />
              <span>過去データ一括補完 (高度 / 気象)</span>
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              未取得アクティビティの高低差断面・気象情報をバッチ補完します（対象件数を事前確認した上で確定実行）。
            </p>
          </div>
          <button
            type="button"
            onClick={m.requestBackfillPreview}
            disabled={m.backfillRunning}
            className="min-h-[44px] px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 text-xs font-bold inline-flex items-center justify-center gap-2 disabled:opacity-50 transition"
          >
            {m.backfillRunning && <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />}
            <span>補完対象を確認して実行</span>
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs text-slate-800 dark:text-slate-200">
          <label className="flex items-center gap-2 cursor-pointer font-semibold">
            <input type="checkbox" checked={m.targets.includes('elevation')} onChange={() => m.toggleTarget('elevation')} />
            <span>高低差断面</span>
          </label>
          <label className="flex items-center gap-2 cursor-pointer font-semibold">
            <input type="checkbox" checked={m.targets.includes('weather')} onChange={() => m.toggleTarget('weather')} />
            <span>気象情報</span>
          </label>
          <label className="flex items-center gap-2">
            <span>件数上限 (最大50):</span>
            <input
              type="number"
              min={1}
              max={50}
              value={m.limit}
              onChange={(e) => m.setLimit(parseInt(e.target.value, 10) || 25)}
              className="w-20 px-2 py-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900"
            />
          </label>
        </div>

        <button
          type="button"
          onClick={() => setShowBackfillAdvanced(!showBackfillAdvanced)}
          aria-expanded={showBackfillAdvanced}
          className="text-xs font-semibold text-slate-600 dark:text-slate-300 inline-flex items-center gap-1 hover:underline"
        >
          {showBackfillAdvanced ? <ChevronUp className="w-3.5 h-3.5" aria-hidden="true" /> : <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />}
          詳細条件（期間・順序・再試行）
        </button>

        {showBackfillAdvanced && (
          <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            <label className="space-y-1">
              <span className="block font-semibold text-slate-600 dark:text-slate-400">開始日</span>
              <input type="date" value={m.afterDate} onChange={(e) => m.setAfterDate(e.target.value)} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800" />
            </label>
            <label className="space-y-1">
              <span className="block font-semibold text-slate-600 dark:text-slate-400">終了日</span>
              <input type="date" value={m.beforeDate} onChange={(e) => m.setBeforeDate(e.target.value)} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800" />
            </label>
            <label className="space-y-1">
              <span className="block font-semibold text-slate-600 dark:text-slate-400">処理順</span>
              <select value={m.order} onChange={(e) => m.setOrder(e.target.value as 'newest_first' | 'oldest_first')} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800">
                <option value="newest_first">新しい順</option>
                <option value="oldest_first">古い順</option>
              </select>
            </label>
            <label className="flex items-center gap-2 cursor-pointer"><input type="checkbox" checked={m.onlyMissing} onChange={(e) => m.setOnlyMissing(e.target.checked)} /> 未取得のみ</label>
            <label className="flex items-center gap-2 cursor-pointer"><input type="checkbox" checked={m.skipNoGps} onChange={(e) => m.setSkipNoGps(e.target.checked)} /> GPS無しスキップ</label>
            <label className="flex items-center gap-2 cursor-pointer"><input type="checkbox" checked={m.retryFailed} onChange={(e) => m.setRetryFailed(e.target.checked)} /> 失敗分を再試行</label>
          </div>
        )}

        {m.backfillResult && (
          <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 text-xs text-emerald-900 dark:text-emerald-100">
            処理: {m.backfillResult.processed_count}件 / 高度更新: {m.backfillResult.elevation_updated}件 / 気象更新: {m.backfillResult.weather_updated}件 / データなし: {m.backfillResult.no_data_marked}件 / 失敗: {m.backfillResult.failed_count}件
          </div>
        )}
      </section>

      <ConfirmDialog
        isOpen={m.backfillConfirm !== null}
        title="過去データ一括補完の実行確認"
        message={
          m.backfillConfirm
            ? `対象候補アクティビティ数: ${m.backfillConfirm.target_count} 件（上限 ${m.limit} 件ずつ処理）\n\n一括補完を実行しますか？`
            : ''
        }
        confirmLabel="補完を実行"
        isLoading={m.backfillRunning}
        onConfirm={m.confirmBackfillRun}
        onCancel={() => { if (!m.backfillRunning) m.setBackfillConfirm(null); }}
      />
    </div>
  );
};
