import { useCallback, useEffect, useRef, useState } from 'react';
import { useToast } from '../contexts/ToastContext';
import { api } from '../services/api';
import type { DashboardSummary, SearchResponse } from '../types';

export function useDashboard() {
  const { showToast } = useToast();
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [detectingRoutes, setDetectingRoutes] = useState(false);
  const [backfillingEndpoints, setBackfillingEndpoints] = useState(false);
  const [showEndpointsConfirm, setShowEndpointsConfirm] = useState(false);

  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<SearchResponse | null>(null);
  const [isSearching, setIsSearching] = useState(false);
  const [showDropdown, setShowDropdown] = useState(false);
  const searchContainerRef = useRef<HTMLDivElement>(null);

  const fetchDashboard = useCallback(async () => {
    try {
      setLoading(true);
      setErrorMessage(null);
      const res = await api.get<DashboardSummary>('/analytics/dashboard');
      setData(res);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'ダッシュボードデータの取得に失敗しました';
      setErrorMessage(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchDashboard();
  }, [fetchDashboard]);

  useEffect(() => {
    if (!searchQuery.trim()) {
      setSearchResults(null);
      setIsSearching(false);
      setShowDropdown(false);
      return;
    }
    setIsSearching(true);
    const timer = window.setTimeout(async () => {
      try {
        const res = await api.search(searchQuery.trim());
        setSearchResults(res);
        setShowDropdown(true);
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : '検索に失敗しました';
        showToast(msg, 'error');
      } finally {
        setIsSearching(false);
      }
    }, 280);

    return () => window.clearTimeout(timer);
  }, [searchQuery, showToast]);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (searchContainerRef.current && !searchContainerRef.current.contains(e.target as Node)) {
        setShowDropdown(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const requestBackfillEndpoints = () => {
    setShowEndpointsConfirm(true);
  };

  const confirmBackfillEndpoints = async () => {
    try {
      setBackfillingEndpoints(true);
      const res = await api.backfillEndpoints({
        only_missing: true,
        limit: 50,
        dry_run: false,
      });
      setShowEndpointsConfirm(false);
      showToast(
        `発着点一括検出が完了しました（対象: ${res.processed_activities}件 / 新規登録: ${res.created_endpoint_logs}件）`,
        'success'
      );
      await fetchDashboard();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '発着点一括検出に失敗しました';
      showToast(msg, 'error');
    } finally {
      setBackfillingEndpoints(false);
    }
  };

  const handleDetectRoutes = async () => {
    try {
      setDetectingRoutes(true);
      const res = await api.detectRoutes({ scope: 'incremental' });
      showToast(
        `定番ルート自動検出が完了しました（検出ルート: ${res.detected_routes}件 / 紐付け: ${res.grouped_activities}件）`,
        'success'
      );
      await fetchDashboard();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '定番ルート検出に失敗しました';
      showToast(msg, 'error');
    } finally {
      setDetectingRoutes(false);
    }
  };

  return {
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
  };
}
