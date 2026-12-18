import React, { useEffect, useId, useRef } from 'react';
import { Check, Loader2, MapPin, Search, ShieldAlert, X } from 'lucide-react';
import { usePlaceEdit } from '../../hooks/usePlaceEdit';
import { ErrorBanner } from '../ErrorBanner';

interface PlaceEditModalProps {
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

export const PlaceEditModal: React.FC<PlaceEditModalProps> = ({
  isOpen,
  onClose,
  onSuccess,
  editingStay,
  item,
  itemType,
}) => {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const pressedOutsideRef = useRef(false);
  const titleId = useId();
  const switchId = useId();

  const {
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
    searchNearby,
    handleToggleExclusion,
    handleSavePlaceChange,
  } = usePlaceEdit({ isOpen, onClose, onSuccess, editingStay, item, itemType });

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (isOpen && !dialog.open) {
      if (typeof dialog.showModal === 'function') dialog.showModal();
      else dialog.setAttribute('open', '');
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

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onPointerDown={(e) => {
        if (dialogRef.current) pressedOutsideRef.current = isOutside(e, dialogRef.current);
      }}
      onPointerUp={(e) => {
        if (dialogRef.current && pressedOutsideRef.current && isOutside(e, dialogRef.current)) onClose();
        pressedOutsideRef.current = false;
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-lg max-h-[90vh] rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 p-6 text-slate-900 dark:text-slate-50 shadow-2xl flex flex-col gap-4"
    >
      <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-700 pb-3">
        <h1 id={titleId} className="text-lg font-bold text-slate-900 dark:text-slate-50 flex items-center gap-2">
          <MapPin className="w-5 h-5 text-sky-600 dark:text-sky-400" aria-hidden="true" />
          <span>地点（スポット）の編集</span>
        </h1>
        <button type="button" onClick={onClose} aria-label="閉じる" className="min-w-[44px] min-h-[44px] flex items-center justify-center rounded-lg text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-50">
          <X className="w-5 h-5" aria-hidden="true" />
        </button>
      </div>

      {itemType === 'place' && !editingStay && (
        <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 p-3.5 flex items-center justify-between gap-4">
          <label htmlFor={switchId} className="flex items-start gap-2.5 cursor-pointer flex-1">
            <ShieldAlert className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
            <div>
              <div className="text-sm font-bold text-slate-900 dark:text-slate-50">分析から除外（自宅/周辺等）</div>
              <div className="text-xs text-slate-600 dark:text-slate-300">ONにするとランキング・統計・ヒートマップから除外されます</div>
            </div>
          </label>
          <div className="relative inline-flex items-center shrink-0">
            <input
              id={switchId}
              type="checkbox"
              role="switch"
              aria-checked={excludeFromAnalytics}
              disabled={savingExclusion}
              checked={excludeFromAnalytics}
              onChange={(e) => handleToggleExclusion(e.target.checked)}
              className="sr-only peer"
            />
            <label
              htmlFor={switchId}
              className="w-12 h-7 rounded-full bg-slate-300 dark:bg-slate-600 peer-checked:bg-sky-600 dark:peer-checked:bg-sky-500 peer-focus-visible:ring-2 peer-focus-visible:ring-sky-500 peer-focus-visible:ring-offset-2 transition-colors cursor-pointer relative after:content-[''] after:absolute after:top-1 after:left-1 after:w-5 after:h-5 after:rounded-full after:bg-white after:transition-transform peer-checked:after:translate-x-5"
            >
              <span className="sr-only">分析から除外</span>
            </label>
          </div>
        </div>
      )}

      <p className="text-xs text-slate-600 dark:text-slate-300">
        滞在地点周辺 2km 以内のスポットを検索して地点情報を上書きできます。
      </p>

      <form onSubmit={(e) => { e.preventDefault(); searchNearby(); }} className="flex gap-2">
        <div className="relative flex-1">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" aria-hidden="true" />
          <input
            type="text"
            placeholder="地点名やキーワードで検索..."
            value={placeSearchQuery}
            onChange={(e) => setPlaceSearchQuery(e.target.value)}
            className="w-full min-h-[44px] pl-9 pr-3 py-2 border border-slate-200 dark:border-slate-700 rounded-xl text-sm bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-50 focus:outline-none focus:ring-2 focus:ring-sky-500"
          />
        </div>
        <button type="submit" className="min-h-[44px] px-4 py-2 bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 rounded-xl text-xs font-semibold transition">
          検索
        </button>
      </form>

      {searchError && <ErrorBanner message={searchError} onRetry={searchNearby} />}

      <div className="flex-1 overflow-y-auto space-y-2 max-h-60 border border-slate-200 dark:border-slate-700 p-2 rounded-xl bg-slate-50 dark:bg-slate-900/50">
        {loadingNearby ? (
          <div className="flex items-center justify-center py-8 text-slate-600 dark:text-slate-300 gap-2 text-xs">
            <Loader2 className="w-5 h-5 animate-spin text-sky-600 dark:text-sky-400" aria-hidden="true" />
            <span>周辺スポットを検索中...</span>
          </div>
        ) : nearbyPlaces.length === 0 ? (
          <div className="text-center py-8 text-slate-600 dark:text-slate-300 text-sm">周辺に該当する地点が見つかりませんでした</div>
        ) : (
          nearbyPlaces.map((place) => {
            const isSelected = selectedPlace?.id === place.id;
            return (
              <button
                key={place.id}
                type="button"
                onClick={() => setSelectedPlace(place)}
                className={`w-full text-left p-3 rounded-xl border transition flex items-start justify-between gap-3 ${
                  isSelected
                    ? 'border-sky-500 bg-sky-50 dark:bg-sky-950/50 ring-1 ring-sky-500'
                    : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 hover:border-sky-400'
                }`}
              >
                <div className="space-y-1 flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-sm text-slate-900 dark:text-slate-50 truncate">{place.name}</span>
                    <span className="px-2 py-0.5 rounded-md text-[10px] font-semibold bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-200 shrink-0">
                      {place.category_name}
                    </span>
                  </div>
                  {place.address && <p className="text-xs text-slate-600 dark:text-slate-300 truncate">{place.address}</p>}
                  <p className="text-[11px] text-sky-700 dark:text-sky-300 font-medium">周辺 {Math.round(place.distance_m)} m</p>
                </div>
                {isSelected && (
                  <div className="w-6 h-6 rounded-full bg-sky-600 text-white flex items-center justify-center shrink-0 mt-1">
                    <Check className="w-4 h-4" aria-hidden="true" />
                  </div>
                )}
              </button>
            );
          })
        )}
      </div>

      <div className="flex justify-end gap-3 pt-2 border-t border-slate-200 dark:border-slate-700">
        <button type="button" onClick={onClose} className="min-h-[44px] px-4 py-2 border border-slate-200 dark:border-slate-700 rounded-xl text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700">
          閉じる
        </button>
        <button
          type="button"
          disabled={!selectedPlace || savingPlace}
          onClick={handleSavePlaceChange}
          className="min-h-[44px] px-5 py-2 bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 rounded-xl text-xs font-semibold transition disabled:opacity-40 flex items-center gap-2"
        >
          {savingPlace && <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />}
          <span>{savingPlace ? '保存中...' : 'この地点に更新する'}</span>
        </button>
      </div>
    </dialog>
  );
};
