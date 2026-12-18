import React, { useState } from 'react';
import { FolderOpen, RefreshCw } from 'lucide-react';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { ErrorBanner } from '../components/ErrorBanner';
import { ItemsSearchBar } from '../components/ItemsSearchBar';
import { DeleteTarget, ItemsTable } from '../components/ItemsTable';
import { QuickSyncWidget } from '../components/QuickSyncWidget';
import { useToast } from '../contexts/ToastContext';
import { useItemsSearch } from '../hooks/useItemsSearch';
import { api } from '../services/api';

export const ItemsPage: React.FC = () => {
  const { showToast } = useToast();
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null);
  const [deleting, setDeleting] = useState(false);

  const {
    activeTab,
    page,
    sortBy,
    sortOrder,
    searchInput,
    setSearchInput,
    categoryId,
    bikeId,
    tagId,
    activities,
    places,
    categories,
    bikes,
    tags,
    totalPages,
    loading,
    errorMessage,
    refetch,
    updateParams,
    handleSearchSubmit,
    handleSort,
    resetFilters,
  } = useItemsSearch();

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      if (deleteTarget.type === 'activity') {
        await api.delete(`/activities/${deleteTarget.id}`);
      } else {
        await api.delete(`/places/${encodeURIComponent(deleteTarget.id)}`);
      }
      showToast(`「${deleteTarget.name}」を削除しました`, 'success');
      setDeleteTarget(null);
      await refetch();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '削除に失敗しました';
      showToast(`削除に失敗しました: ${msg}`, 'error');
    } finally {
      setDeleting(false);
    }
  };

  const isEmpty = activeTab === 'activities' ? activities.length === 0 : places.length === 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <h1 className="text-2xl font-black text-slate-900 dark:text-slate-50">アイテム一覧管理</h1>
        <QuickSyncWidget showSecondaryActions={false} onSyncCompleted={refetch} />
      </div>

      <ItemsSearchBar
        activeTab={activeTab}
        searchInput={searchInput}
        setSearchInput={setSearchInput}
        handleSearchSubmit={handleSearchSubmit}
        updateParams={updateParams}
        categories={categories}
        categoryId={categoryId}
        bikes={bikes}
        bikeId={bikeId}
        tags={tags}
        tagId={tagId}
      />

      {errorMessage && (
        <ErrorBanner title="一覧データの取得に失敗しました" message={errorMessage} onRetry={refetch} />
      )}

      {loading ? (
        <div className="flex items-center justify-center py-20">
          <RefreshCw className="w-8 h-8 animate-spin text-sky-600 dark:text-sky-400" aria-label="読み込み中" />
        </div>
      ) : isEmpty ? (
        <div className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 p-12 text-center space-y-3 shadow-sm">
          <FolderOpen className="w-10 h-10 mx-auto text-slate-400 dark:text-slate-500" aria-hidden="true" />
          <p className="text-sm font-bold text-slate-800 dark:text-slate-200">
            条件に一致する{activeTab === 'activities' ? 'アクティビティ' : '滞在スポット'}はありません
          </p>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            検索条件やフィルタを変更するか、フィルタを解除してください。
          </p>
          <button
            type="button"
            onClick={resetFilters}
            className="min-h-[40px] px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 text-xs font-bold transition"
          >
            フィルタを解除
          </button>
        </div>
      ) : (
        <ItemsTable
          activeTab={activeTab}
          activities={activities}
          places={places}
          sortBy={sortBy}
          sortOrder={sortOrder}
          page={page}
          totalPages={totalPages}
          onSort={handleSort}
          onPageChange={(nextPage) => updateParams({ page: nextPage })}
          onRequestDelete={setDeleteTarget}
        />
      )}

      <ConfirmDialog
        isOpen={deleteTarget !== null}
        title={deleteTarget?.type === 'activity' ? 'アクティビティの削除' : '滞在スポットの削除'}
        message={`「${deleteTarget?.name ?? ''}」を削除してもよろしいですか？`}
        confirmLabel="削除する"
        variant="danger"
        isLoading={deleting}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deleting) setDeleteTarget(null);
        }}
      />
    </div>
  );
};
