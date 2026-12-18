import React, { useEffect, useId, useRef } from 'react';
import { Loader2, MapPin, RefreshCw, X } from 'lucide-react';
import { useExclusionZoneForm } from '../../hooks/useExclusionZoneForm';
import type { ExclusionZoneCreate, ExclusionZoneResponse } from '../../types';

interface ExclusionZoneModalProps {
  isOpen: boolean;
  editingZone: ExclusionZoneResponse | null;
  saving: boolean;
  onClose: () => void;
  onSubmit: (payload: ExclusionZoneCreate) => Promise<{ ok: boolean; error?: string }>;
}

export const ExclusionZoneModal: React.FC<ExclusionZoneModalProps> = ({
  isOpen,
  editingZone,
  saving,
  onClose,
  onSubmit,
}) => {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const pressedOutsideRef = useRef(false);
  const titleId = useId();
  const baseId = useId();
  const f = useExclusionZoneForm({ isOpen, editingZone, baseId, onSubmit });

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

  const isOutside = (e: React.PointerEvent<HTMLDialogElement>, el: HTMLDialogElement) => {
    const r = el.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };

  const inputClass = (hasErr: boolean) =>
    `w-full min-h-[44px] px-3 py-2 rounded-xl border text-sm bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-50 focus-visible:outline-none focus-visible:ring-2 ${
      hasErr
        ? 'border-red-500 dark:border-red-400 focus-visible:ring-red-500'
        : 'border-slate-300 dark:border-slate-600 focus-visible:ring-sky-500'
    }`;

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        if (!saving) onClose();
      }}
      onPointerDown={(e) => {
        if (dialogRef.current) pressedOutsideRef.current = isOutside(e, dialogRef.current);
      }}
      onPointerUp={(e) => {
        if (!saving && dialogRef.current && pressedOutsideRef.current && isOutside(e, dialogRef.current)) onClose();
        pressedOutsideRef.current = false;
      }}
      className="m-auto w-[calc(100%-2rem)] max-w-lg rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 p-0 text-slate-900 dark:text-slate-50 shadow-2xl"
    >
      <form onSubmit={f.handleSubmit} noValidate className="p-6 space-y-4">
        <div className="flex items-center justify-between gap-3 border-b border-slate-200 dark:border-slate-700 pb-3">
          <h1 id={titleId} className="text-base font-bold text-slate-900 dark:text-slate-50 flex items-center gap-2">
            <MapPin className="w-4 h-4 text-amber-600 dark:text-amber-400" aria-hidden="true" />
            <span>{editingZone ? '除外拠点を編集' : '除外拠点を追加'}</span>
          </h1>
          <button
            type="button"
            disabled={saving}
            onClick={onClose}
            aria-label="閉じる"
            className="min-h-[40px] min-w-[40px] inline-flex items-center justify-center rounded-lg text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100 hover:bg-slate-100 dark:hover:bg-slate-700"
          >
            <X className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>

        {f.submitError && (
          <div role="alert" className="p-3 rounded-xl bg-red-50 dark:bg-red-950/60 border border-red-300 dark:border-red-800 text-xs font-medium text-red-800 dark:text-red-200">
            {f.submitError}
          </div>
        )}

        <div className="space-y-1.5">
          <label htmlFor={`${baseId}-name`} className="block text-xs font-bold text-slate-700 dark:text-slate-200">
            拠点名 <span className="text-red-600 dark:text-red-400" aria-hidden="true">*</span>
          </label>
          <input
            id={`${baseId}-name`}
            name="name"
            type="text"
            required
            autoFocus
            maxLength={100}
            value={f.name}
            onChange={(e) => { f.setName(e.target.value); f.clearFieldError('name'); }}
            onBlur={() => f.handleBlur('name', f.name)}
            aria-invalid={Boolean(f.errors.name)}
            aria-describedby={f.errors.name ? `${baseId}-name-err` : undefined}
            placeholder="例: 自宅、職場"
            className={inputClass(Boolean(f.errors.name))}
          />
          {f.errors.name && <p id={`${baseId}-name-err`} className="text-xs text-red-600 dark:text-red-400">{f.errors.name}</p>}
        </div>

        <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor={`${baseId}-place`} className="block text-xs font-bold text-slate-700 dark:text-slate-200">
              既存スポットから座標を引用（任意）
            </label>
            {f.placesError && (
              <button type="button" onClick={f.loadPlaces} className="text-xs font-semibold text-sky-600 dark:text-sky-400 inline-flex items-center gap-1 hover:underline">
                <RefreshCw className="w-3 h-3" aria-hidden="true" /> 再取得
              </button>
            )}
          </div>
          <select
            id={`${baseId}-place`}
            name="source_place"
            value={f.selectedPlaceId}
            disabled={f.placesLoading}
            onChange={(e) => f.handlePlaceSelect(e.target.value)}
            aria-describedby={`${baseId}-place-hint`}
            className={inputClass(false)}
          >
            <option value="">{f.placesLoading ? 'スポット一覧を読み込み中...' : '-- スポットを選択して緯度・経度を入力 --'}</option>
            {f.places.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.latitude.toFixed(4)}, {p.longitude.toFixed(4)})
              </option>
            ))}
          </select>
          <p id={`${baseId}-place-hint`} className="text-[11px] text-slate-500 dark:text-slate-400">
            {f.placesError ? <span className="text-red-600 dark:text-red-400">{f.placesError}（座標は直接入力できます）</span> : '選択すると下の緯度・経度が自動入力されます。数値の微調整も可能です。'}
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <label htmlFor={`${baseId}-latitude`} className="block text-xs font-bold text-slate-700 dark:text-slate-200">
              緯度 <span className="text-red-600 dark:text-red-400" aria-hidden="true">*</span>
            </label>
            <input
              id={`${baseId}-latitude`}
              name="latitude"
              type="number"
              step="any"
              required
              value={f.latitude}
              onChange={(e) => { f.setLatitude(e.target.value); f.clearFieldError('latitude'); }}
              onBlur={() => f.handleBlur('latitude', f.latitude)}
              aria-invalid={Boolean(f.errors.latitude)}
              aria-describedby={f.errors.latitude ? `${baseId}-lat-err` : undefined}
              placeholder="35.6812"
              className={`${inputClass(Boolean(f.errors.latitude))} font-mono`}
            />
            {f.errors.latitude && <p id={`${baseId}-lat-err`} className="text-xs text-red-600 dark:text-red-400">{f.errors.latitude}</p>}
          </div>

          <div className="space-y-1.5">
            <label htmlFor={`${baseId}-longitude`} className="block text-xs font-bold text-slate-700 dark:text-slate-200">
              経度 <span className="text-red-600 dark:text-red-400" aria-hidden="true">*</span>
            </label>
            <input
              id={`${baseId}-longitude`}
              name="longitude"
              type="number"
              step="any"
              required
              value={f.longitude}
              onChange={(e) => { f.setLongitude(e.target.value); f.clearFieldError('longitude'); }}
              onBlur={() => f.handleBlur('longitude', f.longitude)}
              aria-invalid={Boolean(f.errors.longitude)}
              aria-describedby={f.errors.longitude ? `${baseId}-lng-err` : undefined}
              placeholder="139.7671"
              className={`${inputClass(Boolean(f.errors.longitude))} font-mono`}
            />
            {f.errors.longitude && <p id={`${baseId}-lng-err`} className="text-xs text-red-600 dark:text-red-400">{f.errors.longitude}</p>}
          </div>
        </div>

        <div className="space-y-1.5">
          <label htmlFor={`${baseId}-radius_meters`} className="block text-xs font-bold text-slate-700 dark:text-slate-200">
            除外半径 (m) <span className="text-red-600 dark:text-red-400" aria-hidden="true">*</span>
          </label>
          <input
            id={`${baseId}-radius_meters`}
            name="radius_meters"
            type="number"
            min={50}
            max={5000}
            step={1}
            required
            value={f.radiusMeters}
            onChange={(e) => { f.setRadiusMeters(e.target.value); f.clearFieldError('radius_meters'); }}
            onBlur={() => f.handleBlur('radius_meters', f.radiusMeters)}
            aria-invalid={Boolean(f.errors.radius_meters)}
            aria-describedby={`${baseId}-rad-hint${f.errors.radius_meters ? ` ${baseId}-rad-err` : ''}`}
            className={`${inputClass(Boolean(f.errors.radius_meters))} font-mono`}
          />
          <p id={`${baseId}-rad-hint`} className="text-[11px] text-slate-500 dark:text-slate-400">
            指定範囲: 50 〜 5,000 m（既定値: 600 m）
          </p>
          {f.errors.radius_meters && <p id={`${baseId}-rad-err`} className="text-xs text-red-600 dark:text-red-400">{f.errors.radius_meters}</p>}
        </div>

        <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 pt-2 border-t border-slate-200 dark:border-slate-700">
          <button
            type="button"
            disabled={saving}
            onClick={onClose}
            className="min-h-[44px] px-4 py-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm font-semibold text-slate-800 dark:text-slate-100 hover:bg-slate-100 dark:hover:bg-slate-600 disabled:opacity-50"
          >
            キャンセル
          </button>
          <button
            type="submit"
            disabled={saving}
            className="min-h-[44px] px-5 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 text-sm font-bold inline-flex items-center justify-center gap-2 disabled:opacity-60"
          >
            {saving && <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />}
            <span>{editingZone ? '更新する' : '登録する'}</span>
          </button>
        </div>
      </form>
    </dialog>
  );
};
