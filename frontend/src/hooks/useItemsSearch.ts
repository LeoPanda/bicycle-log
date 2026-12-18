import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useToast } from '../contexts/ToastContext';
import { api } from '../services/api';
import type { Activity, Bike, Place, PlaceCategory, Tag } from '../types';

export function useItemsSearch() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { showToast } = useToast();

  const activeTab: 'activities' | 'places' =
    searchParams.get('tab') === 'places' ? 'places' : 'activities';
  const page = Math.max(1, parseInt(searchParams.get('page') || '1', 10) || 1);
  const sortBy = searchParams.get('sort_by') || 'start_date';
  const sortOrder = searchParams.get('sort_order') || 'desc';
  const search = searchParams.get('q') || '';
  const categoryId = searchParams.get('category_id') || '';
  const bikeId = searchParams.get('bike_id') || '';
  const tagId = searchParams.get('tag_id') || '';

  const [searchInput, setSearchInput] = useState(search);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [places, setPlaces] = useState<Place[]>([]);
  const [categories, setCategories] = useState<PlaceCategory[]>([]);
  const [bikes, setBikes] = useState<Bike[]>([]);
  const [tags, setTags] = useState<Tag[]>([]);

  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    setSearchInput(search);
  }, [search]);

  useEffect(() => {
    Promise.all([
      api.get<PlaceCategory[]>('/place-categories'),
      api.get<Bike[]>('/bikes'),
      api.get<Tag[]>('/tags'),
    ])
      .then(([cats, bks, tgs]) => {
        setCategories(cats);
        setBikes(bks);
        setTags(tgs);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : 'フィルタ選択肢の取得に失敗しました';
        showToast(msg, 'warning');
      });
  }, [showToast]);

  const updateParams = useCallback(
    (newParamsObj: Record<string, string | number | undefined | null>) => {
      const newParams = new URLSearchParams(searchParams);
      Object.entries(newParamsObj).forEach(([key, val]) => {
        if (val === undefined || val === null || val === '') {
          newParams.delete(key);
        } else {
          newParams.set(key, String(val));
        }
      });
      setSearchParams(newParams, { replace: true });
    },
    [searchParams, setSearchParams]
  );

  const fetchData = useCallback(async () => {
    setLoading(true);
    setErrorMessage(null);
    try {
      if (activeTab === 'activities') {
        const query = new URLSearchParams({
          page: String(page),
          per_page: '10',
          sort_by: sortBy,
          sort_order: sortOrder,
          ...(search ? { q: search } : {}),
          ...(bikeId ? { bike_id: bikeId } : {}),
          ...(tagId ? { tag_id: tagId } : {}),
        });
        const res = await api.get<{ items: Activity[]; total_pages: number }>(
          `/activities?${query.toString()}`
        );
        setActivities(res.items || []);
        setTotalPages(Math.max(1, res.total_pages || 1));
      } else {
        const query = new URLSearchParams({
          page: String(page),
          per_page: '10',
          ...(search ? { q: search } : {}),
          ...(categoryId ? { category_id: categoryId } : {}),
        });
        const res = await api.get<{ items: Place[]; total_pages: number }>(
          `/places?${query.toString()}`
        );
        setPlaces(res.items || []);
        setTotalPages(Math.max(1, res.total_pages || 1));
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '一覧データの取得に失敗しました';
      setErrorMessage(msg);
    } finally {
      setLoading(false);
    }
  }, [activeTab, page, sortBy, sortOrder, search, categoryId, bikeId, tagId]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    updateParams({ q: searchInput, page: 1 });
  };

  const handleSort = (colKey: string) => {
    if (sortBy === colKey) {
      const newOrder = sortOrder === 'asc' ? 'desc' : 'asc';
      updateParams({ sort_by: colKey, sort_order: newOrder, page: 1 });
    } else {
      updateParams({ sort_by: colKey, sort_order: 'desc', page: 1 });
    }
  };

  const resetFilters = () => {
    setSearchInput('');
    updateParams({
      q: '',
      bike_id: '',
      tag_id: '',
      category_id: '',
      page: 1,
    });
  };

  return {
    activeTab,
    page,
    sortBy,
    sortOrder,
    search,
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
    refetch: fetchData,
    updateParams,
    handleSearchSubmit,
    handleSort,
    resetFilters,
  };
}
