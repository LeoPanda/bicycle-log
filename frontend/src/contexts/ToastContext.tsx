import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';

export type ToastType = 'success' | 'error' | 'warning' | 'info';

interface ToastItem {
  id: string;
  message: string;
  type: ToastType;
}

interface ToastContextValue {
  showToast: (message: string, type?: ToastType) => void;
  dismissToast: (id: string) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

const AUTO_DISMISS_MS = 4500;

const TOAST_STYLES: Record<ToastType, string> = {
  success:
    'bg-emerald-50 dark:bg-emerald-950 text-emerald-900 dark:text-emerald-100 border-emerald-300 dark:border-emerald-700',
  error:
    'bg-red-50 dark:bg-red-950 text-red-900 dark:text-red-100 border-red-300 dark:border-red-700',
  warning:
    'bg-amber-50 dark:bg-amber-950 text-amber-900 dark:text-amber-100 border-amber-300 dark:border-amber-700',
  info:
    'bg-sky-50 dark:bg-sky-950 text-sky-900 dark:text-sky-100 border-sky-300 dark:border-sky-700',
};

function ToastIcon({ type }: { type: ToastType }) {
  const cls = 'w-5 h-5 shrink-0';
  switch (type) {
    case 'success':
      return <CheckCircle2 className={`${cls} text-emerald-700 dark:text-emerald-300`} aria-hidden="true" />;
    case 'error':
      return <AlertCircle className={`${cls} text-red-700 dark:text-red-300`} aria-hidden="true" />;
    case 'warning':
      return <AlertTriangle className={`${cls} text-amber-700 dark:text-amber-300`} aria-hidden="true" />;
    default:
      return <Info className={`${cls} text-sky-700 dark:text-sky-300`} aria-hidden="true" />;
  }
}

interface ToastCardProps {
  toast: ToastItem;
  onDismiss: (id: string) => void;
}

const ToastCard: React.FC<ToastCardProps> = ({ toast, onDismiss }) => {
  const timerRef = useRef<number | null>(null);
  const pausedRef = useRef(false);

  const startTimer = useCallback(() => {
    if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => {
      if (!pausedRef.current) onDismiss(toast.id);
    }, AUTO_DISMISS_MS);
  }, [onDismiss, toast.id]);

  useEffect(() => {
    startTimer();
    return () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, [startTimer]);

  const pauseTimer = () => {
    pausedRef.current = true;
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  };

  const resumeTimer = () => {
    pausedRef.current = false;
    startTimer();
  };

  return (
    <div
      role={toast.type === 'error' ? 'alert' : 'status'}
      onMouseEnter={pauseTimer}
      onMouseLeave={resumeTimer}
      onFocus={pauseTimer}
      onBlur={resumeTimer}
      className={`pointer-events-auto flex items-start gap-3 rounded-xl border px-4 py-3 shadow-lg transition-opacity duration-200 motion-reduce:transition-none ${TOAST_STYLES[toast.type]}`}
    >
      <ToastIcon type={toast.type} />
      <p className="flex-1 text-sm font-medium leading-relaxed whitespace-pre-line break-words">
        {toast.message}
      </p>
      <button
        type="button"
        onClick={() => onDismiss(toast.id)}
        aria-label="通知を閉じる"
        className="min-w-[36px] min-h-[36px] -my-1 -mr-1.5 flex items-center justify-center rounded-lg hover:bg-black/10 dark:hover:bg-white/10 transition-colors"
      >
        <X className="w-4 h-4" aria-hidden="true" />
      </button>
    </div>
  );
};

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const seqRef = useRef(0);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback((message: string, type: ToastType = 'info') => {
    seqRef.current += 1;
    const id = `toast-${Date.now()}-${seqRef.current}`;
    setToasts((prev) => [...prev.slice(-4), { id, message, type }]);
  }, []);

  return (
    <ToastContext.Provider value={{ showToast, dismissToast }}>
      {children}
      <div
        role="region"
        aria-label="通知"
        aria-live="polite"
        className="fixed bottom-4 right-4 z-[70] flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0 pointer-events-none"
      >
        {toasts.map((toast) => (
          <ToastCard key={toast.id} toast={toast} onDismiss={dismissToast} />
        ))}
      </div>
    </ToastContext.Provider>
  );
};

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error('useToast must be used within a ToastProvider');
  }
  return ctx;
}
