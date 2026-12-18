import React, { useState } from 'react';
import { Beer, Camera, Church, Coffee, Film, Fuel, Hotel, Landmark, MapPin, Mountain, Pencil, Plus, ShoppingBag, Store, Train, Trash2, Trees, Utensils, X } from 'lucide-react';
import { useToast } from '../../contexts/ToastContext';
import { api } from '../../services/api';
import type { PlaceCategory } from '../../types';
import { ConfirmDialog } from '../ConfirmDialog';

export const CATEGORY_ICONS = [
  { name: 'hotel', label: '宿泊施設', Icon: Hotel },
  { name: 'coffee', label: 'カフェ', Icon: Coffee },
  { name: 'utensils', label: 'レストラン', Icon: Utensils },
  { name: 'store', label: 'コンビニ', Icon: Store },
  { name: 'trees', label: '公園', Icon: Trees },
  { name: 'film', label: '映画館', Icon: Film },
  { name: 'landmark', label: '博物館・美術館', Icon: Landmark },
  { name: 'church', label: '寺社・仏閣', Icon: Church },
  { name: 'train', label: '駅', Icon: Train },
  { name: 'shopping-bag', label: 'ショップ', Icon: ShoppingBag },
  { name: 'camera', label: '撮影スポット', Icon: Camera },
  { name: 'beer', label: '休憩スポット', Icon: Beer },
  { name: 'fuel', label: '給水・補給', Icon: Fuel },
  { name: 'mountain', label: '山・展望台', Icon: Mountain },
  { name: 'map-pin', label: 'その他', Icon: MapPin },
];

interface CategorySettingsTabProps {
  categories: PlaceCategory[];
  onRefresh: () => void;
}

