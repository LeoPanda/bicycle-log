import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Compass, Loader2, MapPin, Navigation as RouteIcon, RefreshCw, Search } from 'lucide-react';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { ErrorBanner } from '../components/ErrorBanner';
import { NearbyPlacesModal } from '../components/NearbyPlacesModal';
import { QuickSyncWidget } from '../components/QuickSyncWidget';
import { RecentActivitiesList } from '../components/RecentActivitiesList';
import { SummaryStatsGrid } from '../components/SummaryStatsGrid';
import { useDashboard } from '../hooks/useDashboard';

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate();
  const [isNearbyOpen, setIsNearbyOpen] = useState(false);
  const {
    data,
    loading,
    errorMessage,
    detectingRoutes,
    backfillingEndpoints,
    showEndpointsConfirm,
    setShowEndpointsConfirm,
    searchQuery,
    setSearchQuery,
    searchResults,
    isSearching,
    showDropdown,
    setShowDropdown,
    searchContainerRef,
    fetchDashboard,
    requestBackfillEndpoints,
    confirmBackfillEndpoints,
    handleDetectRoutes,
  } = useDashboard();

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-3 border-b border-slate-200 dark:border-slate-800">
        <div>
          <h1 className="text-2xl font-black text-slate-900 dark:text-slate-50">ダッシュボード</h1>
          <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
            サイクリングログ＆滞在スポットの全体概要
          </p>
        </div>

        <div ref={searchContainerRef} className="relative w-full lg:w-96">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" aria-hidden="true" />
            <input
              type="text"
              aria-label="スポット・定番ルート横断検索"
              placeholder="スポット・定番ルートを横断検索..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onFocus={() => {
                if (searchResults) setShowDropdown(true);
              }}
              className="w-full min-h-[44px] pl-10 pr-9 py-2 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-sky-500 text-slate-900 dark:text-slate-50 placeholder-slate-400"
            />
            {isSearching && (
              <Loader2 className="w-4 h-4 text-sky-500 animate-spin absolute right-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
            )}
          </div>

          {showDropdown && searchResults && (
            <div className="absolute left-0 right-0 top-full mt-2 bg-white dark:bg-slate-800 rounded-2xl shadow-xl border border-slate-200 dark:border-slate-700 z-50 max-h-96 overflow-y-auto p-2">
              <div className="p-2 text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider">
                滞在スポット
              </div>
              {searchResults.places.length > 0 ? (
                searchResults.places.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => {
                      setShowDropdown(false);
                      navigate(`/items/${encodeURIComponent(p.id)}?type=place`);
                    }}
                    className="w-full text-left p-2.5 hover:bg-slate-100 dark:hover:bg-slate-700/60 rounded-xl flex items-center justify-between text-xs"
                  >
                    <span className="flex items-center gap-2 font-bold text-slate-900 dark:text-slate-100">
                      <MapPin className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" aria-hidden="true" />
                      {p.name}
                    </span>
                    <span className="text-slate-500 dark:text-slate-400 text-[11px]">{p.category_name}</span>
                  </button>
                ))
              ) : (
                <p className="px-3 py-2 text-xs text-slate-500 dark:text-slate-400">該当するスポットはありません</p>
              )}

              <div className="p-2 text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider border-t border-slate-100 dark:border-slate-700 mt-2">
                定番ルート
              </div>
              {searchResults.routes.length > 0 ? (
                searchResults.routes.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => {
                      setShowDropdown(false);
                      navigate(`/analytics?routeId=${r.id}`);
                    }}
                    className="w-full text-left p-2.5 hover:bg-slate-100 dark:hover:bg-slate-700/60 rounded-xl flex items-center justify-between text-xs"
                  >
                    <span className="flex items-center gap-2 font-bold text-slate-900 dark:text-slate-100">
                      <RouteIcon className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
                      {r.name}
                    </span>
                    <span className="text-slate-500 dark:text-slate-400 text-[11px]">{r.activity_count} ライド</span>
                  </button>
                ))
              ) : (
                <p className="px-3 py-2 text-xs text-slate-500 dark:text-slate-400">該当するルートはありません</p>
              )}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setIsNearbyOpen(true)}
            className="min-h-[44px] flex items-center gap-2 px-3.5 py-2 bg-sky-50 hover:bg-sky-100 dark:bg-sky-900/30 dark:hover:bg-sky-900/50 text-sky-700 dark:text-sky-200 rounded-xl text-xs font-bold transition border border-sky-200 dark:border-sky-800"
          >
            <Compass className="w-4 h-4" aria-hidden="true" />
            <span>現在地周辺を探す</span>
          </button>

          <QuickSyncWidget
            showSecondaryActions
            onSyncCompleted={fetchDashboard}
            detectingRoutes={detectingRoutes}
            backfillingEndpoints={backfillingEndpoints}
            onDetectRoutes={handleDetectRoutes}
            onBackfillEndpoints={requestBackfillEndpoints}
          />
        </div>
      </div>

      {errorMessage && (
        <ErrorBanner
          title="ダッシュボードの読み込みに失敗しました"
          message={errorMessage}
          onRetry={fetchDashboard}
        />
      )}

      {loading ? (
        <div className="flex items-center justify-center py-24">
          <RefreshCw className="w-8 h-8 animate-spin text-sky-600 dark:text-sky-400" aria-label="読み込み中" />
        </div>
      ) : data ? (
        <div className="space-y-6">
          <SummaryStatsGrid summary={data.summary} />
          <RecentActivitiesList
            recentActivities={data.recent_activities}
            ranking={data.ranking}
          />
        </div>
      ) : null}

      <ConfirmDialog
        isOpen={showEndpointsConfirm}
        title="発着点の一括検出を実行しますか？"
        message="未設定の過去アクティビティ（最大50件）に対して、開始地点およびゴール地点の滞在スポット・ログを一括検出・登録します。"
        confirmLabel="実行する"
        isLoading={backfillingEndpoints}
        onConfirm={confirmBackfillEndpoints}
        onCancel={() => {
          if (!backfillingEndpoints) setShowEndpointsConfirm(false);
        }}
      />

      <NearbyPlacesModal isOpen={isNearbyOpen} onClose={() => setIsNearbyOpen(false)} />
    </div>
  );
};
