import React, { useCallback, useEffect, useId, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Compass, ExternalLink, Loader2, MapPin, Navigation, Search, X } from 'lucide-react';
import { useToast } from '../contexts/ToastContext';
import { api } from '../services/api';
import type { NearbyPlaceItem } from '../types';
import { ErrorBanner } from './ErrorBanner';

interface NearbyPlacesModalProps {
  isOpen: boolean;
  onClose: () => void;
}

const RADIUS_OPTIONS = [
  { value: 500, label: '500 m' },
  { value: 1000, label: '1 km' },
  { value: 2000, label: '2 km' },
  { value: 5000, label: '5 km' },
];

export const NearbyPlacesModal: React.FC<NearbyPlacesModalProps> = ({ isOpen, onClose }) => {
  const navigate = useNavigate();
  const { showToast } = useToast();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const pressedOutsideRef = useRef(false);
  const titleId = useId();

  const [coords, setCoords] = useState<{ lat: number; lng: number } | null>(null);
  const [radius, setRadius] = useState(2000);
  const [query, setQuery] = useState('');
  const [places, setPlaces] = useState<NearbyPlaceItem[]>([]);
  const [locating, setLocating] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchNearby = useCallback(async (lat: number, lng: number, targetRadius: number, targetQuery: string) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.searchNearbyPlaces(lat, lng, targetRadius, targetQuery.trim() || undefined, 20);
      setPlaces(res);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : '周辺スポットの検索に失敗しました');
    } finally {
      setLoading(false);
    }
  }, []);

  const locateAndSearch = useCallback(
    (targetRadius = radius, targetQuery = query) => {
      if (!('geolocation' in navigator)) {
        const msg = 'お使いのブラウザは現在地取得（Geolocation）に対応していません。';
        setErrorMsg(msg);
        showToast(msg, 'warning');
        return;
      }
      setLocating(true);
      setErrorMsg(null);
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const next = { lat: pos.coords.latitude, lng: pos.coords.longitude };
          setCoords(next);
          setLocating(false);
          fetchNearby(next.lat, next.lng, targetRadius, targetQuery);
        },
        (geoErr) => {
          setLocating(false);
          const msg =
            geoErr.code === geoErr.PERMISSION_DENIED
              ? '位置情報の利用が許可されていません。ブラウザ設定を確認するか、通常の検索をご利用ください。'
              : '現在地を取得できませんでした。通信環境を確認して再試行してください。';
          setErrorMsg(msg);
          showToast(msg, 'warning');
        },
        { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
      );
    },
    [fetchNearby, query, radius, showToast]
  );

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (isOpen && !dialog.open) {
      if (typeof dialog.showModal === 'function') dialog.showModal();
      else dialog.setAttribute('open', '');
      locateAndSearch();
    } else if (!isOpen && dialog.open) {
      if (typeof dialog.close === 'function') dialog.close();
      else dialog.removeAttribute('open');
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const isOutside = (e: React.PointerEvent<HTMLDialogElement>, el: HTMLDialogElement) => {
    const r = el.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };

  const handleFilterSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (coords) fetchNearby(coords.lat, coords.lng, radius, query);
    else locateAndSearch(radius, query);
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onCancel={(e) => { e.preventDefault(); onClose(); }}
      onPointerDown={(e) => { if (dialogRef.current) pressedOutsideRef.current = isOutside(e, dialogRef.current); }}
      onPointerUp={(e) => {
        if (dialogRef.current && pressedOutsideRef.current && isOutside(e, dialogRef.current)) onClose();
        pressedOutsideRef.current = false;
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 p-6 text-slate-900 dark:text-slate-50 shadow-2xl space-y-4"
    >
      <div className="flex items-center justify-between pb-3 border-b border-slate-200 dark:border-slate-700">
        <h1 id={titleId} className="text-base font-bold text-slate-900 dark:text-slate-50 flex items-center gap-2">
          <Compass className="w-5 h-5 text-sky-600 dark:text-sky-400" aria-hidden="true" />
          <span>現在地周辺の過去スポット</span>
        </h1>
        <button type="button" onClick={onClose} aria-label="閉じる" className="min-w-[36px] min-h-[36px] flex items-center justify-center rounded-lg text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-700">
          <X className="w-5 h-5" aria-hidden="true" />
        </button>
      </div>

      <form onSubmit={handleFilterSubmit} className="flex flex-col sm:flex-row gap-2">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <input type="text" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="キーワード絞り込み（任意）" className="w-full min-h-[42px] pl-9 pr-3 py-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 text-xs text-slate-900 dark:text-slate-100" />
        </div>
        <select
          value={radius}
          onChange={(e) => {
            const nextRadius = Number(e.target.value);
            setRadius(nextRadius);
            if (coords) fetchNearby(coords.lat, coords.lng, nextRadius, query);
          }}
          aria-label="検索半径"
          className="min-h-[42px] px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-slate-900 text-xs font-semibold text-slate-900 dark:text-slate-100"
        >
          {RADIUS_OPTIONS.map((opt) => <option key={opt.value} value={opt.value}>半径 {opt.label}</option>)}
        </select>
        <button type="button" onClick={() => locateAndSearch(radius, query)} disabled={locating || loading} className="min-h-[42px] px-3.5 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 text-xs font-bold inline-flex items-center justify-center gap-1.5 disabled:opacity-50">
          <Navigation className="w-3.5 h-3.5" aria-hidden="true" />
          <span>現在地を再取得</span>
        </button>
      </form>

      {errorMsg && <ErrorBanner title="周辺スポット検索エラー" message={errorMsg} onRetry={() => locateAndSearch(radius, query)} />}

      {locating || loading ? (
        <div className="flex flex-col items-center justify-center py-12 gap-2 text-xs text-slate-600 dark:text-slate-300">
          <Loader2 className="w-6 h-6 animate-spin text-sky-600 dark:text-sky-400" aria-hidden="true" />
          <span>{locating ? '現在地を取得しています...' : '周辺スポットを検索中...'}</span>
        </div>
      ) : places.length === 0 ? (
        <div className="py-10 text-center text-xs text-slate-600 dark:text-slate-300">
          指定範囲内に該当するスポットが見つかりませんでした。半径を広げて再検索してください。
        </div>
      ) : (
        <ul className="divide-y divide-slate-200 dark:divide-slate-700 rounded-xl border border-slate-200 dark:border-slate-700 overflow-hidden">
          {places.map((p) => {
            const distText = p.distance_m >= 1000 ? `${(p.distance_m / 1000).toFixed(1)} km` : `${Math.round(p.distance_m)} m`;
            return (
              <li key={`${p.source}-${p.id}`} className="p-3.5 bg-white dark:bg-slate-800/80 hover:bg-slate-50 dark:hover:bg-slate-700/40 flex items-center justify-between gap-3">
                <div className="min-w-0 space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <MapPin className="w-4 h-4 text-sky-600 dark:text-sky-400 shrink-0" aria-hidden="true" />
                    <span className="font-bold text-sm text-slate-900 dark:text-slate-50 truncate">{p.name}</span>
                    <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-200">{p.category_name}</span>
                  </div>
                  <p className="text-xs text-slate-600 dark:text-slate-400 truncate">{p.address || '住所情報なし'}</p>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <span className="font-mono text-xs font-bold text-sky-700 dark:text-sky-300">{distText}</span>
                  {p.source === 'local_db' ? (
                    <button type="button" onClick={() => { onClose(); navigate(`/items/${encodeURIComponent(p.id)}?type=place`); }} className="min-h-[36px] px-3 py-1.5 rounded-lg bg-sky-50 dark:bg-sky-900/40 text-sky-700 dark:text-sky-200 hover:bg-sky-100 dark:hover:bg-sky-800/60 text-xs font-bold">
                      詳細
                    </button>
                  ) : (
                    <a href={`https://www.google.com/maps/search/?api=1&query=${p.latitude},${p.longitude}`} target="_blank" rel="noreferrer" className="min-h-[36px] px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-600 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 text-xs font-semibold inline-flex items-center gap-1">
                      <span>地図</span>
                      <ExternalLink className="w-3 h-3" aria-hidden="true" />
                    </a>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </dialog>
  );
};
