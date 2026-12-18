import React, { useState } from 'react';
import { Plus, Trash2, X } from 'lucide-react';
import { useToast } from '../../contexts/ToastContext';
import { api } from '../../services/api';
import type { Tag } from '../../types';
import { ConfirmDialog } from '../ConfirmDialog';

interface TagSettingsTabProps {
  tags: Tag[];
  onRefresh: () => void;
}

export const TagSettingsTab: React.FC<TagSettingsTabProps> = ({ tags, onRefresh }) => {
  const { showToast } = useToast();
  const [showModal, setShowModal] = useState(false);
  const [name, setName] = useState('');
  const [saving, setSaving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Tag | null>(null);
  const [deleting, setDeleting] = useState(false);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.post('/tags', { name });
      showToast(`タグ「#${name}」を登録しました`, 'success');
      setShowModal(false);
      setName('');
      onRefresh();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '保存に失敗しました';
      showToast(`保存に失敗しました: ${msg}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await api.delete(`/tags/${deleteTarget.id}`);
      showToast(`タグ「#${deleteTarget.name}」を削除しました`, 'success');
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
      <div className="flex justify-between items-center">
        <h2 className="text-base font-bold text-slate-800 dark:text-slate-100">登録済みタグ一覧</h2>
        <button
          type="button"
          onClick={() => setShowModal(true)}
          className="min-h-[40px] flex items-center gap-1.5 px-3.5 py-2 bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 rounded-xl text-xs font-bold transition shadow-sm"
        >
          <Plus className="w-4 h-4" aria-hidden="true" />
          <span>新規タグ登録</span>
        </button>
      </div>

      <div className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 p-6 shadow-sm">
        <div className="flex flex-wrap gap-2.5">
          {tags.map((t) => (
            <div
              key={t.id}
              className="flex items-center gap-2 px-3 py-1.5 bg-slate-100 dark:bg-slate-700 rounded-xl text-xs font-bold text-slate-800 dark:text-slate-100 border border-slate-200 dark:border-slate-600"
            >
              <span>#{t.name}</span>
              <button
                type="button"
                onClick={() => setDeleteTarget(t)}
                title="Delete"
                aria-label={`タグ ${t.name} を削除`}
                className="text-slate-500 dark:text-slate-400 hover:text-rose-600 dark:hover:text-rose-400 transition"
              >
                <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            </div>
          ))}
          {tags.length === 0 && (
            <p className="text-slate-500 dark:text-slate-400 text-xs py-4">登録されたタグはありません</p>
          )}
        </div>
      </div>

      {showModal && (
        <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4">
          <form onSubmit={handleSave} className="bg-white dark:bg-slate-800 rounded-2xl max-w-sm w-full p-6 space-y-4 border border-slate-200 dark:border-slate-700 shadow-2xl">
            <div className="flex justify-between items-center pb-2 border-b border-slate-200 dark:border-slate-700">
              <h3 className="font-bold text-slate-900 dark:text-slate-50">新規タグ登録</h3>
              <button type="button" onClick={() => setShowModal(false)} aria-label="閉じる" className="text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200">
                <X className="w-5 h-5" aria-hidden="true" />
              </button>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">タグ名称 *</label>
              <input
                type="text"
                required
                placeholder="例: ロングライド"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-xl text-sm text-slate-900 dark:text-slate-50"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200 dark:border-slate-700">
              <button type="button" onClick={() => setShowModal(false)} className="px-4 py-2 bg-slate-100 dark:bg-slate-700 hover:bg-slate-200 dark:hover:bg-slate-600 text-slate-800 dark:text-slate-100 rounded-xl text-xs font-bold">
                キャンセル
              </button>
              <button type="submit" disabled={saving} className="px-4 py-2 bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 rounded-xl text-xs font-bold disabled:opacity-50">
                {saving ? '保存中...' : '登録'}
              </button>
            </div>
          </form>
        </div>
      )}

      <ConfirmDialog
        isOpen={deleteTarget !== null}
        title="タグの削除"
        message={`タグ「#${deleteTarget?.name ?? ''}」を削除してもよろしいですか？`}
        confirmLabel="削除する"
        variant="danger"
        isLoading={deleting}
        onConfirm={handleConfirmDelete}
        onCancel={() => { if (!deleting) setDeleteTarget(null); }}
      />
    </div>
  );
};
