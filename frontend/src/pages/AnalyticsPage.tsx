import React, { useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Filter, RefreshCw } from 'lucide-react';
import { ErrorBanner } from '../components/ErrorBanner';
import { RouteDetailModal } from '../components/RouteDetailModal';
import { HeatmapMapSection } from '../components/analytics/HeatmapMapSection';
import { HeatmapRoutesTable } from '../components/analytics/HeatmapRoutesTable';
import { MetricCardsSection } from '../components/analytics/MetricCardsSection';
import { YearlyMetricsProgressChart } from '../components/analytics/YearlyMetricsProgressChart';
import { HeatmapRoute, useAnalytics } from '../hooks/useAnalytics';

export const AnalyticsPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const {
    rangeType,
    setRangeType,
    bikeId,
    setBikeId,
    selectedMetricTab,
    setSelectedMetricTab,
    metrics,
    bikes,
    availableYears,
    selectedYear,
    heatmapData,
    showSpots,
    setShowSpots,
    isGrayscale,
    setIsGrayscale,
    isFullscreenMap,
    setIsFullscreenMap,
    loadingMetrics,
    metricsError,
    heatmapError,
    refetchMetrics,
    refetchHeatmap,
    handleYearChange,
  } = useAnalytics();

  const viewRouteId = useMemo(() => {
    const raw = searchParams.get('routeId') ?? searchParams.get('route_id');
    if (!raw) return null;
    const parsed = parseInt(raw, 10);
    return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
  }, [searchParams]);

  const handleSelectRoute = (route: HeatmapRoute) => {
    const next = new URLSearchParams(searchParams);
    next.set('routeId', String(route.route_id));
    setSearchParams(next);
  };

  const handleCloseRouteModal = () => {
    const next = new URLSearchParams(searchParams);
    next.delete('routeId');
    next.delete('route_id');
    setSearchParams(next, { replace: true });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-200 dark:border-slate-800">
        <div>
          <h1 className="text-2xl font-black text-slate-900 dark:text-slate-50">アクティビティ分析</h1>
          <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
            走行ログの定量的統計と走行軌跡ヒートマップ
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800 p-1 rounded-xl">
            {[
              { id: 'annual', label: '年別' },
              { id: 'monthly', label: '月別' },
              { id: 'weekly', label: '週別' },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setRangeType(t.id as 'annual' | 'monthly' | 'weekly')}
                className={`min-h-[36px] px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                  rangeType === t.id
                    ? 'bg-white dark:bg-slate-700 text-sky-700 dark:text-sky-300 shadow-sm'
                    : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-slate-100'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1.5">
            <Filter className="w-4 h-4 text-slate-400" aria-hidden="true" />
            <select
              aria-label="自転車フィルタ"
              value={bikeId}
              onChange={(e) => setBikeId(e.target.value)}
              className="min-h-[40px] px-3 py-1.5 bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl text-xs font-semibold text-slate-900 dark:text-slate-50"
            >
              <option value="">すべての自転車</option>
              {bikes.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {metricsError && (
        <ErrorBanner
          title="統計メトリクスの取得に失敗しました"
          message={metricsError}
          onRetry={refetchMetrics}
        />
      )}

      {heatmapError && (
        <ErrorBanner
          title="ヒートマップの取得に失敗しました"
          message={heatmapError}
          onRetry={refetchHeatmap}
        />
      )}

      {loadingMetrics ? (
        <div className="flex items-center justify-center py-20">
          <RefreshCw className="w-8 h-8 animate-spin text-sky-600 dark:text-sky-400" aria-label="読み込み中" />
        </div>
      ) : (
        <div className="space-y-6">
          <MetricCardsSection metrics={metrics} />

          <YearlyMetricsProgressChart
            metrics={metrics}
            selectedMetricTab={selectedMetricTab}
            setSelectedMetricTab={setSelectedMetricTab}
          />

          <HeatmapMapSection
            heatmapData={heatmapData}
            availableYears={availableYears}
            selectedYear={selectedYear}
            onYearChange={handleYearChange}
            showSpots={showSpots}
            setShowSpots={setShowSpots}
            isGrayscale={isGrayscale}
            setIsGrayscale={setIsGrayscale}
            isFullscreenMap={isFullscreenMap}
            setIsFullscreenMap={setIsFullscreenMap}
            onSelectRoute={handleSelectRoute}
          />

          <HeatmapRoutesTable
            routes={heatmapData.routes}
            onSelectRoute={handleSelectRoute}
          />
        </div>
      )}

      <RouteDetailModal
        routeId={viewRouteId}
        onClose={handleCloseRouteModal}
        onUpdated={() => handleYearChange(selectedYear || '')}
      />
    </div>
  );
};
