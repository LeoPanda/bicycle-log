import { useCallback, useEffect, useState } from 'react';
import { apiV23 } from '../services/api_v23';
import type { ExclusionZoneCreate, ExclusionZoneResponse, PlaceListItem } from '../types';

export type ZoneFieldKey = 'name' | 'latitude' | 'longitude' | 'radius_meters';
export type ZoneFieldErrors = Partial<Record<ZoneFieldKey, string>>;

export function validateZoneField(key: ZoneFieldKey, value: string): string | undefined {
  const trimmed = value.trim();
  if (key === 'name') {
    if (!trimmed) return '拠点名を入力してください';
    if (trimmed.length > 100) return '拠点名は100文字以内で入力してください';
    return undefined;
  }
  const num = Number(trimmed);
  if (!trimmed || Number.isNaN(num)) return '数値を入力してください';
  if (key === 'latitude' && (num < -90 || num > 90)) return '緯度は -90 〜 90 の範囲で入力してください';
  if (key === 'longitude' && (num < -180 || num > 180)) return '経度は -180 〜 180 の範囲で入力してください';
  if (key === 'radius_meters' && (!Number.isInteger(num) || num < 50 || num > 5000)) {
    return '半径は 50 〜 5000 m の整数で入力してください';
  }
  return undefined;
}

interface UseExclusionZoneFormParams {
  isOpen: boolean;
  editingZone: ExclusionZoneResponse | null;
  baseId: string;
  onSubmit: (payload: ExclusionZoneCreate) => Promise<{ ok: boolean; error?: string }>;
}

export function useExclusionZoneForm({
  isOpen,
  editingZone,
  baseId,
  onSubmit,
}: UseExclusionZoneFormParams) {
  const [name, setName] = useState('');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [radiusMeters, setRadiusMeters] = useState('600');
  const [selectedPlaceId, setSelectedPlaceId] = useState('');
  const [errors, setErrors] = useState<ZoneFieldErrors>({});
  const [submitError, setSubmitError] = useState<string | null>(null);

  const [places, setPlaces] = useState<PlaceListItem[]>([]);
  const [placesLoading, setPlacesLoading] = useState(false);
  const [placesError, setPlacesError] = useState<string | null>(null);

  const loadPlaces = useCallback(async () => {
    setPlacesLoading(true);
    setPlacesError(null);
    try {
      const res = await apiV23.listPlaces(100);
      setPlaces(res.items || []);
    } catch (err: unknown) {
      setPlacesError(err instanceof Error ? err.message : '既存スポット一覧の取得に失敗しました');
    } finally {
      setPlacesLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    setName(editingZone ? editingZone.name : '');
    setLatitude(editingZone ? String(editingZone.latitude) : '');
    setLongitude(editingZone ? String(editingZone.longitude) : '');
    setRadiusMeters(editingZone ? String(editingZone.radius_meters) : '600');
    setSelectedPlaceId('');
    setErrors({});
    setSubmitError(null);
    loadPlaces();
  }, [isOpen, editingZone, loadPlaces]);

  const handlePlaceSelect = (placeId: string) => {
    setSelectedPlaceId(placeId);
    const found = places.find((p) => p.id === placeId);
    if (!found) return;
    setLatitude(String(found.latitude));
    setLongitude(String(found.longitude));
    setErrors((prev) => ({ ...prev, latitude: undefined, longitude: undefined }));
    if (!editingZone && !name.trim()) {
      setName(found.name);
      setErrors((prev) => ({ ...prev, name: undefined }));
    }
  };

  const handleBlur = (key: ZoneFieldKey, value: string) => {
    setErrors((prev) => ({ ...prev, [key]: validateZoneField(key, value) }));
  };

  const clearFieldError = (key: ZoneFieldKey) => {
    if (errors[key]) setErrors((prev) => ({ ...prev, [key]: undefined }));
    if (submitError) setSubmitError(null);
  };

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const values: Record<ZoneFieldKey, string> = { name, latitude, longitude, radius_meters: radiusMeters };
    const nextErrors: ZoneFieldErrors = {};
    (Object.keys(values) as ZoneFieldKey[]).forEach((k) => {
      const msg = validateZoneField(k, values[k]);
      if (msg) nextErrors[k] = msg;
    });
    setErrors(nextErrors);
    const firstInvalid = (['name', 'latitude', 'longitude', 'radius_meters'] as ZoneFieldKey[]).find(
      (k) => nextErrors[k]
    );
    if (firstInvalid) {
      document.getElementById(`${baseId}-${firstInvalid}`)?.focus();
      return;
    }
    const res = await onSubmit({
      name: name.trim(),
      latitude: Number(latitude),
      longitude: Number(longitude),
      radius_meters: Number(radiusMeters),
    });
    if (!res.ok && res.error) setSubmitError(res.error);
  };

  return {
    name, setName,
    latitude, setLatitude,
    longitude, setLongitude,
    radiusMeters, setRadiusMeters,
    selectedPlaceId, handlePlaceSelect,
    errors, submitError,
    handleBlur, clearFieldError, handleSubmit,
    places, placesLoading, placesError, loadPlaces,
  };
}
