import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useToast } from '../contexts/ToastContext';
import { api } from '../services/api';
import type {
  BackfillEnrichmentResponse,
  OAuthStatusResponse,
} from '../types';

export function useSystemMaintenance() {
  const { showToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();

  const [oauthStatus, setOauthStatus] = useState<OAuthStatusResponse | null>(null);
  const [oauthLoading, setOauthLoading] = useState(true);
  const [oauthError, setOauthError] = useState<string | null>(null);
  const [authorizing, setAuthorizing] = useState(false);

  const [targets, setTargets] = useState<Array<'elevation' | 'weather'>>(['elevation', 'weather']);
  const [limit, setLimit] = useState(25);
  const [afterDate, setAfterDate] = useState('');
  const [beforeDate, setBeforeDate] = useState('');
  const [order, setOrder] = useState<'newest_first' | 'oldest_first'>('newest_first');
  const [onlyMissing, setOnlyMissing] = useState(true);
  const [skipNoGps, setSkipNoGps] = useState(true);
  const [retryFailed, setRetryFailed] = useState(false);
  const [backfillRunning, setBackfillRunning] = useState(false);
  const [backfillConfirm, setBackfillConfirm] = useState<BackfillEnrichmentResponse | null>(null);
  const [backfillResult, setBackfillResult] = useState<BackfillEnrichmentResponse | null>(null);

  const fetchOAuthStatus = useCallback(async () => {
    setOauthLoading(true);
    setOauthError(null);
    try {
      const res = await api.getStravaOAuthStatus();
      setOauthStatus(res);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Strava連携状態の取得に失敗しました';
      setOauthError(msg);
    } finally {
      setOauthLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchOAuthStatus();
  }, [fetchOAuthStatus]);

  useEffect(() => {
    const oauthRes = searchParams.get('strava_oauth');
    if (oauthRes === 'success') {
      showToast('Strava OAuth 再連携が完了しました', 'success');
      const next = new URLSearchParams(searchParams);
      next.delete('strava_oauth');
      setSearchParams(next, { replace: true });
      fetchOAuthStatus();
    } else if (oauthRes === 'error') {
      showToast('Strava OAuth 連携に失敗しました', 'error');
      const next = new URLSearchParams(searchParams);
      next.delete('strava_oauth');
      setSearchParams(next, { replace: true });
    }
  }, [searchParams, setSearchParams, showToast, fetchOAuthStatus]);

  const handleAuthorizeStrava = async () => {
    setAuthorizing(true);
    try {
      const res = await api.getStravaOAuthAuthorizeUrl();
      if (res.authorize_url) {
        window.location.assign(res.authorize_url);
      } else {
        showToast('認可URLを取得できませんでした', 'error');
        setAuthorizing(false);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Strava認可URLの取得に失敗しました';
      showToast(msg, 'error');
      setAuthorizing(false);
    }
  };

  const toggleTarget = (target: 'elevation' | 'weather') => {
    setTargets((prev) =>
      prev.includes(target) ? prev.filter((t) => t !== target) : [...prev, target]
    );
  };

  const buildBackfillPayload = (dryRun: boolean) => ({
    targets,
    limit: Math.max(1, Math.min(50, limit || 25)),
    after_date: afterDate || null,
    before_date: beforeDate || null,
    order,
    only_missing: onlyMissing,
    skip_no_gps: skipNoGps,
    retry_failed: retryFailed,
    dry_run: dryRun,
  });

  const requestBackfillPreview = async () => {
    if (targets.length === 0) {
      showToast('補完対象（高低差・気象）を少なくとも1つ選択してください', 'warning');
      return;
    }
    setBackfillRunning(true);
    try {
      const res = await api.backfillEnrichment(buildBackfillPayload(true));
      setBackfillConfirm(res);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '補完対象の事前見積りに失敗しました';
      showToast(msg, 'error');
    } finally {
      setBackfillRunning(false);
    }
  };

  const confirmBackfillRun = async () => {
    setBackfillRunning(true);
    try {
      const res = await api.backfillEnrichment(buildBackfillPayload(false));
      setBackfillConfirm(null);
      setBackfillResult(res);
      showToast(
        `過去データ一括補完が完了しました（処理: ${res.processed_count}件 / 高度: ${res.elevation_updated}件 / 気象: ${res.weather_updated}件）`,
        'success'
      );
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '過去データ一括補完に失敗しました';
      showToast(msg, 'error');
    } finally {
      setBackfillRunning(false);
    }
  };

  return {
    oauthStatus,
    oauthLoading,
    oauthError,
    authorizing,
    fetchOAuthStatus,
    handleAuthorizeStrava,
    targets,
    toggleTarget,
    limit,
    setLimit,
    afterDate,
    setAfterDate,
    beforeDate,
    setBeforeDate,
    order,
    setOrder,
    onlyMissing,
    setOnlyMissing,
    skipNoGps,
    setSkipNoGps,
    retryFailed,
    setRetryFailed,
    backfillRunning,
    backfillConfirm,
    setBackfillConfirm,
    backfillResult,
    requestBackfillPreview,
    confirmBackfillRun,
  };
}
