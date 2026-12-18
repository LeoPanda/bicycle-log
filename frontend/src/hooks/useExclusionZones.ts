import { useCallback, useEffect, useState } from 'react';
import { useToast } from '../contexts/ToastContext';
import { ApiError } from '../services/apiClient';
import { exclusionZonesApi } from '../services/api_v23';
import type {
  ApplyExclusionZonesResponse,
  ExclusionZoneCreate,
  ExclusionZoneResponse,
} from '../types';

function formatZoneError(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    if (err.status === 409) {
      return err.message || '同じ名前の除外拠点が既に登録されています。別の名前を指定してください。';
    }
    if (err.status === 422) {
      return err.message || '入力値（座標または半径 50〜5000m）が不正です。';
    }
    return err.message || fallback;
  }
  return err instanceof Error ? err.message : fallback;
}

export function useExclusionZones() {
  const { showToast } = useToast();

  const [zones, setZones] = useState<ExclusionZoneResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingZone, setEditingZone] = useState<ExclusionZoneResponse | null>(null);
  const [saving, setSaving] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<ExclusionZoneResponse | null>(null);
  const [deleting, setDeleting] = useState(false);

  const [overwriteManual, setOverwriteManual] = useState(false);
  const [applying, setApplying] = useState(false);
  const [applyPreview, setApplyPreview] = useState<ApplyExclusionZonesResponse | null>(null);

  const fetchZones = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await exclusionZonesApi.list();
      setZones(data);
    } catch (err: unknown) {
      setError(formatZoneError(err, '除外拠点一覧の取得に失敗しました'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchZones();
  }, [fetchZones]);

  const openCreateModal = () => {
    setEditingZone(null);
    setModalOpen(true);
  };

  const openEditModal = (zone: ExclusionZoneResponse) => {
    setEditingZone(zone);
    setModalOpen(true);
  };

  const closeModal = () => {
    if (!saving) {
      setModalOpen(false);
      setEditingZone(null);
    }
  };

  const saveZone = async (
    payload: ExclusionZoneCreate
  ): Promise<{ ok: boolean; error?: string }> => {
    setSaving(true);
    try {
      if (editingZone) {
        const updated = await exclusionZonesApi.update(editingZone.id, payload);
        showToast(`除外拠点「${updated.name}」を更新しました`, 'success');
      } else {
        const created = await exclusionZonesApi.create(payload);
        showToast(`除外拠点「${created.name}」を登録しました`, 'success');
      }
      setModalOpen(false);
      setEditingZone(null);
      await fetchZones();
      return { ok: true };
    } catch (err: unknown) {
      const msg = formatZoneError(
        err,
        editingZone ? '除外拠点の更新に失敗しました' : '除外拠点の登録に失敗しました'
      );
      showToast(msg, 'error');
      return { ok: false, error: msg };
    } finally {
      setSaving(false);
    }
  };

  const requestDelete = (zone: ExclusionZoneResponse) => {
    setDeleteTarget(zone);
  };

  const cancelDelete = () => {
    if (!deleting) setDeleteTarget(null);
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await exclusionZonesApi.remove(deleteTarget.id);
      showToast(`除外拠点「${deleteTarget.name}」を削除しました`, 'success');
      setDeleteTarget(null);
      await fetchZones();
    } catch (err: unknown) {
      const msg = formatZoneError(err, '除外拠点の削除に失敗しました');
      showToast(msg, 'error');
    } finally {
      setDeleting(false);
    }
  };

  const requestApplyPreview = async () => {
    if (zones.length === 0) {
      showToast('先に除外拠点を1件以上登録してください', 'warning');
      return;
    }
    setApplying(true);
    try {
      const res = await exclusionZonesApi.apply({
        dry_run: true,
        overwrite_manual: overwriteManual,
        delete_merged_places: true,
      });
      setApplyPreview(res);
    } catch (err: unknown) {
      const msg = formatZoneError(err, '一括集約の事前見積りに失敗しました');
      showToast(msg, 'error');
    } finally {
      setApplying(false);
    }
  };

  const cancelApplyPreview = () => {
    if (!applying) setApplyPreview(null);
  };

  const confirmApply = async () => {
    setApplying(true);
    try {
      const res = await exclusionZonesApi.apply({
        dry_run: false,
        overwrite_manual: overwriteManual,
        delete_merged_places: true,
      });
      setApplyPreview(null);
      showToast(
        `一括集約が完了しました（対象スポット: ${res.target_place_count}件 / 滞在ログ付け替え: ${res.reassigned_stay_logs_count}件 / 削除スポット: ${res.deleted_places_count}件）`,
        'success'
      );
      await fetchZones();
    } catch (err: unknown) {
      const msg = formatZoneError(err, '一括集約の実行に失敗しました');
      showToast(msg, 'error');
    } finally {
      setApplying(false);
    }
  };

  return {
    zones,
    loading,
    error,
    fetchZones,
    modalOpen,
    editingZone,
    saving,
    openCreateModal,
    openEditModal,
    closeModal,
    saveZone,
    deleteTarget,
    deleting,
    requestDelete,
    cancelDelete,
    confirmDelete,
    overwriteManual,
    setOverwriteManual,
    applying,
    applyPreview,
    requestApplyPreview,
    cancelApplyPreview,
    confirmApply,
  };
}
