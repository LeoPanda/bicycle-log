import { useCallback, useEffect, useState } from 'react';
import { api, NearbyPlace } from '../services/api';
import { useToast } from '../contexts/ToastContext';

interface UsePlaceEditParams {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: (newPlaceId?: string | number) => void;
  editingStay?: { id: number; latitude?: number; longitude?: number } | null;
  item: {
    id: string | number;
    latitude: number;
    longitude: number;
    exclude_from_analytics?: boolean;
  };
  itemType: 'activity' | 'place';
}

export function usePlaceEdit({
  isOpen,
  onClose,
  onSuccess,
  editingStay,
  item,
  itemType,
}: UsePlaceEditParams) {
  const { showToast } = useToast();
  const [placeSearchQuery, setPlaceSearchQuery] = useState('');
  const [nearbyPlaces, setNearbyPlaces] = useState<NearbyPlace[]>([]);
  const [loadingNearby, setLoadingNearby] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [selectedPlace, setSelectedPlace] = useState<NearbyPlace | null>(null);
  const [savingPlace, setSavingPlace] = useState(false);
  const [excludeFromAnalytics, setExcludeFromAnalytics] = useState(Boolean(item?.exclude_from_analytics));
  const [savingExclusion, setSavingExclusion] = useState(false);

  const targetLat = editingStay?.latitude ?? item.latitude;
  const targetLng = editingStay?.longitude ?? item.longitude;

  const fetchNearbyPlaces = useCallback(async (lat: number, lng: number, query: string) => {
    setLoadingNearby(true);
    setSearchError(null);
    try {
      const res = await api.searchNearbyPlaces(lat, lng, 2000, query || undefined);
      setNearbyPlaces(res);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '周辺スポット検索に失敗しました';
      setSearchError(msg);
    } finally {
      setLoadingNearby(false);
    }
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    setSelectedPlace(null);
    setPlaceSearchQuery('');
    setExcludeFromAnalytics(Boolean(item?.exclude_from_analytics));
    fetchNearbyPlaces(targetLat, targetLng, '');
  }, [isOpen, item?.exclude_from_analytics, targetLat, targetLng, fetchNearbyPlaces]);

  const handleToggleExclusion = async (nextValue: boolean) => {
    if (itemType !== 'place' || editingStay || savingExclusion) return;
    const prev = excludeFromAnalytics;
    setExcludeFromAnalytics(nextValue);
    setSavingExclusion(true);
    try {
      await api.put(`/places/${encodeURIComponent(String(item.id))}`, {
        exclude_from_analytics: nextValue,
      });
      showToast(
        nextValue ? '分析（ランキング・統計・ヒートマップ）から除外しました' : '分析対象に含めました',
        'success'
      );
      onSuccess();
    } catch (err: unknown) {
      setExcludeFromAnalytics(prev);
      const msg = err instanceof Error ? err.message : '除外設定の更新に失敗しました';
      showToast(`除外設定の更新に失敗しました: ${msg}`, 'error');
    } finally {
      setSavingExclusion(false);
    }
  };

  const handleSavePlaceChange = async () => {
    if (!selectedPlace) return;
    setSavingPlace(true);
    try {
      if (editingStay) {
        await api.updateStayLogPlace(editingStay.id, {
          place_id: selectedPlace.id,
          name: selectedPlace.name,
          address: selectedPlace.address ?? undefined,
          latitude: selectedPlace.latitude,
          longitude: selectedPlace.longitude,
          category_name: selectedPlace.category_name,
        });
        showToast('滞在地点を更新しました', 'success');
        onSuccess();
      } else if (itemType === 'place' && item) {
        const res = await api.overwritePlace(String(item.id), {
          new_place_id: selectedPlace.id,
          name: selectedPlace.name,
          address: selectedPlace.address ?? undefined,
          latitude: selectedPlace.latitude,
          longitude: selectedPlace.longitude,
          category_name: selectedPlace.category_name,
        });
        showToast('地点情報を更新しました', 'success');
        onSuccess(res?.id);
      }
      onClose();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '地点の更新に失敗しました';
      showToast(`地点の更新に失敗しました: ${msg}`, 'error');
    } finally {
      setSavingPlace(false);
    }
  };

  return {
    placeSearchQuery,
    setPlaceSearchQuery,
    nearbyPlaces,
    loadingNearby,
    searchError,
    selectedPlace,
    setSelectedPlace,
    savingPlace,
    excludeFromAnalytics,
    savingExclusion,
    searchNearby: () => fetchNearbyPlaces(targetLat, targetLng, placeSearchQuery),
    handleToggleExclusion,
    handleSavePlaceChange,
  };
}
