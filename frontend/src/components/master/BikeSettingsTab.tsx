import React, { useState } from 'react';
import { Pencil, Plus, Trash2, X } from 'lucide-react';
import { useToast } from '../../contexts/ToastContext';
import { api } from '../../services/api';
import type { Bike } from '../../types';
import { ConfirmDialog } from '../ConfirmDialog';

interface BikeSettingsTabProps {
  bikes: Bike[];
  onRefresh: () => void;
}

export const BikeSettingsTab: React.FC<BikeSettingsTabProps> = ({ bikes, onRefresh }) => {
  const { showToast } = useToast();
  const [showModal, setShowModal] = useState(false);
  const [editingBike, setEditingBike] = useState<Bike | null>(null);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [brand, setBrand] = useState('');
  const [model, setModel] = useState('');
  const [notes, setNotes] = useState('');
  const [saving, setSaving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Bike | null>(null);
  const [deleting, setDeleting] = useState(false);

  const openCreateModal = () => {
    setEditingBike(null);
    setCode('');
    setName('');
    setBrand('');
    setModel('');
    setNotes('');
    setShowModal(true);
  };

  const openEditModal = (bike: Bike) => {
    setEditingBike(bike);
    setCode(bike.bike_code);
    setName(bike.name);
    setBrand(bike.brand || '');
    setModel(bike.model || '');
    setNotes(bike.notes || '');
    setShowModal(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      if (editingBike) {
        await api.put(`/bikes/${editingBike.id}`, { name, brand, model, notes });
        showToast('自転車情報を更新しました', 'success');
      } else {
        await api.post('/bikes', { bike_code: code, name, brand, model, notes });
        showToast('自転車を登録しました', 'success');
      }
      setShowModal(false);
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
      await api.delete(`/bikes/${deleteTarget.id}`);
      showToast(`「${deleteTarget.name}」を削除しました`, 'success');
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
        <h2 className="text-base font-bold text-slate-800 dark:text-slate-100">登録済み自転車一覧</h2>
        <button
          type="button"
          onClick={openCreateModal}
          className="min-h-[40px] flex items-center gap-1.5 px-3.5 py-2 bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 rounded-xl text-xs font-bold transition shadow-sm"
        >
          <Plus className="w-4 h-4" aria-hidden="true" />
          <span>新規自転車登録</span>
        </button>
      </div>

      <div className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 overflow-hidden shadow-sm">
        <table className="w-full text-left text-sm text-slate-700 dark:text-slate-200">
          <thead className="bg-slate-50 dark:bg-slate-900/50 text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase border-b border-slate-200 dark:border-slate-700">
            <tr>
              <th className="px-6 py-4">識別コード</th>
              <th className="px-6 py-4">自転車名称</th>
              <th className="px-6 py-4">ブランド / モデル</th>
              <th className="px-6 py-4">備考</th>
              <th className="px-6 py-4 text-right">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-700/60">
            {bikes.map((b) => (
              <tr key={b.id} className="hover:bg-slate-50 dark:hover:bg-slate-700/30 transition">
                <td className="px-6 py-4 font-mono font-bold text-slate-900 dark:text-slate-50 text-xs">{b.bike_code}</td>
                <td className="px-6 py-4 font-semibold text-slate-900 dark:text-slate-50">{b.name}</td>
                <td className="px-6 py-4 text-xs text-slate-600 dark:text-slate-400">{b.brand} {b.model}</td>
                <td className="px-6 py-4 text-xs text-slate-500 dark:text-slate-400 max-w-xs truncate">{b.notes || '-'}</td>
                <td className="px-6 py-4 text-right space-x-2">
                  <button
                    type="button"
                    onClick={() => openEditModal(b)}
                    aria-label={`${b.name} を編集`}
                    className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
                  >
                    <Pencil className="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setDeleteTarget(b)}
                    aria-label={`${b.name} を削除`}
                    className="p-2 rounded-lg border border-rose-200 dark:border-rose-900/50 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-900/30"
                  >
                    <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {showModal && (
        <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4">
          <form onSubmit={handleSave} className="bg-white dark:bg-slate-800 rounded-2xl max-w-md w-full p-6 space-y-4 border border-slate-200 dark:border-slate-700 shadow-2xl">
            <div className="flex justify-between items-center pb-2 border-b border-slate-200 dark:border-slate-700">
              <h3 className="font-bold text-slate-900 dark:text-slate-50">
                {editingBike ? '自転車情報の編集' : '新規自転車登録'}
              </h3>
              <button type="button" onClick={() => setShowModal(false)} aria-label="閉じる" className="text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200">
                <X className="w-5 h-5" aria-hidden="true" />
              </button>
            </div>

            {!editingBike && (
              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">識別コード *</label>
                <input
                  type="text"
                  required
                  placeholder="例: BIKE-001"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-xl text-sm text-slate-900 dark:text-slate-50"
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">自転車名 *</label>
              <input
                type="text"
                required
                placeholder="例: Trek Emonda SL6"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-xl text-sm text-slate-900 dark:text-slate-50"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">ブランド</label>
                <input
                  type="text"
                  placeholder="例: Trek"
                  value={brand}
                  onChange={(e) => setBrand(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-xl text-sm text-slate-900 dark:text-slate-50"
                />
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">モデル</label>
                <input
                  type="text"
                  placeholder="例: Emonda"
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-xl text-sm text-slate-900 dark:text-slate-50"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">備考</label>
              <textarea
                placeholder="仕様やカスタム履歴など"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                rows={3}
                className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-xl text-sm text-slate-900 dark:text-slate-50"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200 dark:border-slate-700">
              <button type="button" onClick={() => setShowModal(false)} className="px-4 py-2 bg-slate-100 dark:bg-slate-700 hover:bg-slate-200 dark:hover:bg-slate-600 text-slate-800 dark:text-slate-100 rounded-xl text-xs font-bold">
                キャンセル
              </button>
              <button type="submit" disabled={saving} className="px-4 py-2 bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 rounded-xl text-xs font-bold disabled:opacity-50">
                {saving ? '保存中...' : '保存'}
              </button>
            </div>
          </form>
        </div>
      )}

      <ConfirmDialog
        isOpen={deleteTarget !== null}
        title="自転車の削除"
        message={`「${deleteTarget?.name ?? ''}」を削除してもよろしいですか？`}
        confirmLabel="削除する"
        variant="danger"
        isLoading={deleting}
        onConfirm={handleConfirmDelete}
        onCancel={() => { if (!deleting) setDeleteTarget(null); }}
      />
    </div>
  );
};
