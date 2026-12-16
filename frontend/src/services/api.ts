import type { components } from '../types/api.generated';

const API_BASE = '/api';

type ApiErrorBody = {
  detail?: string;
  log_id?: string;
  error?: {
    message?: string;
    log_id?: string;
  };
};

export interface NearbyPlace {
  id: string;
  name: string;
  address?: string;
  latitude: number;
  longitude: number;
  category_name?: string;
}

export interface OverwritePlaceResponse {
  id?: string;
  [key: string]: unknown;
}

export class ApiError extends Error {
  log_id?: string;
  status?: number;
  constructor(message: string, status?: number, log_id?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.log_id = log_id;
  }
}

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const url = `${API_BASE}${endpoint}`;
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };

  const response = await fetch(url, { ...options, headers });

  if (response.status === 204) {
    return {} as T;
  }

  let data: unknown = {};
  try {
    data = await response.json();
  } catch {
    // Empty or non-JSON body
  }

  if (!response.ok) {
    const errBody = (typeof data === 'object' && data !== null ? data : {}) as ApiErrorBody;
    const errorMsg = errBody.detail || errBody.error?.message || response.statusText || 'An error occurred';
    const logId = errBody.log_id || errBody.error?.log_id;
    throw new ApiError(errorMsg, response.status, logId);
  }

  return data as T;
}

export const api = {
  get: <T>(endpoint: string) => request<T>(endpoint, { method: 'GET' }),
  post: <T>(endpoint: string, body?: unknown) => request<T>(endpoint, { method: 'POST', body: JSON.stringify(body) }),
  put: <T>(endpoint: string, body?: unknown) => request<T>(endpoint, { method: 'PUT', body: JSON.stringify(body) }),
  delete: <T>(endpoint: string) => request<T>(endpoint, { method: 'DELETE' }),
  
  uploadImage: async (stayId: number, formData: FormData): Promise<components['schemas']['StayLogImageResponse']> => {
    const response = await fetch(`${API_BASE}/stay-logs/${stayId}/images`, {
      method: 'POST',
      body: formData,
    });
    const data = (await response.json()) as ApiErrorBody & components['schemas']['StayLogImageResponse'];
    if (!response.ok) {
      throw new ApiError(data?.detail || 'Image upload failed', response.status, data?.log_id);
    }
    return data;
  },

  searchNearbyPlaces: (lat: number, lng: number, radius = 2000, query?: string) => {
    const params = new URLSearchParams({
      lat: String(lat),
      lng: String(lng),
      radius: String(radius),
      ...(query ? { q: query } : {})
    });
    return request<NearbyPlace[]>(`/places/search-nearby?${params.toString()}`);
  },

  updateStayLogPlace: (
    stayId: number,
    placeData: components['schemas']['UpdateStayLogPlaceRequest']
  ) => {
    return request<Record<string, unknown>>(`/stay-logs/${stayId}/place`, {
      method: 'PUT',
      body: JSON.stringify(placeData)
    });
  },

  overwritePlace: (
    placeId: string,
    placeData: components['schemas']['OverwritePlaceRequest']
  ) => {
    return request<OverwritePlaceResponse>(`/places/${encodeURIComponent(placeId)}/overwrite`, {
      method: 'PUT',
      body: JSON.stringify(placeData)
    });
  },

  updateImageComment: (imageId: number, comment: string) => {
    return request<components['schemas']['StayLogImageResponse']>(`/stay-logs/images/${imageId}`, {
      method: 'PUT',
      body: JSON.stringify({ comment })
    });
  },

  getSystemVersion: () => {
    return request<{ version: string }>('/system/version');
  },

  search: (query: string) => {
    return request<components['schemas']['SearchResponse']>(`/search?q=${encodeURIComponent(query)}`);
  },

  backfillEndpoints: (allActivities = true) => {
    return request<{ status: string; processed_activities: number; created_endpoint_logs: number }>(
      `/strava/backfill-endpoints?all_activities=${allActivities}`,
      { method: 'POST' }
    );
  },

  detectRoutes: () => {
    return request<{ status: string; detected_routes: number; grouped_activities: number }>(
      '/routes/detect',
      { method: 'POST' }
    );
  },

  syncStrava: (params?: {
    limit_months?: number;
    all_time?: boolean;
    before_timestamp?: number;
    after?: number;
    before?: number;
  }) => {
    let url = '/strava/sync';
    const query = new URLSearchParams();
    if (params?.limit_months) query.append('limit_months', String(params.limit_months));
    if (params?.all_time) query.append('all_time', 'true');
    if (params?.before_timestamp) query.append('before_timestamp', String(params.before_timestamp));
    if (params?.after) query.append('after', String(params.after));
    if (params?.before) query.append('before', String(params.before));
    const qs = query.toString();
    if (qs) url += `?${qs}`;
    return request<{ synced_activities: number; detected_stops: number; created_places: number }>(
      url,
      { method: 'POST' }
    );
  }
};

