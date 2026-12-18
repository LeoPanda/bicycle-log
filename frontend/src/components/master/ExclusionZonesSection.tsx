import React, { useId, useState } from 'react';
import { ChevronDown, ChevronUp, Layers, Loader2, Pencil, Plus, ShieldAlert, Trash2 } from 'lucide-react';
import { useExclusionZones } from '../../hooks/useExclusionZones';
import type { ApplyExclusionZonesResponse } from '../../types';
import { ConfirmDialog } from '../ConfirmDialog';
import { ErrorBanner } from '../ErrorBanner';
import { ExclusionZoneModal } from './ExclusionZoneModal';

function ApplyPreviewContent({ preview }: { preview: ApplyExclusionZonesResponse }) {
  const items = preview.preview_items ?? [];
  return (
    <div className="space-y-3 text-xs">
      <div className="grid grid-cols-2 gap-2 p-2.5 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700">
        <div>対象拠点: <strong className="text-slate-900 dark:text-slate-50">{preview.zone_count} 件</strong></div>
        <div>集約スポット: <strong className="text-slate-900 dark:text-slate-50">{preview.target_place_count} 件</strong></div>
        <div>滞在ログ付替: <strong className="text-slate-900 dark:text-slate-50">{preview.reassigned_stay_logs_count} 件</strong></div>
        <div>削除予定スポット: <strong className="text-amber-700 dark:text-amber-300">{preview.deleted_places_count} 件</strong></div>
        {preview.skipped_locked_count > 0 && (
          <div className="col-span-2 text-slate-500 dark:text-slate-400">
            手動固定スキップ: {preview.skipped_locked_count} 件
          </div>
        )}
      </div>

      {items.length === 0 ? (
        <p className="text-slate-600 dark:text-slate-300">
          新たに集約・削除される対象スポットはありません。
        </p>
      ) : (
        <div className="space-y-1.5">
          <p className="font-semibold text-slate-700 dark:text-slate-200">集約対象スポット一覧</p>
          <ul className="max-h-48 overflow-y-auto divide-y divide-slate-200 dark:divide-slate-700 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900/40">
            {items.map((item) => (
              <li key={item.place_id} className="px-3 py-2 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="font-semibold text-slate-900 dark:text-slate-100 truncate">
                    {item.place_name}
                  </div>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400">
                    滞在 {item.stay_log_count}件 ・ 距離 {Math.round(item.distance_m)}m → {item.target_zone_name}
                  </div>
                </div>
                {item.will_delete && (
                  <span className="shrink-0 px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-100 text-rose-800 dark:bg-rose-900/50 dark:text-rose-200">
                    統合削除
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export const ExclusionZonesSection: React.FC = () => {
  const z = useExclusionZones();
  const [showAdvanced, setShowAdvanced] = useState(false);
  const tableCaptionId = useId();
  const advancedId = useId();

  return (
    <section className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 p-6 shadow-sm space-y-4">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="space-y-1">
          <h2 className="text-base font-bold text-slate-900 dark:text-slate-50 flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-amber-600 dark:text-amber-400" aria-hidden="true" />
            <span>除外拠点管理 ＆ 一括集約</span>
          </h2>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            自宅や職場などの除外拠点を登録すると、半径内のスポットが拠点スポットへ集約され、ランキング・統計・ヒートマップから除外されます。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={z.openCreateModal}
            className="min-h-[44px] px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-700 hover:bg-slate-50 dark:hover:bg-slate-600 text-slate-800 dark:text-slate-100 text-xs font-bold inline-flex items-center justify-center gap-1.5 transition"
          >
            <Plus className="w-4 h-4" aria-hidden="true" />
            <span>拠点を追加</span>
          </button>
          <button
            type="button"
            onClick={z.requestApplyPreview}
            disabled={z.applying || z.loading}
            className="min-h-[44px] px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-700 dark:bg-amber-500 dark:hover:bg-amber-400 text-white dark:text-slate-950 text-xs font-bold inline-flex items-center justify-center gap-2 disabled:opacity-50 transition"
          >
            {z.applying ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> : <Layers className="w-4 h-4" aria-hidden="true" />}
            <span>一括集約</span>
          </button>
        </div>
      </div>

      {z.error && (
        <ErrorBanner title="除外拠点一覧の取得に失敗しました" message={z.error} onRetry={z.fetchZones} />
      )}

      {z.loading ? (
        <div className="text-xs text-slate-500 dark:text-slate-400 flex items-center gap-2 py-4">
          <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> 除外拠点を読み込み中...
        </div>
      ) : z.zones.length === 0 && !z.error ? (
        <div className="p-6 rounded-xl bg-slate-50 dark:bg-slate-900/50 border border-dashed border-slate-300 dark:border-slate-700 text-center space-y-2">
          <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">
            登録済みの除外拠点はありません
          </p>
          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            「拠点を追加」から自宅や職場などを登録してください。
          </p>
        </div>
      ) : z.zones.length > 0 ? (
        <div
          tabIndex={0}
          role="region"
          aria-labelledby={tableCaptionId}
          className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-700"
        >
          <table className="w-full text-left text-xs text-slate-700 dark:text-slate-200">
            <caption id={tableCaptionId} className="sr-only">登録済み除外拠点一覧</caption>
            <thead className="bg-slate-50 dark:bg-slate-900/60 text-[11px] font-semibold text-slate-600 dark:text-slate-400 border-b border-slate-200 dark:border-slate-700">
              <tr>
                <th scope="col" className="px-4 py-3">拠点名</th>
                <th scope="col" className="px-4 py-3">中心座標（緯度, 経度）</th>
                <th scope="col" className="px-4 py-3">半径</th>
                <th scope="col" className="px-4 py-3">集約済み滞在回数</th>
                <th scope="col" className="px-4 py-3 text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-700/60">
              {z.zones.map((zone) => (
                <tr key={zone.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-700/30">
                  <td className="px-4 py-3 font-bold text-slate-900 dark:text-slate-50 whitespace-nowrap">
                    {zone.name}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-600 dark:text-slate-300 whitespace-nowrap">
                    {zone.latitude.toFixed(5)}, {zone.longitude.toFixed(5)}
                  </td>
                  <td className="px-4 py-3 font-mono whitespace-nowrap">{zone.radius_meters} m</td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    <span className="px-2.5 py-0.5 rounded-full font-semibold bg-amber-100 text-amber-800 dark:bg-amber-900/50 dark:text-amber-200">
                      {zone.stay_log_count} 回
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap space-x-1.5">
                    <button
                      type="button"
                      onClick={() => z.openEditModal(zone)}
                      aria-label={`${zone.name} を編集`}
                      className="min-h-[36px] min-w-[36px] inline-flex items-center justify-center p-2 rounded-lg border border-slate-200 dark:border-slate-600 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700"
                    >
                      <Pencil className="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      onClick={() => z.requestDelete(zone)}
                      aria-label={`${zone.name} を削除`}
                      className="min-h-[36px] min-w-[36px] inline-flex items-center justify-center p-2 rounded-lg border border-rose-200 dark:border-rose-900/60 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-900/30"
                    >
                      <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <div>
        <button
          type="button"
          onClick={() => setShowAdvanced((prev) => !prev)}
          aria-expanded={showAdvanced}
          aria-controls={advancedId}
          className="text-xs font-semibold text-slate-600 dark:text-slate-300 inline-flex items-center gap-1 hover:underline"
        >
          {showAdvanced ? <ChevronUp className="w-3.5 h-3.5" aria-hidden="true" /> : <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />}
          詳細オプション
        </button>

        {showAdvanced && (
          <div id={advancedId} className="mt-2 p-3 rounded-xl bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 text-xs">
            <label className="flex items-center gap-2.5 text-slate-700 dark:text-slate-200 cursor-pointer">
              <input
                type="checkbox"
                checked={z.overwriteManual}
                onChange={(e) => z.setOverwriteManual(e.target.checked)}
                className="w-4 h-4 rounded border-slate-300 dark:border-slate-600"
              />
              <span>手動で分析対象に固定したスポットも上書きする</span>
            </label>
          </div>
        )}
      </div>

      <ExclusionZoneModal
        isOpen={z.modalOpen}
        editingZone={z.editingZone}
        saving={z.saving}
        onClose={z.closeModal}
        onSubmit={z.saveZone}
      />

      <ConfirmDialog
        isOpen={z.deleteTarget !== null}
        title="除外拠点の削除"
        message={
          z.deleteTarget
            ? `除外拠点「${z.deleteTarget.name}」を削除してもよろしいですか？\n（削除しても過去の滞在履歴は保持されます）`
            : ''
        }
        confirmLabel="削除する"
        variant="danger"
        isLoading={z.deleting}
        onConfirm={z.confirmDelete}
        onCancel={z.cancelDelete}
      />

      <ConfirmDialog
        isOpen={z.applyPreview !== null}
        title="既存スポットの一括集約確認"
        message={z.applyPreview ? <ApplyPreviewContent preview={z.applyPreview} /> : ''}
        confirmLabel="集約を実行する"
        isLoading={z.applying}
        onConfirm={z.confirmApply}
        onCancel={z.cancelApplyPreview}
      />
    </section>
  );
};
