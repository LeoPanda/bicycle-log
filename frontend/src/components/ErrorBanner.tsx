import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

export interface ErrorBannerProps {
  title?: string;
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}

export const ErrorBanner: React.FC<ErrorBannerProps> = ({
  title = 'データの取得に失敗しました',
  message,
  onRetry,
  retryLabel = '再試行',
  className = '',
}) => {
  return (
    <div
      role="alert"
      className={`rounded-xl border border-red-300 dark:border-red-800 bg-red-50 dark:bg-red-950/90 p-4 text-red-900 dark:text-red-100 shadow-sm ${className}`}
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <AlertTriangle
            className="w-5 h-5 shrink-0 mt-0.5 text-red-700 dark:text-red-300"
            aria-hidden="true"
          />
          <div className="space-y-1">
            <p className="text-sm font-bold text-red-900 dark:text-red-50">{title}</p>
            <p className="text-sm text-red-800 dark:text-red-200 break-words">{message}</p>
          </div>
        </div>

        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="min-h-[44px] shrink-0 inline-flex items-center justify-center gap-2 rounded-lg bg-red-700 hover:bg-red-800 dark:bg-red-600 dark:hover:bg-red-500 px-4 py-2 text-sm font-semibold text-white transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
          >
            <RefreshCw className="w-4 h-4" aria-hidden="true" />
            {retryLabel}
          </button>
        )}
      </div>
    </div>
  );
};
