import React, { useCallback, useEffect, useState } from 'react';
import { Check, Loader2, Plus, Tag as TagIcon, X } from 'lucide-react';
import { Link } from 'react-router-dom';
import { api } from '../../services/api';
import { useToast } from '../../contexts/ToastContext';
import type { ActivityTagItem, Tag } from '../../types';
import { ErrorBanner } from '../ErrorBanner';

interface TagSelectorSectionProps {
  activityId: number;
  tags: ActivityTagItem[];
  onTagsUpdated?: (nextTags: ActivityTagItem[]) => void;
}

export const TagSelectorSection: React.FC<TagSelectorSectionProps> = ({
  activityId,
  tags,
  onTagsUpdated,
}) => {
  const { showToast } = useToast();
  const [masterTags, setMasterTags] = useState<Tag[]>([]);
  const [loadingTags, setLoadingTags] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [isOpen, setIsOpen] = useState(false);
  const [saving, setSaving] = useState(false);

  const loadMasterTags = useCallback(async () => {
    setLoadingTags(true);
    setLoadError(null);
    try {
      const res = await api.get<Tag[]>('/tags');
      setMasterTags(res);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'タグ一覧の取得に失敗しました';
      setLoadError(msg);
    } finally {
      setLoadingTags(false);
    }
  }, []);

  useEffect(() => {
    loadMasterTags();
  }, [loadMasterTags]);

  const selectedIds = new Set(tags.map((t) => t.id));

  const applyTagIds = async (nextIds: number[], optimisticList: ActivityTagItem[]) => {
    const prevTags = tags;
    setSaving(true);
    onTagsUpdated?.(optimisticList);
    try {
      const updated = await api.updateActivityTags(activityId, nextIds);
      onTagsUpdated?.(updated);
      showToast('タグを更新しました', 'success');
    } catch (err: unknown) {
      onTagsUpdated?.(prevTags);
      const msg = err instanceof Error ? err.message : '通信エラー';
      showToast(`タグの更新に失敗しました: ${msg}`, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleToggleTag = (tag: Tag) => {
    if (saving) return;
    if (selectedIds.has(tag.id)) {
      const next = tags.filter((t) => t.id !== tag.id);
      applyTagIds(
        next.map((t) => t.id),
        next
      );
    } else {
      const next: ActivityTagItem[] = [
        ...tags,
        { id: tag.id, name: tag.name, created_at: tag.created_at },
      ];
      applyTagIds(
        next.map((t) => t.id),
        next
      );
    }
  };

  const handleRemoveTag = (tagId: number) => {
    if (saving) return;
    const next = tags.filter((t) => t.id !== tagId);
    applyTagIds(
      next.map((t) => t.id),
      next
    );
  };

  return (
    <section
      aria-label="アクティビティタグ"
      className="bg-white dark:bg-slate-800 rounded-2xl border border-slate-200 dark:border-slate-700 p-4 sm:p-5 shadow-sm space-y-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 text-sm font-bold text-slate-900 dark:text-slate-50 mr-1">
            <TagIcon className="w-4 h-4 text-sky-600 dark:text-sky-400" aria-hidden="true" />
            <span>タグ</span>
          </span>

          {tags.length === 0 ? (
            <span className="text-xs text-slate-500 dark:text-slate-400">未設定</span>
          ) : (
            tags.map((tag) => (
              <span
                key={tag.id}
                className="inline-flex items-center gap-1.5 pl-3 pr-1.5 py-1 rounded-full text-xs font-semibold bg-sky-100 dark:bg-sky-900/50 text-sky-900 dark:text-sky-100 border border-sky-200 dark:border-sky-700"
              >
                <span>{tag.name}</span>
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => handleRemoveTag(tag.id)}
                  aria-label={`${tag.name} を解除`}
                  className="w-6 h-6 rounded-full inline-flex items-center justify-center hover:bg-sky-200 dark:hover:bg-sky-800 transition disabled:opacity-50"
                >
                  <X className="w-3.5 h-3.5" aria-hidden="true" />
                </button>
              </span>
            ))
          )}
        </div>

        <button
          type="button"
          onClick={() => setIsOpen((v) => !v)}
          aria-expanded={isOpen}
          className="min-h-[44px] inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 text-xs font-semibold text-slate-900 dark:text-slate-50 hover:bg-slate-100 dark:hover:bg-slate-700 transition"
        >
          {saving ? (
            <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
          ) : (
            <Plus className="w-4 h-4" aria-hidden="true" />
          )}
          <span>{isOpen ? 'タグ選択を閉じる' : 'タグを編集'}</span>
        </button>
      </div>

      {isOpen && (
        <div className="pt-3 border-t border-slate-100 dark:border-slate-700 space-y-3">
          {loadError ? (
            <ErrorBanner
              title="タグ一覧の取得に失敗しました"
              message={loadError}
              onRetry={loadMasterTags}
            />
          ) : loadingTags ? (
            <div className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 py-2">
              <Loader2 className="w-4 h-4 animate-spin text-sky-600 dark:text-sky-400" aria-hidden="true" />
              <span>タグマスタを読み込み中...</span>
            </div>
          ) : masterTags.length === 0 ? (
            <div className="text-xs text-slate-600 dark:text-slate-300 flex flex-wrap items-center gap-2">
              <span>登録済みのタグがありません。</span>
              <Link
                to="/master?tab=tags"
                className="font-semibold text-sky-600 dark:text-sky-400 hover:underline"
              >
                マスタ管理でタグを作成
              </Link>
            </div>
          ) : (
            <div className="flex flex-wrap gap-2" role="group" aria-label="タグを選択">
              {masterTags.map((tag) => {
                const active = selectedIds.has(tag.id);
                return (
                  <button
                    key={tag.id}
                    type="button"
                    disabled={saving}
                    aria-pressed={active}
                    onClick={() => handleToggleTag(tag)}
                    className={`min-h-[44px] inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border text-xs font-semibold transition disabled:opacity-50 ${
                      active
                        ? 'border-sky-500 bg-sky-50 dark:bg-sky-950/60 text-sky-900 dark:text-sky-100 ring-1 ring-sky-500'
                        : 'border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 text-slate-800 dark:text-slate-200 hover:border-sky-400'
                    }`}
                  >
                    {active && <Check className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" aria-hidden="true" />}
                    <span>{tag.name}</span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}
    </section>
  );
};
