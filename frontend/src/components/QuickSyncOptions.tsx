import React, { useId } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';
import type { QuickSyncModeOption } from '../hooks/useStravaSync';

interface QuickSyncOptionsProps {
  syncMode: QuickSyncModeOption;
  setSyncMode: (mode: QuickSyncModeOption) => void;
  afterDate: string;
  setAfterDate: (v: string) => void;
  beforeDate: string;
  setBeforeDate: (v: string) => void;
  maxActivities: number;
  setMaxActivities: (v: number) => void;
  skipExisting: boolean;
  setSkipExisting: (v: boolean) => void;
  detectStops: boolean;
  setDetectStops: (v: boolean) => void;
  detectEndpoints: boolean;
  setDetectEndpoints: (v: boolean) => void;
  fetchElevation: boolean;
  setFetchElevation: (v: boolean) => void;
  fetchWeather: boolean;
  setFetchWeather: (v: boolean) => void;
  matchRoutes: boolean;
  setMatchRoutes: (v: boolean) => void;
  showAdvanced: boolean;
  setShowAdvanced: (v: boolean) => void;
  disabled: boolean;
}

const MODE_OPTIONS: Array<{ id: QuickSyncModeOption; label: string; hint: string }> = [
  { id: 'latest', label: '前回同期以降', hint: '最新アクティビティ以降の差分のみ取得（推奨）' },
  { id: 'days7', label: '直近7日', hint: '過去7日間のアクティビティを対象' },
  { id: 'days30', label: '直近30日', hint: '過去30日間のアクティビティを対象' },
  { id: 'range', label: '期間指定', hint: '開始日・終了日を指定して取得' },
  { id: 'all', label: '全期間', hint: '全履歴を対象（実行前に件数見積りを確認）' },
];

export const QuickSyncOptions: React.FC<QuickSyncOptionsProps> = ({
  syncMode,
  setSyncMode,
  afterDate,
  setAfterDate,
  beforeDate,
  setBeforeDate,
  maxActivities,
  setMaxActivities,
  skipExisting,
  setSkipExisting,
  detectStops,
  setDetectStops,
  detectEndpoints,
  setDetectEndpoints,
  fetchElevation,
  setFetchElevation,
  fetchWeather,
  setFetchWeather,
  matchRoutes,
  setMatchRoutes,
  showAdvanced,
  setShowAdvanced,
  disabled,
}) => {
  const afterId = useId();
  const beforeId = useId();
  const maxId = useId();

  const toggles = [
    { label: '滞在検知', checked: detectStops, onChange: setDetectStops },
    { label: '発着点登録', checked: detectEndpoints, onChange: setDetectEndpoints },
    { label: '高低差断面取得', checked: fetchElevation, onChange: setFetchElevation },
    { label: '気象情報取得', checked: fetchWeather, onChange: setFetchWeather },
    { label: '定番ルート照合', checked: matchRoutes, onChange: setMatchRoutes },
  ];

  return (
    <div className="space-y-4">
      <div className="space-y-2" role="radiogroup" aria-label="同期範囲">
        {MODE_OPTIONS.map((opt) => (
          <label
            key={opt.id}
            className={`flex items-start gap-3 p-3 rounded-xl border text-xs cursor-pointer transition ${
              syncMode === opt.id
                ? 'border-orange-500 dark:border-orange-400 bg-orange-50/70 dark:bg-orange-950/30 text-orange-950 dark:text-orange-100'
                : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800/60 text-slate-800 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700/60'
            }`}
          >
            <input
              type="radio"
              name="quickSyncMode"
              value={opt.id}
              checked={syncMode === opt.id}
              disabled={disabled}
              onChange={() => setSyncMode(opt.id)}
              className="mt-0.5 text-orange-600 focus:ring-orange-500"
            />
            <div className="space-y-0.5">
              <span className="font-bold block">{opt.label}</span>
              <span className="text-[11px] text-slate-600 dark:text-slate-400 block">{opt.hint}</span>
            </div>
          </label>
        ))}
      </div>

      {syncMode === 'range' && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-700">
          <div>
            <label htmlFor={afterId} className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
              開始日
            </label>
            <input
              id={afterId}
              type="date"
              value={afterDate}
              disabled={disabled}
              onChange={(e) => setAfterDate(e.target.value)}
              className="w-full min-h-[40px] px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-xs text-slate-900 dark:text-slate-100"
            />
          </div>
          <div>
            <label htmlFor={beforeId} className="block text-xs font-bold text-slate-700 dark:text-slate-300 mb-1">
              終了日
            </label>
            <input
              id={beforeId}
              type="date"
              value={beforeDate}
              disabled={disabled}
              onChange={(e) => setBeforeDate(e.target.value)}
              className="w-full min-h-[40px] px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-xs text-slate-900 dark:text-slate-100"
            />
          </div>
        </div>
      )}

      <div className="border-t border-slate-200 dark:border-slate-700 pt-3">
        <button
          type="button"
          onClick={() => setShowAdvanced(!showAdvanced)}
          aria-expanded={showAdvanced}
          className="w-full min-h-[40px] flex items-center justify-between px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-700/60 text-xs font-bold text-slate-700 dark:text-slate-200 hover:bg-slate-200 dark:hover:bg-slate-700 transition"
        >
          <span>詳細オプション（件数上限・付帯処理）</span>
          {showAdvanced ? (
            <ChevronUp className="w-4 h-4" aria-hidden="true" />
          ) : (
            <ChevronDown className="w-4 h-4" aria-hidden="true" />
          )}
        </button>

        {showAdvanced && (
          <div className="mt-3 p-3 rounded-xl bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-700 space-y-3">
            <div className="flex items-center justify-between gap-3">
              <label htmlFor={maxId} className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                最大取得件数 (1〜200)
              </label>
              <input
                id={maxId}
                type="number"
                min={1}
                max={200}
                value={maxActivities}
                disabled={disabled}
                onChange={(e) => setMaxActivities(parseInt(e.target.value, 10) || 30)}
                className="w-24 min-h-[36px] px-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-xs text-right text-slate-900 dark:text-slate-100"
              />
            </div>

            <label className="flex items-center gap-2 text-xs font-semibold text-slate-700 dark:text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={skipExisting}
                disabled={disabled}
                onChange={(e) => setSkipExisting(e.target.checked)}
                className="rounded text-orange-600 focus:ring-orange-500"
              />
              <span>既存アクティビティをスキップする</span>
            </label>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1 border-t border-slate-200 dark:border-slate-700">
              {toggles.map((item) => (
                <label
                  key={item.label}
                  className="flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300 cursor-pointer"
                >
                  <input
                    type="checkbox"
                    checked={item.checked}
                    disabled={disabled}
                    onChange={(e) => item.onChange(e.target.checked)}
                    className="rounded text-orange-600 focus:ring-orange-500"
                  />
                  <span>{item.label}</span>
                </label>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
