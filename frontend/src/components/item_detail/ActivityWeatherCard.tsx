import React from 'react';
import {
  Cloud,
  CloudDrizzle,
  CloudFog,
  CloudLightning,
  CloudRain,
  CloudSnow,
  CloudSun,
  Droplets,
  Loader2,
  RefreshCw,
  Sun,
  Thermometer,
  Wind,
} from 'lucide-react';
import type { ActivityWeatherResponse } from '../../types';
import { ErrorBanner } from '../ErrorBanner';

interface ActivityWeatherCardProps {
  weather: ActivityWeatherResponse | null | undefined;
  onFetch?: (force?: boolean) => void;
  isFetching?: boolean;
  errorMessage?: string | null;
}

const COMPASS_16 = [
  '北',
  '北北東',
  '北東',
  '東北東',
  '東',
  '東南東',
  '南東',
  '南南東',
  '南',
  '南南西',
  '南西',
  '西南西',
  '西',
  '西北西',
  '北西',
  '北北西',
] as const;

function formatWindDirection(deg: number | null | undefined): string {
  if (deg === null || deg === undefined || !Number.isFinite(deg)) return '--';
  const normalized = ((deg % 360) + 360) % 360;
  const idx = Math.round(normalized / 22.5) % 16;
  return COMPASS_16[idx];
}

function formatWind(speed: number | null | undefined, deg: number | null | undefined): string {
  if (speed === null || speed === undefined) return '--';
  const dir = formatWindDirection(deg);
  return dir === '--' ? `${speed.toFixed(1)} m/s` : `${speed.toFixed(1)} m/s (${dir})`;
}

function renderWeatherIcon(code: number | null | undefined) {
  const cls = 'w-7 h-7 shrink-0 text-sky-600 dark:text-sky-400';
  if (code === null || code === undefined) return <Cloud className={cls} aria-hidden="true" />;
  if (code === 0 || code === 1) return <Sun className="w-7 h-7 shrink-0 text-amber-500 dark:text-amber-400" aria-hidden="true" />;
  if (code === 2) return <CloudSun className={cls} aria-hidden="true" />;
  if (code === 45 || code === 48) return <CloudFog className={cls} aria-hidden="true" />;
  if (code >= 51 && code <= 57) return <CloudDrizzle className={cls} aria-hidden="true" />;
  if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) return <CloudRain className={cls} aria-hidden="true" />;
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return <CloudSnow className={cls} aria-hidden="true" />;
  if (code >= 95) return <CloudLightning className="w-7 h-7 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden="true" />;
  return <Cloud className={cls} aria-hidden="true" />;
}

export const ActivityWeatherCard: React.FC<ActivityWeatherCardProps> = ({
  weather,
  onFetch,
  isFetching = false,
  errorMessage,
}) => {
  const isOk = weather?.status === 'ok';
  const isNoData = weather?.status === 'no_data';
  const isError = weather?.status === 'error';

  return (
    <section
      aria-label="当日の気象情報"
      className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 p-4 sm:p-6 shadow-sm space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-bold text-slate-900 dark:text-slate-50 flex items-center gap-2">
          <CloudSun className="w-5 h-5 text-sky-600 dark:text-sky-400" aria-hidden="true" />
          <span>当日の気象情報</span>
        </h2>

        {onFetch && isOk && (
          <button
            type="button"
            disabled={isFetching}
            onClick={() => onFetch(true)}
            className="min-h-[44px] inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 text-xs font-semibold text-slate-900 dark:text-slate-50 hover:bg-slate-100 dark:hover:bg-slate-700 transition disabled:opacity-50"
          >
            {isFetching ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> : <RefreshCw className="w-4 h-4" aria-hidden="true" />}
            <span>再取得</span>
          </button>
        )}
      </div>

      {errorMessage && (
        <ErrorBanner
          title="気象情報の取得に失敗しました"
          message={errorMessage}
          onRetry={onFetch ? () => onFetch(true) : undefined}
        />
      )}

      {!weather || isNoData || isError ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <p className="text-sm text-slate-700 dark:text-slate-300">
            {isNoData
              ? '気象データなし（位置情報または該当日の観測データが存在しません）'
              : isError
                ? '気象情報の取得に失敗しました。再取得をお試しください。'
                : '当日の気象情報はまだ取得されていません。'}
          </p>
          {onFetch && !isNoData && (
            <button
              type="button"
              disabled={isFetching}
              onClick={() => onFetch(isError)}
              className="min-h-[44px] shrink-0 inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400 text-white dark:text-slate-950 text-sm font-semibold transition disabled:opacity-50"
            >
              {isFetching ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> : <RefreshCw className="w-4 h-4" aria-hidden="true" />}
              <span>{isError ? '再取得' : '気象情報を取得'}</span>
            </button>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 p-4">
            <div className="flex items-center gap-3">
              {renderWeatherIcon(weather.weather_code)}
              <div>
                <div className="text-xs font-medium text-slate-600 dark:text-slate-300">代表天気</div>
                <div className="text-lg font-bold text-slate-900 dark:text-slate-50">
                  {weather.weather_label || '不明'}
                  {weather.weather_code !== null && weather.weather_code !== undefined && (
                    <span className="ml-2 text-xs font-mono font-semibold text-slate-600 dark:text-slate-300">
                      (WMO {weather.weather_code})
                    </span>
                  )}
                </div>
              </div>
            </div>
            <div className="text-xs text-slate-600 dark:text-slate-300">
              取得元: {weather.provider}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 p-3 space-y-1">
              <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-300">
                <Thermometer className="w-4 h-4 text-rose-600 dark:text-rose-400" aria-hidden="true" />
                <span>最高 / 最低気温</span>
              </div>
              <div className="text-base font-bold text-slate-900 dark:text-slate-50">
                {weather.temp_max_c != null ? `${weather.temp_max_c.toFixed(1)}℃` : '--'}
                <span className="mx-1.5 text-slate-400">/</span>
                {weather.temp_min_c != null ? `${weather.temp_min_c.toFixed(1)}℃` : '--'}
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 p-3 space-y-1">
              <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-300">
                <Droplets className="w-4 h-4 text-sky-600 dark:text-sky-400" aria-hidden="true" />
                <span>最高 / 最低湿度</span>
              </div>
              <div className="text-base font-bold text-slate-900 dark:text-slate-50">
                {weather.humidity_max_pct != null ? `${weather.humidity_max_pct}%` : '--'}
                <span className="mx-1.5 text-slate-400">/</span>
                {weather.humidity_min_pct != null ? `${weather.humidity_min_pct}%` : '--'}
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 p-3 space-y-1">
              <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-300">
                <Wind className="w-4 h-4 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
                <span>最大風速＋風向</span>
              </div>
              <div className="text-base font-bold text-slate-900 dark:text-slate-50">
                {formatWind(weather.wind_speed_max_ms, weather.wind_direction_max_deg)}
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900/60 p-3 space-y-1">
              <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-300">
                <Wind className="w-4 h-4 text-slate-600 dark:text-slate-400" aria-hidden="true" />
                <span>最小風速＋風向</span>
              </div>
              <div className="text-base font-bold text-slate-900 dark:text-slate-50">
                {formatWind(weather.wind_speed_min_ms, weather.wind_direction_min_deg)}
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
};
