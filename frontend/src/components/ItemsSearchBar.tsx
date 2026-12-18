import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Activity as ActivityIcon, Filter, MapPin, Navigation as RouteIcon, Search, Tag as TagIcon } from 'lucide-react';
import { api } from '../services/api';
import type { Bike, PlaceCategory, SearchRouteResult, Tag } from '../types';

interface ItemsSearchBarProps {
  activeTab: 'activities' | 'places';
  searchInput: string;
  setSearchInput: (val: string) => void;
  handleSearchSubmit: (e: React.FormEvent) => void;
  updateParams: (params: Record<string, string | number | undefined | null>) => void;
  categories: PlaceCategory[];
  categoryId: string;
  bikes: Bike[];
  bikeId: string;
  tags: Tag[];
  tagId: string;
}

export const ItemsSearchBar: React.FC<ItemsSearchBarProps> = ({
  activeTab,
  searchInput,
  setSearchInput,
  handleSearchSubmit,
  updateParams,
  categories,
  categoryId,
  bikes,
  bikeId,
  tags,
  tagId,
}) => {
  const navigate = useNavigate();
  const [routeSuggestions, setRouteSuggestions] = useState<SearchRouteResult[]>([]);
  const [showRouteDropdown, setShowRouteDropdown] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const trimmed = searchInput.trim();
    if (!trimmed) {
      setRouteSuggestions([]);
      setShowRouteDropdown(false);
      return;
    }
    const timer = window.setTimeout(async () => {
      try {
        const res = await api.search(trimmed);
        setRouteSuggestions(res.routes || []);
      } catch {
        setRouteSuggestions([]);
      }
    }, 280);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    const onOutsideClick = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) {
        setShowRouteDropdown(false);
      }
    };
    document.addEventListener('mousedown', onOutsideClick);
    return () => document.removeEventListener('mousedown', onOutsideClick);
  }, []);

  return (
    <div className="space-y-4">
      <div className="flex border-b border-slate-200 dark:border-slate-800">
        <button
          type="button"
          onClick={() => updateParams({ tab: 'activities', page: 1, q: '', category_id: '' })}
          className={`min-h-[44px] flex items-center gap-2 px-6 py-3 font-bold text-sm border-b-2 transition -mb-px ${
            activeTab === 'activities'
              ? 'border-sky-600 text-sky-700 dark:border-sky-400 dark:text-sky-300'
              : 'border-transparent text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
          }`}
        >
          <ActivityIcon className="w-4 h-4" aria-hidden="true" />
          <span>アクティビティ一覧</span>
        </button>
        <button
          type="button"
          onClick={() => updateParams({ tab: 'places', page: 1, q: '', bike_id: '', tag_id: '' })}
          className={`min-h-[44px] flex items-center gap-2 px-6 py-3 font-bold text-sm border-b-2 transition -mb-px ${
            activeTab === 'places'
              ? 'border-sky-600 text-sky-700 dark:border-sky-400 dark:text-sky-300'
              : 'border-transparent text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
          }`}
        >
          <MapPin className="w-4 h-4" aria-hidden="true" />
          <span>滞在スポット一覧</span>
        </button>
      </div>

      <div className="bg-white dark:bg-slate-800 p-4 rounded-2xl border border-slate-200 dark:border-slate-700 shadow-sm flex flex-col lg:flex-row gap-3 justify-between items-stretch lg:items-center">
        <div ref={boxRef} className="relative flex-1">
          <form onSubmit={handleSearchSubmit} className="relative w-full">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" aria-hidden="true" />
            <input
              type="text"
              aria-label={activeTab === 'activities' ? 'アクティビティ名検索' : 'スポット名・住所検索'}
              placeholder={
                activeTab === 'activities'
                  ? 'アクティビティ名で検索（Enterで確定）...'
                  : 'スポット名・住所で検索（Enterで確定）...'
              }
              value={searchInput}
              onFocus={() => {
                if (routeSuggestions.length > 0) setShowRouteDropdown(true);
              }}
              onChange={(e) => {
                setSearchInput(e.target.value);
                setShowRouteDropdown(true);
              }}
              className="w-full min-h-[44px] pl-10 pr-4 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-sky-500 text-slate-900 dark:text-slate-50"
            />
          </form>

          {showRouteDropdown && routeSuggestions.length > 0 && (
            <div className="absolute left-0 right-0 top-full mt-1.5 bg-white dark:bg-slate-800 rounded-xl shadow-xl border border-slate-200 dark:border-slate-700 z-40 p-1.5">
              <div className="px-2.5 py-1 text-[11px] font-bold text-slate-500 dark:text-slate-400">
                一致する定番ルート（クリックで分析へ直遷移）
              </div>
              {routeSuggestions.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => {
                    setShowRouteDropdown(false);
                    navigate(`/analytics?routeId=${r.id}`);
                  }}
                  className="w-full text-left px-3 py-2 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-700/60 flex items-center justify-between text-xs"
                >
                  <span className="flex items-center gap-2 font-bold text-slate-900 dark:text-slate-100">
                    <RouteIcon className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
                    {r.name}
                  </span>
                  <span className="text-slate-500 dark:text-slate-400">{r.activity_count} ライド</span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {activeTab === 'activities' ? (
            <>
              <div className="flex items-center gap-2 flex-1 sm:flex-initial">
                <Filter className="w-4 h-4 text-slate-400 shrink-0" aria-hidden="true" />
                <select
                  aria-label="使用自転車で絞り込み"
                  value={bikeId}
                  onChange={(e) => updateParams({ bike_id: e.target.value, page: 1 })}
                  className="w-full sm:w-44 min-h-[44px] px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-sky-500 text-slate-900 dark:text-slate-50"
                >
                  <option value="">すべての自転車</option>
                  {bikes.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-center gap-2 flex-1 sm:flex-initial">
                <TagIcon className="w-4 h-4 text-slate-400 shrink-0" aria-hidden="true" />
                <select
                  aria-label="タグで絞り込み"
                  value={tagId}
                  onChange={(e) => updateParams({ tag_id: e.target.value, page: 1 })}
                  className="w-full sm:w-44 min-h-[44px] px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-sky-500 text-slate-900 dark:text-slate-50"
                >
                  <option value="">すべてのタグ</option>
                  {tags.map((t) => (
                    <option key={t.id} value={t.id}>
                      #{t.name}
                    </option>
                  ))}
                </select>
              </div>
            </>
          ) : (
            <div className="flex items-center gap-2 w-full sm:w-auto">
              <Filter className="w-4 h-4 text-slate-400 shrink-0" aria-hidden="true" />
              <select
                aria-label="カテゴリで絞り込み"
                value={categoryId}
                onChange={(e) => updateParams({ category_id: e.target.value, page: 1 })}
                className="w-full sm:w-48 min-h-[44px] px-3 py-2 bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-sky-500 text-slate-900 dark:text-slate-50"
              >
                <option value="">すべてのカテゴリ</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
