import { useCallback, useEffect, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { api } from '../services/api';
import { useToast } from '../contexts/ToastContext';
import type { ActivityDetailResponse, ActivityTagItem } from '../types';
import type { components } from '../types/api.generated';
import type { SelectedElevationPoint } from '../utils/elevationChart';

export type PlaceResponse = components['schemas']['PlaceResponse'];
export type StayLogResponse = components['schemas']['StayLogResponse'];
export type ActivityStayLogImageItem = components['schemas']['ActivityStayLogImageItem'];
export type StayLogImageResponse = components['schemas']['StayLogImageResponse'];

export interface PlaceStayLogItem extends StayLogResponse {
  activity_start_date?: string | null;
}

export interface PlaceDetailData extends PlaceResponse {
  category_name?: string;
  category_icon?: string | null;
  visit_count?: number;
  stay_logs?: PlaceStayLogItem[];
  tags?: ActivityTagItem[];
}

export type ItemDetailData = ActivityDetailResponse | PlaceDetailData;
export type DetailImageItem = ActivityStayLogImageItem | StayLogImageResponse;

export function isActivityDetail(item: ItemDetailData): item is ActivityDetailResponse {
  return 'strava_url' in item;
}

export interface EditingStayTarget {
  id: number;
  latitude?: number;
  longitude?: number;
}

export const useItemDetail = () => {
  const { id } = useParams<{ id: string }>();
  const [searchParams] = useSearchParams();
  const { showToast } = useToast();
  const itemType: 'activity' | 'place' = searchParams.get('type') === 'place' ? 'place' : 'activity';

  const [item, setItem] = useState<ItemDetailData | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Enrichment fetch states
  const [fetchingElevation, setFetchingElevation] = useState(false);
  const [elevationError, setElevationError] = useState<string | null>(null);
  const [fetchingWeather, setFetchingWeather] = useState(false);
  const [weatherError, setWeatherError] = useState<string | null>(null);

  // Modals state
  const [showImageModal, setShowImageModal] = useState(false);
  const [selectedStayId, setSelectedStayId] = useState<number | null>(null);
  const [viewingImage, setViewingImage] = useState<DetailImageItem | null>(null);
  const [showPlaceModal, setShowPlaceModal] = useState(false);
  const [editingStay, setEditingStay] = useState<EditingStayTarget | null>(null);
  const [showCategoryModal, setShowCategoryModal] = useState(false);
  const [showBikeModal, setShowBikeModal] = useState(false);

  // Map state
  const [showSpots, setShowSpots] = useState(true);
  const [isGrayscale, setIsGrayscale] = useState(false);
  const [selectedElevationPoint, setSelectedElevationPoint] = useState<SelectedElevationPoint | null>(null);

  const fetchItemDetail = useCallback(async () => {
    setSelectedElevationPoint(null);
    if (!id) {
      setErrorMessage('IDが指定されていません');
      setLoading(false);
      return;
    }
    setLoading(true);
    setErrorMessage(null);
    try {
      if (itemType === 'activity') {
        const res = await api.getActivityDetail(Number(id));
        setItem(res);
      } else {
        const res = await api.get<PlaceDetailData>(`/places/${encodeURIComponent(id)}`);
        setItem(res);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '詳細データの取得に失敗しました';
      setErrorMessage(msg);
    } finally {
      setLoading(false);
    }
  }, [id, itemType]);

  useEffect(() => {
    fetchItemDetail();
  }, [fetchItemDetail]);

  const fetchElevationProfile = useCallback(
    async (force = false) => {
      if (itemType !== 'activity' || !id) return;
      setSelectedElevationPoint(null);
      setFetchingElevation(true);
      setElevationError(null);
      try {
        const profile = await api.fetchActivityElevationProfile(Number(id), force);
        setItem((prev) => (prev ? { ...prev, elevation_profile: profile } : prev));
        if (profile.status === 'ok') {
          showToast('高低差断面データを取得しました', 'success');
        } else if (profile.status === 'no_data') {
          showToast('このアクティビティには高度データがありません', 'info');
        } else {
          showToast('高低差断面の取得に失敗しました', 'warning');
        }
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : '高低差断面の取得に失敗しました';
        setElevationError(msg);
        showToast(msg, 'error');
      } finally {
        setFetchingElevation(false);
      }
    },
    [id, itemType, showToast]
  );

  const fetchWeather = useCallback(
    async (force = false) => {
      if (itemType !== 'activity' || !id) return;
      setFetchingWeather(true);
      setWeatherError(null);
      try {
        const weather = await api.fetchActivityWeather(Number(id), force);
        setItem((prev) => (prev ? { ...prev, weather } : prev));
        if (weather.status === 'ok') {
          showToast('気象情報を取得しました', 'success');
        } else if (weather.status === 'no_data') {
          showToast('該当日の気象データがありません', 'info');
        } else {
          showToast('気象情報の取得に失敗しました', 'warning');
        }
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : '気象情報の取得に失敗しました';
        setWeatherError(msg);
        showToast(msg, 'error');
      } finally {
        setFetchingWeather(false);
      }
    },
    [id, itemType, showToast]
  );

  const updateActivityTagsState = useCallback((nextTags: ActivityTagItem[]) => {
    setItem((prev) => (prev ? { ...prev, tags: nextTags } : prev));
  }, []);

  const openAddImageModal = (stayId: number) => {
    setSelectedStayId(stayId);
    setShowImageModal(true);
  };

  const openPlaceModal = (stay?: EditingStayTarget) => {
    setEditingStay(stay || null);
    setShowPlaceModal(true);
  };

  return {
    id,
    itemType,
    item,
    loading,
    errorMessage,
    fetchItemDetail,
    fetchingElevation,
    elevationError,
    fetchElevationProfile,
    fetchingWeather,
    weatherError,
    fetchWeather,
    updateActivityTagsState,
    showImageModal,
    setShowImageModal,
    selectedStayId,
    openAddImageModal,
    viewingImage,
    setViewingImage,
    showPlaceModal,
    setShowPlaceModal,
    editingStay,
    openPlaceModal,
    showCategoryModal,
    setShowCategoryModal,
    showBikeModal,
    setShowBikeModal,
    showSpots,
    setShowSpots,
    isGrayscale,
    setIsGrayscale,
    selectedElevationPoint,
    setSelectedElevationPoint,
  };
};
