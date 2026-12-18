import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { NavLink } from 'react-router-dom';
import { Home, Folder, BarChart2, Settings, X, Sun, Moon, Monitor, LogOut, User } from 'lucide-react';
import { api } from '../services/api';
import { AuthMeResponse } from '../types';
import { useToast } from '../contexts/ToastContext';

interface HamburgerMenuProps {
  isOpen: boolean;
  onClose: () => void;
  theme: 'light' | 'dark' | 'system';
  setTheme: (mode: 'light' | 'dark' | 'system') => void;
}

export const HamburgerMenu: React.FC<HamburgerMenuProps> = ({ isOpen, onClose, theme, setTheme }) => {
  const { showToast } = useToast();
  const [authUser, setAuthUser] = useState<AuthMeResponse | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    api
      .getAuthMe()
      .then((res) => {
        if (mounted) {
          setAuthUser(res);
          setAuthError(null);
        }
      })
      .catch((err: Error) => {
        if (mounted) {
          setAuthError(err.message || 'ユーザー情報の取得に失敗しました');
        }
      });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };

    document.addEventListener('keydown', handleKeyDown);
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    return () => {
      document.removeEventListener('keydown', handleKeyDown);
      document.body.style.overflow = originalOverflow;
    };
  }, [isOpen, onClose]);

  const handleLogout = () => {
    if (authUser?.auth_mode === 'iap') {
      window.location.assign('/_gcp_iap/clear_login_cookie');
      return;
    }
    showToast('ローカルバイパスモードで動作中のためログアウトは不要です', 'info');
    onClose();
  };

  if (!isOpen) return null;

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    `min-h-[44px] flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium transition ${
      isActive
        ? 'bg-sky-50 dark:bg-sky-900/40 text-sky-700 dark:text-sky-300'
        : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/60'
    }`;

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-sm transition-opacity"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="ナビゲーションメニュー"
    >
      <div
        className="w-80 h-full bg-white dark:bg-slate-800 p-6 shadow-2xl flex flex-col justify-between overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div>
          <div className="flex items-center justify-between pb-4 mb-6 border-b border-slate-200 dark:border-slate-700">
            <h2 className="text-xl font-bold bg-gradient-to-r from-blue-600 to-indigo-600 bg-clip-text text-transparent">
              bicycle-log
            </h2>
            <button
              type="button"
              onClick={onClose}
              title="Close"
              aria-label="メニューを閉じる"
              className="min-w-[44px] min-h-[44px] flex items-center justify-center rounded-lg text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-700 transition"
            >
              <X className="w-5 h-5" aria-hidden="true" />
            </button>
          </div>

          <nav className="space-y-2" aria-label="ドロワーナビゲーション">
            <NavLink to="/" end onClick={onClose} className={navLinkClass}>
              <Home className="w-5 h-5" aria-hidden="true" />
              ダッシュボード
            </NavLink>

            <NavLink to="/analytics" onClick={onClose} className={navLinkClass}>
              <BarChart2 className="w-5 h-5" aria-hidden="true" />
              可視化 / 分析
            </NavLink>

            <NavLink to="/items" onClick={onClose} className={navLinkClass}>
              <Folder className="w-5 h-5" aria-hidden="true" />
              データ一覧
            </NavLink>

            <NavLink to="/master" onClick={onClose} className={navLinkClass}>
              <Settings className="w-5 h-5" aria-hidden="true" />
              マスタ管理
            </NavLink>
          </nav>
        </div>

        <div className="pt-6 border-t border-slate-200 dark:border-slate-700 space-y-4">
          <div>
            <span className="text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider block mb-2">
              表示モード設定
            </span>
            <div className="grid grid-cols-3 gap-2 bg-slate-100 dark:bg-slate-900 p-1 rounded-lg">
              {([
                { mode: 'light', label: 'ライト', icon: Sun, title: 'Light mode' },
                { mode: 'dark', label: 'ダーク', icon: Moon, title: 'Dark mode' },
                { mode: 'system', label: 'システム', icon: Monitor, title: 'System default' },
              ] as const).map(({ mode, label, icon: Icon, title }) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setTheme(mode)}
                  title={title}
                  className={`min-h-[40px] flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-md text-xs font-medium transition ${
                    theme === mode
                      ? 'bg-white dark:bg-slate-700 text-slate-900 dark:text-white shadow-sm'
                      : 'text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" aria-hidden="true" />
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex items-center justify-between gap-2 px-3 py-2.5 rounded-lg bg-slate-100 dark:bg-slate-900/70">
            <div className="flex items-center gap-2.5 min-w-0">
              <User className="w-4 h-4 shrink-0 text-slate-600 dark:text-slate-300" aria-hidden="true" />
              <span className="text-xs font-medium text-slate-700 dark:text-slate-200 truncate">
                {authUser ? authUser.email : authError ? '認証情報取得失敗' : '読み込み中...'}
              </span>
            </div>
            {authUser && (
              <span className="shrink-0 rounded px-1.5 py-0.5 text-[10px] font-semibold bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200">
                {authUser.auth_mode === 'iap' ? 'IAP' : 'Local'}
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={handleLogout}
            className="w-full min-h-[44px] flex items-center justify-center gap-2 px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-600 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 transition"
            title="Logout"
          >
            <LogOut className="w-3.5 h-3.5" aria-hidden="true" />
            ログアウト
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
};
