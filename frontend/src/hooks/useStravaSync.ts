import { useCallback, useEffect, useRef, useState } from 'react';
import { useToast } from '../contexts/ToastContext';
import { api, isStravaSyncDryRun } from '../services/api';
import type { StravaSyncDryRunResponse, StravaSyncRequest, SyncJobResponse } from '../types';

export type QuickSyncModeOption = 'latest' | 'days7' | 'days30' | 'range' | 'all';

export interface DryRunConfirmState {
  request: Partial<StravaSyncRequest>;
  preview: StravaSyncDryRunResponse;
}

const POLL_INTERVAL_MS = 1500;
const getMsg = (err: unknown, fallback: string) => (err instanceof Error && err.message ? err.message : fallback);

export function useStravaSync(onSyncCompleted?: () => void | Promise<void>) {
  const { showToast } = useToast();
  const [showSyncModal, setShowSyncModal] = useState(false);
  const [syncMode, setSyncMode] = useState<QuickSyncModeOption>('latest');
  const [afterDate, setAfterDate] = useState('');
  const [beforeDate, setBeforeDate] = useState('');
  const [maxActivities, setMaxActivities] = useState(30);
  const [skipExisting, setSkipExisting] = useState(true);
  const [detectStops, setDetectStops] = useState(true);
  const [detectEndpoints, setDetectEndpoints] = useState(true);
  const [fetchElevation, setFetchElevation] = useState(true);
  const [fetchWeather, setFetchWeather] = useState(true);
  const [matchRoutes, setMatchRoutes] = useState(true);
  const [showAdvanced, setShowAdvanced] = useState(false);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [jobStatus, setJobStatus] = useState<SyncJobResponse | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [dryRunConfirm, setDryRunConfirm] = useState<DryRunConfirmState | null>(null);
  const onSyncCompletedRef = useRef(onSyncCompleted);
  onSyncCompletedRef.current = onSyncCompleted;

  const isPollingActive =
    activeJobId !== null && (!jobStatus || jobStatus.status === 'queued' || jobStatus.status === 'running');
  const isSyncing = isSubmitting || isPollingActive;

  const openSyncModal = useCallback(() => {
    if (!isSyncing) {
      setJobStatus(null);
      setActiveJobId(null);
      setSyncError(null);
      setDryRunConfirm(null);
    }
    setShowSyncModal(true);
  }, [isSyncing]);

  const closeSyncModal = useCallback(() => setShowSyncModal(false), []);

  useEffect(() => {
    if (!activeJobId) return;
    let cancelled = false;
    let timerId: number | null = null;

    const poll = async () => {
      try {
        const res = await api.getStravaSyncStatus(activeJobId);
        if (cancelled) return;
        setJobStatus(res);

        if (res.status === 'completed') {
          setActiveJobId(null);
          showToast(`Strava同期が完了しました（新規: ${res.new_count}件 / 滞在スポット: ${res.detected_stops}件）`, 'success');
          await onSyncCompletedRef.current?.();
          return;
        }
        if (res.status === 'paused_rate_limit') {
          setActiveJobId(null);
          const msg = res.error_message || 'Strava APIのレート制限により一時停止しました。時間を置いて再実行してください。';
          setSyncError(msg);
          showToast(msg, 'warning');
          await onSyncCompletedRef.current?.();
          return;
        }
        if (res.status === 'failed') {
          setActiveJobId(null);
          const msg = res.error_message || 'Strava同期ジョブが失敗しました。';
          setSyncError(msg);
          showToast(msg, 'error');
          return;
        }
        timerId = window.setTimeout(poll, POLL_INTERVAL_MS);
      } catch (err: unknown) {
        if (cancelled) return;
        const msg = getMsg(err, '同期状態の取得に失敗しました');
        setSyncError(msg);
        setActiveJobId(null);
        showToast(msg, 'error');
      }
    };

    poll();
    return () => {
      cancelled = true;
      if (timerId !== null) window.clearTimeout(timerId);
    };
  }, [activeJobId, showToast]);

  const buildPayload = (): Partial<StravaSyncRequest> => {
    const safeMax = Math.max(1, Math.min(200, Number.isFinite(maxActivities) ? maxActivities : 30));
    const base: Partial<StravaSyncRequest> = {
      max_activities: safeMax,
      skip_existing: skipExisting,
      detect_stops: detectStops,
      detect_endpoints: detectEndpoints,
      fetch_elevation: fetchElevation,
      fetch_weather: fetchWeather,
      match_routes: matchRoutes,
    };
    if (syncMode === 'days7') return { ...base, mode: 'days', days: 7 };
    if (syncMode === 'days30') return { ...base, mode: 'days', days: 30 };
    if (syncMode === 'range') return { ...base, mode: 'range', after_date: afterDate || null, before_date: beforeDate || null };
    if (syncMode === 'all') return { ...base, mode: 'all' };
    return { ...base, mode: 'latest' };
  };

  const executeSync = async (payload: Partial<StravaSyncRequest>) => {
    setIsSubmitting(true);
    setSyncError(null);
    setJobStatus(null);
    try {
      const res = await api.triggerStravaSync({ ...payload, dry_run: false });
      if (!isStravaSyncDryRun(res)) {
        setActiveJobId(res.job_id);
        setJobStatus({
          id: res.job_id,
          status: 'queued',
          total_items: 0,
          processed_items: 0,
          new_count: 0,
          detected_stops: 0,
          created_places: 0,
        });
      }
    } catch (err: unknown) {
      const msg = getMsg(err, 'Strava同期の開始に失敗しました');
      setSyncError(msg);
      showToast(msg, 'error');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleExecuteSync = async () => {
    if (isSyncing) return;
    if (syncMode === 'range' && !afterDate && !beforeDate) {
      setSyncError('期間指定モードでは開始日または終了日を指定してください。');
      return;
    }

    const payload = buildPayload();
    const requiresDryRun = syncMode === 'all' || !skipExisting || (payload.max_activities ?? 30) > 50;
    if (!requiresDryRun) {
      await executeSync(payload);
      return;
    }

    setIsSubmitting(true);
    setSyncError(null);
    try {
      const res = await api.triggerStravaSync({ ...payload, dry_run: true });
      if (isStravaSyncDryRun(res)) setDryRunConfirm({ request: payload, preview: res });
    } catch (err: unknown) {
      const msg = getMsg(err, '事前見積りの取得に失敗しました');
      setSyncError(msg);
      showToast(msg, 'error');
    } finally {
      setIsSubmitting(false);
    }
  };

  return {
    showSyncModal, openSyncModal, closeSyncModal,
    syncMode, setSyncMode, afterDate, setAfterDate, beforeDate, setBeforeDate,
    maxActivities, setMaxActivities, skipExisting, setSkipExisting,
    detectStops, setDetectStops, detectEndpoints, setDetectEndpoints,
    fetchElevation, setFetchElevation, fetchWeather, setFetchWeather,
    matchRoutes, setMatchRoutes, showAdvanced, setShowAdvanced,
    isSyncing, jobStatus, syncError, dryRunConfirm,
    handleExecuteSync,
    confirmDryRunSync: async () => {
      if (!dryRunConfirm || isSyncing) return;
      const req = dryRunConfirm.request;
      setDryRunConfirm(null);
      await executeSync(req);
    },
    cancelDryRunSync: () => { if (!isSyncing) setDryRunConfirm(null); },
    resetToIdle: () => { if (!isSyncing) { setJobStatus(null); setSyncError(null); } },
  };
}