export const CategorySettingsTab: React.FC<CategorySettingsTabProps> = ({ categories, onRefresh }) => {
  const { showToast } = useToast();
  const [showModal, setShowModal] = useState(false);
  const [editingCategory, setEditingCategory] = useState<PlaceCategory | null>(null);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [icon, setIcon] = useState('coffee');
  const [sortOrder, setSortOrder] = useState<number>(100);
  const [saving, setSaving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<PlaceCategory | null>(null);
  const [deleting, setDeleting] = useState(false);

  const openCreateModal = () => {
    setEditingCategory(null);
    setName('');
    setDescription('');
    setIcon('coffee');
    setSortOrder(100);
    setShowModal(true);
  };

  const openEditModal = (cat: PlaceCategory) => {
    setEditingCategory(cat);
    setName(cat.name);
    setDescription(cat.description || '');
    setIcon(cat.icon || 'coffee');
    setSortOrder(cat.sort_order || 100);
    setShowModal(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      if (editingCategory) {
        await api.put(`/place-categories/${editingCategory.id}`, { name, description, icon, sort_order: sortOrder });
        showToast('カテゴリを更新しました', 'success');
      } else {
        await api.post('/place-categories', { name, description, icon, sort_order: sortOrder });
        showToast('カテゴリを登録しました', 'success');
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
      await api.delete(`/place-categories/${deleteTarget.id}`);
      showToast(`カテゴリ「${deleteTarget.name}」を削除しました`, 'success');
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
        <h2 className="text-base font-bold text-slate-800 dark:text-slate-100">スポットカテゴリ一覧</h2>
        <button
          type="button"
          onClick={openCreateModal}
          className="min-h-[40px] flex items-center gap-1.5 px-3.5 py-2 bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 rounded-xl text-xs font-bold transition shadow-sm"
        >
          <Plus className="w-4 h-4" aria-hidden="true" />
          <span>新規カテゴリ登録</span>
        </button>
      </div>

      <div className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 overflow-hidden shadow-sm">
        <table className="w-full text-left text-sm text-slate-700 dark:text-slate-200">
          <thead className="bg-slate-50 dark:bg-slate-900/50 text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase border-b border-slate-200 dark:border-slate-700">
            <tr>
              <th className="px-6 py-4">順序</th>
              <th className="px-6 py-4">カテゴリ名</th>
              <th className="px-6 py-4">説明</th>
              <th className="px-6 py-4 text-right">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-700/60">
            {categories.map((c) => {
              const matchedIcon = CATEGORY_ICONS.find((i) => i.name === c.icon) || CATEGORY_ICONS[14];
              const IconComp = matchedIcon.Icon;
              return (
                <tr key={c.id} className="hover:bg-slate-50 dark:hover:bg-slate-700/30 transition">
                  <td className="px-6 py-4 font-mono font-bold text-slate-500 dark:text-slate-400 text-xs">{c.sort_order}</td>
                  <td className="px-6 py-4 font-semibold text-slate-900 dark:text-slate-50 flex items-center gap-2">
                    <span className="p-1.5 rounded-lg bg-sky-50 dark:bg-sky-900/30 text-sky-600 dark:text-sky-400">
                      <IconComp className="w-4 h-4" aria-hidden="true" />
                    </span>
                    <span>{c.name}</span>
                  </td>
                  <td className="px-6 py-4 text-xs text-slate-600 dark:text-slate-400">{c.description || '-'}</td>
                  <td className="px-6 py-4 text-right space-x-2">
                    <button
                      type="button"
                      onClick={() => openEditModal(c)}
                      aria-label={`${c.name} を編集`}
                      className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
                    >
                      <Pencil className="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setDeleteTarget(c)}
                      aria-label={`${c.name} を削除`}
                      className="p-2 rounded-lg border border-rose-200 dark:border-rose-900/50 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-900/30"
                    >
                      <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {showModal && (
        <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4">
          <form onSubmit={handleSave} className="bg-white dark:bg-slate-800 rounded-2xl max-w-md w-full p-6 space-y-4 border border-slate-200 dark:border-slate-700 shadow-2xl">
            <div className="flex justify-between items-center pb-2 border-b border-slate-200 dark:border-slate-700">
              <h3 className="font-bold text-slate-900 dark:text-slate-50">
                {editingCategory ? 'カテゴリの編集' : '新規カテゴリ登録'}
              </h3>
              <button type="button" onClick={() => setShowModal(false)} aria-label="閉じる" className="text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200">
                <X className="w-5 h-5" aria-hidden="true" />
              </button>
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">カテゴリ名 *</label>
              <input type="text" required placeholder="例: カフェ" value={name} onChange={(e) => setName(e.target.value)} className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-xl text-sm text-slate-900 dark:text-slate-50" />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">アイコン</label>
              <select value={icon} onChange={(e) => setIcon(e.target.value)} className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-xl text-sm text-slate-900 dark:text-slate-50">
                {CATEGORY_ICONS.map((i) => <option key={i.name} value={i.name}>{i.label} ({i.name})</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">表示優先順位 (小さい順)</label>
              <input type="number" value={sortOrder} onChange={(e) => setSortOrder(parseInt(e.target.value, 10) || 100)} className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-xl text-sm text-slate-900 dark:text-slate-50" />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">説明</label>
              <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={2} className="w-full px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-300 dark:border-slate-600 rounded-xl text-sm text-slate-900 dark:text-slate-50" />
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200 dark:border-slate-700">
              <button type="button" onClick={() => setShowModal(false)} className="px-4 py-2 bg-slate-100 dark:bg-slate-700 hover:bg-slate-200 dark:hover:bg-slate-600 text-slate-800 dark:text-slate-100 rounded-xl text-xs font-bold">キャンセル</button>
              <button type="submit" disabled={saving} className="px-4 py-2 bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 rounded-xl text-xs font-bold disabled:opacity-50">{saving ? '保存中...' : '保存'}</button>
            </div>
          </form>
        </div>
      )}

      <ConfirmDialog
        isOpen={deleteTarget !== null}
        title="カテゴリの削除"
        message={`カテゴリ「${deleteTarget?.name ?? ''}」を削除してもよろしいですか？`}
        confirmLabel="削除する"
        variant="danger"
        isLoading={deleting}
        onConfirm={handleConfirmDelete}
        onCancel={() => { if (!deleting) setDeleteTarget(null); }}
      />
    </div>
  );
};
