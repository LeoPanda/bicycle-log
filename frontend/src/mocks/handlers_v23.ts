import { http, HttpResponse } from 'msw';
import type { components } from '../types/api.generated';
import { exclusionZoneHandlers, MOCK_EXCLUSION_ZONES } from './handlers_exclusion_zones';

export { MOCK_EXCLUSION_ZONES };

type Schemas = components['schemas'];

const sampleElevationPoints: Schemas['ElevationPoint'][] = [
  { d: 0, a: 120, g: 1.2 },
  { d: 2.5, a: 210, g: 4.5 },
  { d: 5.0, a: 380, g: 7.8 },
  { d: 7.5, a: 620, g: 11.2 },
  { d: 10.0, a: 520, g: -4.0 },
];

export const handlersV23 = [
  http.get('/api/auth/me', () => {
    const body: Schemas['AuthMeResponse'] = {
      user_id: 'local-dev-user',
      email: 'rider@example.com',
      auth_mode: 'local_bypass',
    };
    return HttpResponse.json(body);
  }),

  http.get('/api/system/version', () => HttpResponse.json({ version: '2.3.0' })),

  http.get('/api/search', ({ request }) => {
    const q = new URL(request.url).searchParams.get('q')?.toLowerCase() ?? '';
    const body: Schemas['SearchResponse'] = {
      places: q
        ? [
            {
              id: 'place_mock_01',
              name: '奥多摩湖展望台',
              category_name: '公園',
              category_icon: 'trees',
              address: '東京都西多摩郡奥多摩町原',
              visit_count: 5,
            },
          ]
        : [],
      routes: q
        ? [{ id: 1, name: '定番ルート #1', activity_count: 5 }]
        : [],
    };
    return HttpResponse.json(body);
  }),

  http.post('/api/strava/sync', async ({ request }) => {
    const reqBody = (await request.json().catch(() => ({}))) as Partial<Schemas['StravaSyncRequest']>;
    if (reqBody.dry_run) {
      const dryRunRes: Schemas['StravaSyncDryRunResponse'] = {
        dry_run: true,
        estimated_new_activities: reqBody.mode === 'all' ? 42 : 4,
        estimated_strava_requests: reqBody.mode === 'all' ? 86 : 9,
        estimated_meteo_requests: reqBody.mode === 'all' ? 42 : 4,
      };
      return HttpResponse.json(dryRunRes, { status: 200 });
    }
    const queuedRes: Schemas['StravaSyncQueuedResponse'] = {
      job_id: 'mock-sync-job-001',
      status: 'queued',
    };
    return HttpResponse.json(queuedRes, { status: 202 });
  }),

  http.get('/api/strava/sync/:jobId', ({ params }) => {
    const jobRes: Schemas['SyncJobResponse'] = {
      id: String(params.jobId),
      status: 'completed',
      total_items: 4,
      processed_items: 4,
      new_count: 2,
      detected_stops: 3,
      created_places: 1,
      current_activity_name: null,
      error_message: null,
      started_at: '2026-12-17T09:00:00+09:00',
      finished_at: '2026-12-17T09:00:08+09:00',
      created_at: '2026-12-17T09:00:00+09:00',
    };
    return HttpResponse.json(jobRes);
  }),

  http.post('/api/strava/backfill-enrichment', async ({ request }) => {
    const reqBody = (await request.json().catch(() => ({}))) as Partial<Schemas['BackfillEnrichmentRequest']>;
    const res: Schemas['BackfillEnrichmentResponse'] = {
      dry_run: Boolean(reqBody.dry_run),
      target_count: 8,
      processed_count: reqBody.dry_run ? 0 : 8,
      elevation_updated: reqBody.dry_run ? 0 : 6,
      weather_updated: reqBody.dry_run ? 0 : 7,
      no_data_marked: 1,
      failed_count: 0,
      skipped_count: 2,
    };
    return HttpResponse.json(res);
  }),

  http.post('/api/strava/backfill-endpoints', async ({ request }) => {
    const reqBody = (await request.json().catch(() => ({}))) as Partial<Schemas['BackfillEndpointsRequest']>;
    const res: Schemas['BackfillEndpointsResponse'] = {
      status: 'success',
      dry_run: Boolean(reqBody.dry_run),
      processed_activities: reqBody.dry_run ? 5 : 5,
      created_endpoint_logs: reqBody.dry_run ? 0 : 10,
    };
    return HttpResponse.json(res);
  }),

  http.get('/api/strava/oauth/authorize', () => {
    const res: Schemas['OAuthAuthorizeResponse'] = {
      authorize_url: 'https://www.strava.com/oauth/authorize?client_id=mock&response_type=code&state=mock',
    };
    return HttpResponse.json(res);
  }),

  http.get('/api/strava/oauth/status', () => {
    const res: Schemas['OAuthStatusResponse'] = {
      configured: true,
      has_client_credentials: true,
      source: 'oauth_tokens',
      expires_at: '2026-12-17T15:00:00+09:00',
      updated_at: '2026-12-17T09:00:00+09:00',
    };
    return HttpResponse.json(res);
  }),

  http.post('/api/activities/:activityId/elevation-profile/fetch', ({ params }) => {
    const res: Schemas['ElevationProfileResponse'] = {
      activity_id: Number(params.activityId),
      status: 'ok',
      points: sampleElevationPoints,
      min_elevation_m: 120,
      max_elevation_m: 620,
      max_grade_pct: 11.2,
      point_count: sampleElevationPoints.length,
      fetched_at: '2026-12-17T09:10:00+09:00',
    };
    return HttpResponse.json(res);
  }),

  http.post('/api/activities/:activityId/weather/fetch', ({ params }) => {
    const res: Schemas['ActivityWeatherResponse'] = {
      activity_id: Number(params.activityId),
      status: 'ok',
      latitude: 35.7905,
      longitude: 139.0512,
      weather_code: 1,
      weather_label: '晴れ',
      temp_max_c: 18.4,
      temp_min_c: 9.2,
      humidity_max_pct: 72,
      humidity_min_pct: 44,
      wind_speed_max_ms: 4.5,
      wind_direction_max_deg: 270,
      wind_speed_min_ms: 1.2,
      wind_direction_min_deg: 250,
      provider: 'open-meteo',
      fetched_at: '2026-12-17T09:10:00+09:00',
    };
    return HttpResponse.json(res);
  }),

  http.put('/api/activities/:activityId/tags', async ({ request }) => {
    const body = (await request.json().catch(() => ({ tag_ids: [] }))) as { tag_ids?: number[] };
    const tagMap: Record<number, string> = { 1: 'ヒルクライム', 2: 'ロングライド', 3: 'ポタリング' };
    const res: Schemas['ActivityTagItem'][] = (body.tag_ids ?? []).map((id) => ({
      id,
      name: tagMap[id] ?? `タグ#${id}`,
      created_at: '2026-08-01T00:00:00+09:00',
    }));
    return HttpResponse.json(res);
  }),

  http.get('/api/places/search-nearby', () => {
    const res: Schemas['NearbyPlaceItem'][] = [
      {
        id: 'place_mock_01',
        name: '奥多摩湖展望台',
        address: '東京都西多摩郡奥多摩町原',
        latitude: 35.7905,
        longitude: 139.0512,
        category_name: '公園',
        source: 'local_db',
        distance_m: 320,
      },
    ];
    return HttpResponse.json(res);
  }),

  http.post('/api/places/apply-exclusion-radius', async ({ request }) => {
    const reqBody = (await request.json().catch(() => ({}))) as Partial<Schemas['ApplyExclusionRadiusRequest']>;
    const res: Schemas['ApplyExclusionRadiusResponse'] = {
      dry_run: Boolean(reqBody.dry_run),
      radius_meters: reqBody.radius_meters ?? 600,
      matched_anchors: ['自宅', '瑞江ルミエール'],
      updated_count: 3,
      skipped_locked_count: 1,
      preview_places: reqBody.dry_run
        ? [
            {
              id: 'place_home_nearby',
              name: '近隣コンビニ',
              distance_m: 240,
              exclude_from_analytics: false,
              exclusion_locked: false,
            },
          ]
        : [],
    };
    return HttpResponse.json(res);
  }),

  http.post('/api/routes/detect', async ({ request }) => {
    const reqBody = (await request.json().catch(() => ({}))) as Partial<Schemas['RouteDetectRequest']>;
    const res: Schemas['RouteDetectResponse'] = {
      status: 'success',
      dry_run: Boolean(reqBody.dry_run),
      detected_routes: 2,
      grouped_activities: 8,
      deleted_orphans: 0,
    };
    return HttpResponse.json(res);
  }),

  ...exclusionZoneHandlers,
];
