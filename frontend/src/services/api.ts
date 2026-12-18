import type { components } from '../types/api.generated';
import { API_BASE, ApiError, ApiErrorBody, request } from './apiClient';
import { apiV23, isStravaSyncDryRun, StravaSyncResult } from './api_v23';

export { ApiError, isStravaSyncDryRun };
export type { StravaSyncResult };

export type NearbyPlace = components['schemas']['NearbyPlaceItem'];

export interface OverwritePlaceResponse {
  id?: string;
  [key: string]: unknown;
}

export const api = {
  ...apiV23,

  get: <T>(endpoint: string) => request<T>(endpoint, { method: 'GET' }),
  post: <T>(endpoint: string, body?: unknown) =>
    request<T>(endpoint, { method: 'POST', body: JSON.stringify(body) }),
  put: <T>(endpoint: string, body?: unknown) =>
    request<T>(endpoint, { method: 'PUT', body: JSON.stringify(body) }),
  delete: <T>(endpoint: string) => request<T>(endpoint, { method: 'DELETE' }),

  uploadImage: async (
    stayId: number,
    formData: FormData
  ): Promise<components['schemas']['StayLogImageResponse']> => {
    const response = await fetch(`${API_BASE}/stay-logs/${stayId}/images`, {
      method: 'POST',
      body: formData,
    });
    const data = (await response.json()) as ApiErrorBody &
      components['schemas']['StayLogImageResponse'];
    if (!response.ok) {
      throw new ApiError(data?.detail || 'Image upload failed', response.status, data?.log_id);
    }
    return data;
  },

  updateStayLogPlace: (
    stayId: number,
    placeData: components['schemas']['UpdateStayLogPlaceRequest']
  ) =>
    request<Record<string, unknown>>(`/stay-logs/${stayId}/place`, {
      method: 'PUT',
      body: JSON.stringify(placeData),
    }),

  overwritePlace: (
    placeId: string,
    placeData: components['schemas']['OverwritePlaceRequest']
  ) =>
    request<OverwritePlaceResponse>(`/places/${encodeURIComponent(placeId)}/overwrite`, {
      method: 'PUT',
      body: JSON.stringify(placeData),
    }),

  updateImageComment: (imageId: number, comment: string) =>
    request<components['schemas']['StayLogImageResponse']>(`/stay-logs/images/${imageId}`, {
      method: 'PUT',
      body: JSON.stringify({ comment }),
    }),

  getSystemVersion: () => request<{ version: string }>('/system/version'),

  search: (query: string) =>
    request<components['schemas']['SearchResponse']>(`/search?q=${encodeURIComponent(query)}`),

  backfillEndpoints: (
    payloadOrAll: Partial<components['schemas']['BackfillEndpointsRequest']> | boolean = true
  ) => {
    const payload: components['schemas']['BackfillEndpointsRequest'] =
      typeof payloadOrAll === 'boolean'
        ? {
            only_missing: payloadOrAll,
            after_date: null,
            before_date: null,
            limit: 50,
            force_update: false,
            dry_run: false,
          }
        : {
            only_missing: payloadOrAll.only_missing ?? true,
            after_date: payloadOrAll.after_date ?? null,
            before_date: payloadOrAll.before_date ?? null,
            limit: payloadOrAll.limit ?? 50,
            force_update: payloadOrAll.force_update ?? false,
            dry_run: payloadOrAll.dry_run ?? false,
          };
    return request<components['schemas']['BackfillEndpointsResponse']>(
      '/strava/backfill-endpoints',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  },

  detectRoutes: (payload: Partial<components['schemas']['RouteDetectRequest']> = {}) =>
    apiV23.detectRoutesV23(payload),

  /** @deprecated Legacy signature kept for pre-4B callers; prefer triggerStravaSync */
  syncStrava: (params?: {
    limit_months?: number;
    all_time?: boolean;
    before_timestamp?: number;
    after?: number;
    before?: number;
  }) => {
    const mode = params?.all_time ? 'all' : params?.limit_months ? 'days' : 'latest';
    const days = params?.limit_months ? params.limit_months * 30 : null;
    return apiV23
      .triggerStravaSync({ mode, days, dry_run: false })
      .then(() => ({ synced_activities: 0, detected_stops: 0, created_places: 0 }));
  },
};
