import type { components } from '../types/api.generated';
import { request } from './apiClient';

type Schemas = components['schemas'];

export type StravaSyncResult = Schemas['StravaSyncDryRunResponse'] | Schemas['StravaSyncQueuedResponse'];

export function isStravaSyncDryRun(res: StravaSyncResult): res is Schemas['StravaSyncDryRunResponse'] {
  return 'dry_run' in res && res.dry_run === true;
}

export const apiV23 = {
  getAuthMe: () => request<Schemas['AuthMeResponse']>('/auth/me'),

  getHealth: (deep = false) =>
    request<{ status: string; db?: string; project: string; version: string }>(
      `/health${deep ? '?deep=true' : ''}`
    ),

  triggerStravaSync: (payload: Partial<Schemas['StravaSyncRequest']> = {}) => {
    const body: Schemas['StravaSyncRequest'] = {
      mode: payload.mode ?? 'latest',
      days: payload.days ?? null,
      after_date: payload.after_date ?? null,
      before_date: payload.before_date ?? null,
      max_activities: payload.max_activities ?? 30,
      skip_existing: payload.skip_existing ?? true,
      detect_stops: payload.detect_stops ?? true,
      detect_endpoints: payload.detect_endpoints ?? true,
      fetch_elevation: payload.fetch_elevation ?? true,
      fetch_weather: payload.fetch_weather ?? true,
      match_routes: payload.match_routes ?? true,
      dry_run: payload.dry_run ?? false,
    };
    return request<StravaSyncResult>('/strava/sync', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  },

  getStravaSyncStatus: (jobId: string) =>
    request<Schemas['SyncJobResponse']>(`/strava/sync/${encodeURIComponent(jobId)}`),

  backfillEnrichment: (payload: Partial<Schemas['BackfillEnrichmentRequest']> = {}) => {
    const body: Schemas['BackfillEnrichmentRequest'] = {
      targets: payload.targets ?? ['elevation', 'weather'],
      limit: payload.limit ?? 25,
      after_date: payload.after_date ?? null,
      before_date: payload.before_date ?? null,
      order: payload.order ?? 'newest_first',
      only_missing: payload.only_missing ?? true,
      skip_no_gps: payload.skip_no_gps ?? true,
      retry_failed: payload.retry_failed ?? false,
      dry_run: payload.dry_run ?? false,
    };
    return request<Schemas['BackfillEnrichmentResponse']>('/strava/backfill-enrichment', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  },

  getStravaOAuthAuthorizeUrl: () =>
    request<Schemas['OAuthAuthorizeResponse']>('/strava/oauth/authorize?response_mode=json'),

  getStravaOAuthStatus: () =>
    request<Schemas['OAuthStatusResponse']>('/strava/oauth/status'),

  getActivityDetail: (activityId: number) =>
    request<Schemas['ActivityDetailResponse']>(`/activities/${activityId}`),

  fetchActivityElevationProfile: (activityId: number, force = false) =>
    request<Schemas['ElevationProfileResponse']>(
      `/activities/${activityId}/elevation-profile/fetch${force ? '?force=true' : ''}`,
      { method: 'POST' }
    ),

  fetchActivityWeather: (activityId: number, force = false) =>
    request<Schemas['ActivityWeatherResponse']>(
      `/activities/${activityId}/weather/fetch${force ? '?force=true' : ''}`,
      { method: 'POST' }
    ),

  updateActivityTags: (activityId: number, tagIds: number[]) =>
    request<Schemas['ActivityTagItem'][]>(`/activities/${activityId}/tags`, {
      method: 'PUT',
      body: JSON.stringify({ tag_ids: tagIds }),
    }),

  searchNearbyPlaces: (
    lat: number,
    lng: number,
    radius = 2000,
    query?: string,
    limit = 20
  ) => {
    const params = new URLSearchParams({
      lat: String(lat),
      lng: String(lng),
      radius: String(radius),
      limit: String(limit),
      ...(query ? { q: query } : {}),
    });
    return request<Schemas['NearbyPlaceItem'][]>(`/places/search-nearby?${params.toString()}`);
  },

  applyExclusionRadius: (payload: Partial<Schemas['ApplyExclusionRadiusRequest']> = {}) => {
    const body: Schemas['ApplyExclusionRadiusRequest'] = {
      overwrite_manual: payload.overwrite_manual ?? false,
      radius_meters: payload.radius_meters ?? 600,
      dry_run: payload.dry_run ?? false,
    };
    return request<Schemas['ApplyExclusionRadiusResponse']>('/places/apply-exclusion-radius', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  },

  getRouteDetail: (routeId: number) =>
    request<Schemas['RouteDetailResponse']>(`/routes/${routeId}`),

  detectRoutesV23: (payload: Partial<Schemas['RouteDetectRequest']> = {}) => {
    const body: Schemas['RouteDetectRequest'] = {
      scope: payload.scope ?? 'incremental',
      preserve_custom_names: payload.preserve_custom_names ?? true,
      preserve_manual_links: payload.preserve_manual_links ?? true,
      delete_orphans: payload.delete_orphans ?? false,
      dry_run: payload.dry_run ?? false,
    };
    return request<Schemas['RouteDetectResponse']>('/routes/detect', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  },

  listPlaces: (perPage = 100) =>
    request<Schemas['PlaceListResponse']>(`/places?page=1&per_page=${perPage}`),
};

export const exclusionZonesApi = {
  list: () => request<Schemas['ExclusionZoneResponse'][]>('/exclusion-zones'),

  create: (payload: Schemas['ExclusionZoneCreate']) =>
    request<Schemas['ExclusionZoneResponse']>('/exclusion-zones', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  update: (zoneId: number, payload: Schemas['ExclusionZoneUpdate']) =>
    request<Schemas['ExclusionZoneResponse']>(`/exclusion-zones/${zoneId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  remove: (zoneId: number) =>
    request<Schemas['ExclusionZoneDeleteResponse']>(`/exclusion-zones/${zoneId}`, {
      method: 'DELETE',
    }),

  apply: (payload: Partial<Schemas['ApplyExclusionZonesRequest']> = {}) => {
    const body: Schemas['ApplyExclusionZonesRequest'] = {
      dry_run: payload.dry_run ?? false,
      overwrite_manual: payload.overwrite_manual ?? false,
      delete_merged_places: payload.delete_merged_places ?? true,
    };
    return request<Schemas['ApplyExclusionZonesResponse']>('/exclusion-zones/apply', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  },
};
