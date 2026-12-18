import React, { useState } from 'react';
import { Eye, Navigation as RouteIcon, RefreshCw, Trash2 } from 'lucide-react';
import { useToast } from '../../contexts/ToastContext';
import { api } from '../../services/api';
import type { RouteDetectResponse, RouteMaster } from '../../types';
import { ConfirmDialog } from '../ConfirmDialog';

interface RouteSettingsTabProps {
  routes: RouteMaster[];
  onRefresh: () => void;
  onOpenViewModal: (routeId: number) => void;
}

export const RouteSettingsTab: React.FC<RouteSettingsTabProps> = ({
  routes,
  onRefresh,
  onOpenViewModal,
}) => {
  const { showToast } = useToast();
  const [scope, setScope] = useState<'incremental' | 'full_rebuild'>('incremental');
  const [detecting, setDetecting] = useState(false);
  const [rebuildPreview, setRebuildPreview] = useState<RouteDetectResponse | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<RouteMaster | null>(null);
  const [deleting, setDeleting] = useState(false);

  const runDetect = async (targetScope: 'incremental' | 'full_rebuild') => {
    setDetecting(true);
    try {
      const res = await api.detectRoutes({ scope: targetScope, dry_run: false });
      setRebuildPreview(null);
      showToast(
        `定番ルート検出が完了しました（検出: ${res.detected_routes}件 / 紐付け: ${res.grouped_activities}件）`,
        'success'
      );
      onRefresh();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '定番ルート検出に失敗しました';
      showToast(`定番ルート検出に失敗しました: ${msg}`, 'error');
    } finally {
      setDetecting(false);
    }
  };

  const handleDetectClick = async () => {
    if (scope === 'incremental') {
      await runDetect('incremental');
      return;
    }
    setDetecting(true);
    try {
      const preview = await api.detectRoutes({ scope: 'full_rebuild', dry_run: true });
      setRebuildPreview(preview);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '事前見積りに失敗しました';
      showToast(`事前見積りに失敗しました: ${msg}`, 'error');
    } finally {
      setDetecting(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await api.delete(`/routes/${deleteTarget.id}`);
      showToast(`定番ルート「${deleteTarget.name}」を削除しました`, 'success');
      setDeleteTarget(null);
      onRefresh();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '削除に失敗しました';
      showToast(`削除に失敗しました: ${msg}`, 'error');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <h2 className="text-base font-bold text-slate-800 dark:text-slate-100">定番ルート一覧</h2>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="定番ルート検出スコープ"
            value={scope}
            onChange={(e) => setScope(e.target.value as 'incremental' | 'full_rebuild')}
            className="min-h-[40px] px-3 py-1.5 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-xs font-semibold text-slate-800 dark:text-slate-100"
          >
            <option value="incremental">差分検出 (incremental)</option>
            <option value="full_rebuild">全体再構築 (full_rebuild)</option>
          </select>
          <button
            type="button"
            onClick={handleDetectClick}
            disabled={detecting}
            className="min-h-[40px] flex items-center gap-1.5 px-3.5 py-2 bg-emerald-600 hover:bg-emerald-700 dark:bg-emerald-600 dark:hover:bg-emerald-500 text-white rounded-xl text-xs font-bold transition shadow-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${detecting ? 'animate-spin' : ''}`} aria-hidden="true" />
            <span>定番ルート自動検出・再グループ化</span>
          </button>
        </div>
      </div>

      <div className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 overflow-hidden shadow-sm">
        <table className="w-full text-left text-sm text-slate-700 dark:text-slate-200">
          <thead className="bg-slate-50 dark:bg-slate-900/50 text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase border-b border-slate-200 dark:border-slate-700">
            <tr>
              <th className="px-6 py-4">ID</th>
              <th className="px-6 py-4">定番ルート名</th>
              <th className="px-6 py-4">紐付きライド数</th>
              <th className="px-6 py-4 text-right">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-700/60">
            {routes.map((r) => (
              <tr key={r.id} className="hover:bg-slate-50 dark:hover:bg-slate-700/30 transition">
                <td className="px-6 py-4 font-mono font-bold text-slate-500 dark:text-slate-400 text-xs">#{r.id}</td>
                <td className="px-6 py-4 font-semibold text-slate-900 dark:text-slate-50 flex items-center gap-2">
                  <RouteIcon className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" aria-hidden="true" />
                  <span>{r.name}</span>
                </td>
                <td className="px-6 py-4 font-bold text-sky-700 dark:text-sky-300">
                  {r.activity_count || 0} ライド
                </td>
                <td className="px-6 py-4 text-right space-x-2">
                  <button
                    type="button"
                    onClick={() => onOpenViewModal(r.id)}
                    className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
                    title="詳細・編集"
                    aria-label={`${r.name} の詳細`}
                  >
                    <Eye className="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setDeleteTarget(r)}
                    className="p-2 rounded-lg border border-rose-200 dark:border-rose-900/50 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-900/30"
                    title="削除"
                    aria-label={`${r.name} を削除`}
                  >
                    <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {routes.length === 0 && (
          <p className="text-center py-8 text-slate-500 dark:text-slate-400 text-xs">
            定番ルートはありません。「自動検出」を実行してください。
          </p>
        )}
      </div>

      <ConfirmDialog
        isOpen={rebuildPreview !== null}
        title="定番ルート全体再構築の確認"
        message={
          rebuildPreview
            ? `予想検出ルート: ${rebuildPreview.detected_routes} 件\n予想紐付けライド: ${rebuildPreview.grouped_activities} 件\n\nカスタム名・手動紐付けを保持したまま再構築を実行しますか？`
            : ''
        }
        confirmLabel="再構築を実行"
        isLoading={detecting}
        onConfirm={() => runDetect('full_rebuild')}
        onCancel={() => { if (!detecting) setRebuildPreview(null); }}
      />

      <ConfirmDialog
        isOpen={deleteTarget !== null}
        title="定番ルートの削除"
        message={`「${deleteTarget?.name ?? ''}」を削除してもよろしいですか？紐付いているアクティビティの連携は解除されます。`}
        confirmLabel="削除する"
        variant="danger"
        isLoading={deleting}
        onConfirm={handleConfirmDelete}
        onCancel={() => { if (!deleting) setDeleteTarget(null); }}
      />
    </div>
  );
};
