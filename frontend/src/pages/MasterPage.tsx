import React, { useCallback, useEffect, useState } from 'react';
import { useLocation, useSearchParams } from 'react-router-dom';
import { Bike as BikeIcon, MapPin, Navigation as RouteIcon, RefreshCw, Tag as TagIcon, Wrench } from 'lucide-react';
import { ErrorBanner } from '../components/ErrorBanner';
import { RouteDetailModal } from '../components/RouteDetailModal';
import { BikeSettingsTab } from '../components/master/BikeSettingsTab';
import { CategorySettingsTab } from '../components/master/CategorySettingsTab';
import { RouteSettingsTab } from '../components/master/RouteSettingsTab';
import { SystemMaintenanceTab } from '../components/master/SystemMaintenanceTab';
import { TagSettingsTab } from '../components/master/TagSettingsTab';
import { api } from '../services/api';
import type { Bike, PlaceCategory, RouteMaster, Tag } from '../types';

type MasterTab = 'bikes' | 'categories' | 'tags' | 'routes' | 'settings';

export const MasterPage: React.FC = () => {
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const [activeTab, setActiveTab] = useState<MasterTab>(() =>
    location.pathname === '/settings' ? 'settings' : 'bikes'
  );

  const [bikes, setBikes] = useState<Bike[]>([]);
  const [categories, setCategories] = useState<PlaceCategory[]>([]);
  const [tags, setTags] = useState<Tag[]>([]);
  const [routes, setRoutes] = useState<RouteMaster[]>([]);

  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const routeIdParam = searchParams.get('route_id');
  const viewRouteId =
    routeIdParam && !isNaN(parseInt(routeIdParam, 10)) ? parseInt(routeIdParam, 10) : null;

  const openViewModal = (routeId: number) => {
    const newParams = new URLSearchParams(searchParams);
    newParams.set('tab', 'routes');
    newParams.set('route_id', routeId.toString());
    setSearchParams(newParams);
  };

  const handleCloseViewModal = () => {
    const newParams = new URLSearchParams(searchParams);
    newParams.delete('route_id');
    setSearchParams(newParams, { replace: true });
  };

  const loadData = useCallback(async () => {
    if (activeTab === 'settings') {
      setErrorMessage(null);
      return;
    }
    setLoading(true);
    setErrorMessage(null);
    try {
      if (activeTab === 'bikes') {
        const res = await api.get<Bike[]>('/bikes');
        setBikes(res);
      } else if (activeTab === 'categories') {
        const res = await api.get<PlaceCategory[]>('/place-categories');
        setCategories(res);
      } else if (activeTab === 'tags') {
        const res = await api.get<Tag[]>('/tags');
        setTags(res);
      } else {
        const res = await api.get<RouteMaster[]>('/routes');
        setRoutes(res);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'マスタデータの取得に失敗しました';
      setErrorMessage(msg);
    } finally {
      setLoading(false);
    }
  }, [activeTab]);

  useEffect(() => {
    const tabParam = searchParams.get('tab');
    if (
      tabParam === 'categories' ||
      tabParam === 'tags' ||
      tabParam === 'routes' ||
      tabParam === 'settings' ||
      tabParam === 'bikes'
    ) {
      setActiveTab(tabParam);
    } else if (location.pathname === '/settings') {
      setActiveTab('settings');
    } else {
      setActiveTab('bikes');
    }
  }, [searchParams, location.pathname]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleTabChange = (tab: MasterTab) => {
    setActiveTab(tab);
    const newParams = new URLSearchParams(searchParams);
    newParams.set('tab', tab);
    setSearchParams(newParams);
  };

  const tabs: Array<{ id: MasterTab; label: string; Icon: React.FC<{ className?: string }> }> = [
    { id: 'bikes', label: '自転車マスタ', Icon: BikeIcon },
    { id: 'categories', label: 'スポットカテゴリ', Icon: MapPin },
    { id: 'tags', label: 'タグマスタ', Icon: TagIcon },
    { id: 'routes', label: '定番ルート管理', Icon: RouteIcon },
    { id: 'settings', label: 'システム設定・連携', Icon: Wrench },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2 border-b border-slate-200 dark:border-slate-800">
        <div>
          <h1 className="text-2xl font-black text-slate-900 dark:text-slate-50">マスタデータ・システム設定</h1>
          <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
            自転車・スポットカテゴリ・タグ・定番ルート・外部連携と一括保守
          </p>
        </div>
      </div>

      {errorMessage && (
        <ErrorBanner title="マスタデータ取得エラー" message={errorMessage} onRetry={loadData} />
      )}

      <div className="flex overflow-x-auto border-b border-slate-200 dark:border-slate-800 -mb-px">
        {tabs.map(({ id, label, Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => handleTabChange(id)}
            className={`min-h-[44px] shrink-0 flex items-center gap-2 px-5 py-3 font-bold text-sm border-b-2 transition ${
              activeTab === id
                ? 'border-sky-600 text-sky-700 dark:border-sky-400 dark:text-sky-300'
                : 'border-transparent text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
            }`}
          >
            <Icon className="w-4 h-4" aria-hidden="true" />
            <span>{label}</span>
          </button>
        ))}
      </div>

      {loading ? (
        <div className="flex items-center justify-center py-20">
          <RefreshCw className="w-8 h-8 animate-spin text-sky-600 dark:text-sky-400" aria-label="読み込み中" />
        </div>
      ) : (
        <>
          {activeTab === 'bikes' && <BikeSettingsTab bikes={bikes} onRefresh={loadData} />}
          {activeTab === 'categories' && (
            <CategorySettingsTab categories={categories} onRefresh={loadData} />
          )}
          {activeTab === 'tags' && <TagSettingsTab tags={tags} onRefresh={loadData} />}
          {activeTab === 'routes' && (
            <RouteSettingsTab routes={routes} onRefresh={loadData} onOpenViewModal={openViewModal} />
          )}
          {activeTab === 'settings' && <SystemMaintenanceTab />}
        </>
      )}

      <RouteDetailModal routeId={viewRouteId} onClose={handleCloseViewModal} onUpdated={loadData} />
    </div>
  );
};
