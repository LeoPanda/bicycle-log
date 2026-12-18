import { http, HttpResponse } from 'msw';
import type { components } from '../types/api.generated';

type Schemas = components['schemas'];

export const MOCK_EXCLUSION_ZONES: Schemas['ExclusionZoneResponse'][] = [
  {
    id: 1,
    name: '自宅',
    latitude: 34.8482,
    longitude: 135.6174,
    radius_meters: 600,
    anchor_place_id: 'place_anchor_home',
    stay_log_count: 566,
    created_at: '2026-08-01T00:00:00+09:00',
    updated_at: '2026-12-17T09:00:00+09:00',
  },
  {
    id: 2,
    name: '瑞江ルミエール',
    latitude: 35.6938,
    longitude: 139.8981,
    radius_meters: 600,
    anchor_place_id: 'place_anchor_mizue',
    stay_log_count: 97,
    created_at: '2026-08-01T00:00:00+09:00',
    updated_at: '2026-12-17T09:00:00+09:00',
  },
];

let zonesState: Schemas['ExclusionZoneResponse'][] = [...MOCK_EXCLUSION_ZONES];
let nextZoneId = 3;

export const exclusionZoneHandlers = [
  http.get('/api/exclusion-zones', () => HttpResponse.json(zonesState)),

  http.post('/api/exclusion-zones', async ({ request }) => {
    const body = (await request.json().catch(() => ({}))) as Partial<Schemas['ExclusionZoneCreate']>;
    const name = (body.name ?? '').trim();
    const radius = Number(body.radius_meters ?? 600);
    if (!name || Number.isNaN(radius) || radius < 50 || radius > 5000) {
      return HttpResponse.json({ detail: '入力内容（拠点名または半径）が不正です' }, { status: 422 });
    }
    if (zonesState.some((z) => z.name === name)) {
      return HttpResponse.json({ detail: `拠点名「${name}」は既に登録されています` }, { status: 409 });
    }
    const now = new Date().toISOString();
    const created: Schemas['ExclusionZoneResponse'] = {
      id: nextZoneId++,
      name,
      latitude: Number(body.latitude ?? 35.6812),
      longitude: Number(body.longitude ?? 139.7671),
      radius_meters: radius,
      anchor_place_id: `place_anchor_${nextZoneId}`,
      stay_log_count: 0,
      created_at: now,
      updated_at: now,
    };
    zonesState = [...zonesState, created];
    return HttpResponse.json(created, { status: 201 });
  }),

  http.put('/api/exclusion-zones/:zoneId', async ({ params, request }) => {
    const zoneId = Number(params.zoneId);
    const idx = zonesState.findIndex((z) => z.id === zoneId);
    if (idx === -1) {
      return HttpResponse.json({ detail: '指定された除外拠点が見つかりません' }, { status: 404 });
    }
    const body = (await request.json().catch(() => ({}))) as Partial<Schemas['ExclusionZoneUpdate']>;
    const current = zonesState[idx];
    const nextName = (body.name ?? current.name).trim();
    const nextRadius = Number(body.radius_meters ?? current.radius_meters);
    if (!nextName || Number.isNaN(nextRadius) || nextRadius < 50 || nextRadius > 5000) {
      return HttpResponse.json({ detail: '入力内容（拠点名または半径）が不正です' }, { status: 422 });
    }
    if (zonesState.some((z) => z.id !== zoneId && z.name === nextName)) {
      return HttpResponse.json({ detail: `拠点名「${nextName}」は既に登録されています` }, { status: 409 });
    }
    const updated: Schemas['ExclusionZoneResponse'] = {
      ...current,
      name: nextName,
      latitude: body.latitude ?? current.latitude,
      longitude: body.longitude ?? current.longitude,
      radius_meters: nextRadius,
      updated_at: new Date().toISOString(),
    };
    zonesState = zonesState.map((z) => (z.id === zoneId ? updated : z));
    return HttpResponse.json(updated);
  }),

  http.delete('/api/exclusion-zones/:zoneId', ({ params }) => {
    const zoneId = Number(params.zoneId);
    const exists = zonesState.some((z) => z.id === zoneId);
    if (!exists) {
      return HttpResponse.json({ detail: '指定された除外拠点が見つかりません' }, { status: 404 });
    }
    zonesState = zonesState.filter((z) => z.id !== zoneId);
    const res: Schemas['ExclusionZoneDeleteResponse'] = {
      status: 'deleted',
      id: zoneId,
      anchor_place_deleted: true,
    };
    return HttpResponse.json(res);
  }),

  http.post('/api/exclusion-zones/apply', async ({ request }) => {
    const body = (await request.json().catch(() => ({}))) as Partial<Schemas['ApplyExclusionZonesRequest']>;
    const dryRun = Boolean(body.dry_run);
    const deleteMerged = body.delete_merged_places ?? true;
    const primaryZone = zonesState[0];
    const previewItems: Schemas['ExclusionZoneApplyPreviewItem'][] = primaryZone
      ? [
          {
            place_id: 'place_nearby_01',
            place_name: '西之川原一丁目 地蔵尊',
            stay_log_count: 14,
            distance_m: 185,
            target_zone_id: primaryZone.id,
            target_zone_name: primaryZone.name,
            will_delete: deleteMerged,
          },
          {
            place_id: 'place_nearby_02',
            place_name: '近隣コンビニ',
            stay_log_count: 5,
            distance_m: 310,
            target_zone_id: primaryZone.id,
            target_zone_name: primaryZone.name,
            will_delete: deleteMerged,
          },
        ]
      : [];

    const res: Schemas['ApplyExclusionZonesResponse'] = {
      dry_run: dryRun,
      zone_count: zonesState.length,
      target_place_count: previewItems.length,
      reassigned_stay_logs_count: previewItems.reduce((sum, item) => sum + item.stay_log_count, 0),
      migrated_place_tags_count: previewItems.length > 0 ? 1 : 0,
      deleted_places_count: deleteMerged ? previewItems.length : 0,
      skipped_locked_count: body.overwrite_manual ? 0 : 1,
      preview_items: dryRun ? previewItems : [],
    };
    return HttpResponse.json(res);
  }),
];
