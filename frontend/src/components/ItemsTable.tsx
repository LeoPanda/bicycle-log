import React from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowDown, ArrowUp, ArrowUpDown, Eye, Trash2 } from 'lucide-react';
import type { Activity, Place } from '../types';

export type DeleteTarget =
  | { type: 'activity'; id: number; name: string }
  | { type: 'place'; id: string; name: string };

interface ItemsTableProps {
  activeTab: 'activities' | 'places';
  activities: Activity[];
  places: Place[];
  sortBy: string;
  sortOrder: string;
  page: number;
  totalPages: number;
  onSort: (colKey: string) => void;
  onPageChange: (nextPage: number) => void;
  onRequestDelete: (target: DeleteTarget) => void;
}

export const ItemsTable: React.FC<ItemsTableProps> = ({
  activeTab,
  activities,
  places,
  sortBy,
  sortOrder,
  page,
  totalPages,
  onSort,
  onPageChange,
  onRequestDelete,
}) => {
  const navigate = useNavigate();

  const renderSortableHeader = (label: string, colKey: string) => {
    const isActive = sortBy === colKey;
    return (
      <th
        onClick={() => onSort(colKey)}
        className="px-6 py-4 cursor-pointer hover:bg-slate-100 dark:hover:bg-slate-800 transition select-none"
      >
        <div className="flex items-center gap-1.5">
          <span>{label}</span>
          <span className={isActive ? 'text-sky-600 dark:text-sky-400 font-bold' : 'text-slate-400'}>
            {isActive ? (
              sortOrder === 'asc' ? <ArrowUp className="w-3.5 h-3.5" aria-hidden="true" /> : <ArrowDown className="w-3.5 h-3.5" aria-hidden="true" />
            ) : (
              <ArrowUpDown className="w-3.5 h-3.5 opacity-50" aria-hidden="true" />
            )}
          </span>
        </div>
      </th>
    );
  };

  return (
    <div className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 shadow-sm overflow-hidden">
      {activeTab === 'activities' ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-slate-700 dark:text-slate-200">
            <thead className="bg-slate-50 dark:bg-slate-900/50 text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase border-b border-slate-200 dark:border-slate-700">
              <tr>
                <th className="px-6 py-4">アクティビティ名</th>
                <th className="px-6 py-4">使用自転車</th>
                {renderSortableHeader('走行距離', 'distance')}
                {renderSortableHeader('獲得標高', 'total_elevation_gain')}
                {renderSortableHeader('滞在スポット', 'stay_count')}
                {renderSortableHeader('開始日時', 'start_date')}
                <th className="px-6 py-4 text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-700/60">
              {activities.map((act) => (
                <tr
                  key={act.id}
                  onClick={() => navigate(`/items/${act.id}?type=activity`)}
                  className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-700/40 transition"
                >
                  <td className="px-6 py-4 font-semibold text-slate-900 dark:text-slate-50">{act.name}</td>
                  <td className="px-6 py-4">{act.bike_name || '-'}</td>
                  <td className="px-6 py-4 font-mono font-medium">{(act.distance / 1000).toFixed(1)} km</td>
                  <td className="px-6 py-4 font-mono font-medium">+{act.total_elevation_gain} m</td>
                  <td className="px-6 py-4">
                    <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-sky-50 text-sky-700 dark:bg-sky-900/40 dark:text-sky-200">
                      {act.stay_count ?? 0} 箇所
                    </span>
                  </td>
                  <td className="px-6 py-4 text-xs text-slate-500 dark:text-slate-400">
                    {new Date(act.start_date).toLocaleString('ja-JP')}
                  </td>
                  <td className="px-6 py-4 text-right space-x-2" onClick={(e) => e.stopPropagation()}>
                    <button
                      type="button"
                      onClick={() => navigate(`/items/${act.id}?type=activity`)}
                      title="View Details"
                      aria-label={`${act.name} の詳細`}
                      className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700"
                    >
                      <Eye className="w-4 h-4" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      onClick={() => onRequestDelete({ type: 'activity', id: act.id, name: act.name })}
                      title="Delete"
                      aria-label={`${act.name} を削除`}
                      className="p-2 rounded-lg border border-rose-200 dark:border-rose-900/50 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-900/30"
                    >
                      <Trash2 className="w-4 h-4" aria-hidden="true" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-slate-700 dark:text-slate-200">
            <thead className="bg-slate-50 dark:bg-slate-900/50 text-xs font-semibold text-slate-600 dark:text-slate-400 uppercase border-b border-slate-200 dark:border-slate-700">
              <tr>
                <th className="px-6 py-4">スポット名称</th>
                <th className="px-6 py-4">カテゴリ</th>
                <th className="px-6 py-4">住所</th>
                <th className="px-6 py-4">訪問回数</th>
                <th className="px-6 py-4 text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-700/60">
              {places.map((place) => (
                <tr
                  key={place.id}
                  onClick={() => navigate(`/items/${encodeURIComponent(place.id)}?type=place`)}
                  className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-700/40 transition"
                >
                  <td className="px-6 py-4 font-semibold text-slate-900 dark:text-slate-50">
                    <div className="flex flex-wrap items-center gap-2">
                      <span>{place.name}</span>
                      {place.exclude_from_analytics === true && (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-bold bg-amber-100 text-amber-800 border border-amber-300 dark:bg-amber-900/50 dark:text-amber-200 dark:border-amber-700">
                          分析除外
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="px-6 py-4">
                    <span className="px-2.5 py-1 rounded-full text-xs font-medium bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-200">
                      {place.category_name || '未分類'}
                    </span>
                  </td>
                  <td className="px-6 py-4 text-xs text-slate-500 dark:text-slate-400 max-w-xs truncate">
                    {place.address || '-'}
                  </td>
                  <td className="px-6 py-4 font-bold text-sky-700 dark:text-sky-300">{place.visit_count ?? 0} 回</td>
                  <td className="px-6 py-4 text-right space-x-2" onClick={(e) => e.stopPropagation()}>
                    <button
                      type="button"
                      onClick={() => navigate(`/items/${encodeURIComponent(place.id)}?type=place`)}
                      title="View Details"
                      aria-label={`${place.name} の詳細`}
                      className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700"
                    >
                      <Eye className="w-4 h-4" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      onClick={() => onRequestDelete({ type: 'place', id: place.id, name: place.name })}
                      title="Delete"
                      aria-label={`${place.name} を削除`}
                      className="p-2 rounded-lg border border-rose-200 dark:border-rose-900/50 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-900/30"
                    >
                      <Trash2 className="w-4 h-4" aria-hidden="true" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="px-6 py-4 border-t border-slate-200 dark:border-slate-700 flex items-center justify-between">
        <span className="text-xs text-slate-600 dark:text-slate-400">
          Page {page} of {totalPages}
        </span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => onPageChange(page - 1)}
            className="min-h-[36px] px-3 py-1.5 border border-slate-300 dark:border-slate-600 rounded-lg text-xs font-medium text-slate-700 dark:text-slate-200 disabled:opacity-40"
          >
            前へ
          </button>
          <button
            type="button"
            disabled={page >= totalPages}
            onClick={() => onPageChange(page + 1)}
            className="min-h-[36px] px-3 py-1.5 border border-slate-300 dark:border-slate-600 rounded-lg text-xs font-medium text-slate-700 dark:text-slate-200 disabled:opacity-40"
          >
            次へ
          </button>
        </div>
      </div>
    </div>
  );
};
