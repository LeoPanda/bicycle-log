import React, { useEffect, useState } from 'react';
import { Link, NavLink } from 'react-router-dom';
import { BarChart2, Compass, Folder, Home, Menu, Settings } from 'lucide-react';
import { api } from '../services/api';
import { HamburgerMenu } from './HamburgerMenu';
import { NearbyPlacesModal } from './NearbyPlacesModal';

interface HeaderProps {
  theme: 'light' | 'dark' | 'system';
  setTheme: (mode: 'light' | 'dark' | 'system') => void;
}

const NAV_ITEMS = [
  { to: '/', label: 'ダッシュボード', icon: Home, end: true },
  { to: '/analytics', label: '可視化 / 分析', icon: BarChart2, end: false },
  { to: '/items', label: 'データ一覧', icon: Folder, end: false },
  { to: '/master', label: 'マスタ管理', icon: Settings, end: false },
] as const;

export const Header: React.FC<HeaderProps> = ({ theme, setTheme }) => {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [isNearbyOpen, setIsNearbyOpen] = useState(false);
  const [version, setVersion] = useState<string>(
    import.meta.env.VITE_APP_VERSION || '2.3.0'
  );

  useEffect(() => {
    let mounted = true;
    api
      .getSystemVersion()
      .then((res) => {
        if (mounted && res && res.version) {
          setVersion(res.version);
        }
      })
      .catch((err) => {
        console.warn('Failed to fetch system version:', err);
      });
    return () => {
      mounted = false;
    };
  }, []);

  return (
    <header className="sticky top-0 z-40 bg-white/90 dark:bg-slate-800/90 backdrop-blur-md border-b border-slate-200 dark:border-slate-700">
      <div className="max-w-[1800px] mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
        <Link to="/" className="flex items-center gap-2 group shrink-0">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-blue-600 to-indigo-500 flex items-center justify-center text-white font-bold text-lg shadow-md group-hover:scale-105 transition">
            🚴
          </div>
          <span className="text-xl font-black bg-gradient-to-r from-blue-600 via-indigo-600 to-slate-900 dark:to-slate-100 bg-clip-text text-transparent tracking-tight">
            bicycle-log
          </span>
          <span className="px-2 py-0.5 text-[11px] font-bold rounded-full bg-blue-100 dark:bg-blue-900/60 text-blue-800 dark:text-blue-200 border border-blue-200 dark:border-blue-800 tracking-wide font-mono">
            v{version}
          </span>
        </Link>

        <nav
          aria-label="メインナビゲーション"
          className="hidden md:flex items-center gap-1"
        >
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `min-h-[44px] flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-semibold transition-colors ${
                  isActive
                    ? 'bg-sky-50 dark:bg-sky-900/40 text-sky-700 dark:text-sky-300'
                    : 'text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/60'
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setIsNearbyOpen(true)}
            title="Nearby Places"
            aria-label="現在地周辺の過去スポットを探す"
            className="min-h-[44px] px-3 py-2 rounded-lg text-xs font-semibold text-sky-700 dark:text-sky-300 bg-sky-50 dark:bg-sky-900/30 hover:bg-sky-100 dark:hover:bg-sky-900/50 border border-sky-200 dark:border-sky-800 flex items-center gap-1.5 transition"
          >
            <Compass className="w-4 h-4 shrink-0" aria-hidden="true" />
            <span className="hidden sm:inline">現在地周辺</span>
          </button>

          <button
            type="button"
            onClick={() => setIsMenuOpen(true)}
            title="Menu"
            aria-label="メニューを開く"
            aria-expanded={isMenuOpen}
            className="min-w-[44px] min-h-[44px] flex items-center justify-center rounded-lg text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 transition"
          >
            <Menu className="w-6 h-6" aria-hidden="true" />
          </button>
        </div>
      </div>

      <HamburgerMenu
        isOpen={isMenuOpen}
        onClose={() => setIsMenuOpen(false)}
        theme={theme}
        setTheme={setTheme}
      />

      <NearbyPlacesModal
        isOpen={isNearbyOpen}
        onClose={() => setIsNearbyOpen(false)}
      />
    </header>
  );
};
