import { useCallback, useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import { api } from '../services/api';
import { MAP_TILE_ATTRIBUTION, MAP_TILE_MAX_ZOOM, MAP_TILE_URL } from '../config/mapConfig';
import { useToast } from '../contexts/ToastContext';
import type { RouteDetailResponse } from '../types';
import { decodePolyline } from '../utils/polyline';

export function useRouteDetail(routeId: number | null, onUpdated?: () => void) {
  const { showToast } = useToast();
  const [routeDetail, setRouteDetail] = useState<RouteDetailResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [isEditingName, setIsEditingName] = useState(false);
  const [editingNameValue, setEditingNameValue] = useState('');
  const [savingName, setSavingName] = useState(false);

  const routeMapRef = useRef<HTMLDivElement>(null);
  const routeMapInstanceRef = useRef<L.Map | null>(null);

  const fetchRouteDetail = useCallback(async () => {
    if (!routeId) {
      setRouteDetail(null);
      setIsEditingName(false);
      setErrorMessage(null);
      return;
    }

    setLoading(true);
    setErrorMessage(null);
    setIsEditingName(false);
    try {
      const res = await api.getRouteDetail(routeId);
      setRouteDetail(res);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '定番ルートの取得に失敗しました';
      setErrorMessage(msg);
    } finally {
      setLoading(false);
    }
  }, [routeId]);

  useEffect(() => {
    fetchRouteDetail();
  }, [fetchRouteDetail]);

  useEffect(() => {
    if (!routeDetail || !routeMapRef.current) return;

    if (routeMapInstanceRef.current) {
      routeMapInstanceRef.current.remove();
      routeMapInstanceRef.current = null;
    }

    const container = routeMapRef.current as HTMLDivElement & { _leaflet_id?: number | null };
    if (container._leaflet_id) {
      container._leaflet_id = null;
    }

    const coords = decodePolyline(routeDetail.summary_polyline || '');
    if (coords.length === 0) return;

    const map = L.map(routeMapRef.current).setView(coords[0], 12);
    L.tileLayer(MAP_TILE_URL, {
      maxZoom: MAP_TILE_MAX_ZOOM,
      attribution: MAP_TILE_ATTRIBUTION,
    }).addTo(map);

    const polyline = L.polyline(coords, {
      color: '#0284c7',
      weight: 5,
      opacity: 0.9,
    }).addTo(map);

    map.fitBounds(polyline.getBounds(), { padding: [20, 20] });
    routeMapInstanceRef.current = map;

    const timer = window.setTimeout(() => {
      if (routeMapInstanceRef.current === map) {
        map.invalidateSize();
      }
    }, 200);

    return () => {
      window.clearTimeout(timer);
      if (routeMapInstanceRef.current) {
        routeMapInstanceRef.current.remove();
        routeMapInstanceRef.current = null;
      }
    };
  }, [routeDetail]);

  const handleStartEditName = () => {
    if (!routeDetail) return;
    setEditingNameValue(routeDetail.name);
    setIsEditingName(true);
  };

  const handleCancelEditName = () => {
    setIsEditingName(false);
    setEditingNameValue('');
  };

  const handleSaveName = async () => {
    if (!routeDetail || !editingNameValue.trim()) return;
    const trimmed = editingNameValue.trim();
    setSavingName(true);
    setErrorMessage(null);
    try {
      await api.put(`/routes/${routeDetail.id}`, { name: trimmed });
      setRouteDetail({ ...routeDetail, name: trimmed });
      setIsEditingName(false);
      showToast('定番ルート名を更新しました', 'success');
      onUpdated?.();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '定番ルート名の更新に失敗しました';
      setErrorMessage(msg);
      showToast(msg, 'error');
    } finally {
      setSavingName(false);
    }
  };

  return {
    routeDetail,
    loading,
    errorMessage,
    refetch: fetchRouteDetail,
    isEditingName,
    editingNameValue,
    setEditingNameValue,
    savingName,
    routeMapRef,
    handleStartEditName,
    handleCancelEditName,
    handleSaveName,
  };
}
