import type { components } from './api.generated';

export type AuthMeResponse = components['schemas']['AuthMeResponse'];
export type ElevationPoint = components['schemas']['ElevationPoint'];
export type ElevationProfileResponse = components['schemas']['ElevationProfileResponse'];
export type ActivityWeatherResponse = components['schemas']['ActivityWeatherResponse'];
export type ActivityTagItem = components['schemas']['ActivityTagItem'];
export type ActivityDetailResponse = components['schemas']['ActivityDetailResponse'];
export type RouteWeatherSummary = components['schemas']['RouteWeatherSummary'];
export type RouteDetailResponse = components['schemas']['RouteDetailResponse'];
export type StravaSyncRequest = components['schemas']['StravaSyncRequest'];
export type StravaSyncQueuedResponse = components['schemas']['StravaSyncQueuedResponse'];
export type StravaSyncDryRunResponse = components['schemas']['StravaSyncDryRunResponse'];
export type SyncJobResponse = components['schemas']['SyncJobResponse'];
export type BackfillEnrichmentRequest = components['schemas']['BackfillEnrichmentRequest'];
export type BackfillEnrichmentResponse = components['schemas']['BackfillEnrichmentResponse'];
export type BackfillEndpointsRequest = components['schemas']['BackfillEndpointsRequest'];
export type BackfillEndpointsResponse = components['schemas']['BackfillEndpointsResponse'];
export type OAuthAuthorizeResponse = components['schemas']['OAuthAuthorizeResponse'];
export type OAuthStatusResponse = components['schemas']['OAuthStatusResponse'];
export type ApplyExclusionRadiusRequest = components['schemas']['ApplyExclusionRadiusRequest'];
export type ApplyExclusionRadiusResponse = components['schemas']['ApplyExclusionRadiusResponse'];
export type ExclusionPreviewPlace = components['schemas']['ExclusionPreviewPlace'];
export type ExclusionZoneResponse = components['schemas']['ExclusionZoneResponse'];
export type ExclusionZoneCreate = components['schemas']['ExclusionZoneCreate'];
export type ExclusionZoneUpdate = components['schemas']['ExclusionZoneUpdate'];
export type ExclusionZoneDeleteResponse = components['schemas']['ExclusionZoneDeleteResponse'];
export type ApplyExclusionZonesRequest = components['schemas']['ApplyExclusionZonesRequest'];
export type ApplyExclusionZonesResponse = components['schemas']['ApplyExclusionZonesResponse'];
export type ExclusionZoneApplyPreviewItem = components['schemas']['ExclusionZoneApplyPreviewItem'];
export type PlaceListItem = components['schemas']['PlaceListItem'];
export type PlaceListResponse = components['schemas']['PlaceListResponse'];
export type RouteDetectRequest = components['schemas']['RouteDetectRequest'];
export type RouteDetectResponse = components['schemas']['RouteDetectResponse'];
export type NearbyPlaceItem = components['schemas']['NearbyPlaceItem'];
export type HeatmapResponse = components['schemas']['HeatmapResponse'];

export interface Bike {
  id: number;
  bike_code: string;
  name: string;
  brand?: string;
  model?: string;
  registered_at?: string;
  notes?: string;
  created_at: string;
  updated_at: string;
}

export interface PlaceCategory {
  id: number;
  name: string;
  description?: string;
  icon?: string;
  sort_order?: number;
  created_at: string;
  updated_at: string;
}

export interface Place {
  id: string;
  name: string;
  category_id?: number;
  category_name?: string;
  category_icon?: string;
  address?: string;
  latitude: number;
  longitude: number;
  comment?: string;
  visit_count?: number;
  exclude_from_analytics?: boolean;
  exclusion_locked?: boolean;
  created_at: string;
  updated_at: string;
}

export interface RouteMaster {
  id: number;
  name: string;
  summary_polyline?: string;
  activity_count: number;
  representative_elevation_profile?: ElevationProfileResponse | null;
  activities?: Array<{
    id: number;
    name: string;
    start_date: string;
    distance_km: number;
    moving_time?: number;
    total_elevation_gain?: number;
    summary_polyline?: string;
    strava_url?: string;
    weather?: RouteWeatherSummary | null;
  }>;
  created_at: string;
  updated_at: string;
}

export interface Activity {
  id: number;
  name: string;
  bike_id?: number;
  bike_name?: string;
  route_id?: number;
  start_date: string;
  distance: number;
  moving_time?: number;
  elapsed_time?: number;
  total_elevation_gain: number;
  calories?: number;
  summary_polyline?: string;
  stay_count?: number;
  tags?: ActivityTagItem[];
  elevation_profile?: ElevationProfileResponse | null;
  weather?: ActivityWeatherResponse | null;
  created_at: string;
  updated_at: string;
}

export interface StayLogImage {
  id: number;
  stay_log_id: number;
  image_url: string;
  comment?: string;
  display_order: number;
  created_at: string;
}

export interface StayLog {
  id: number;
  activity_id: number;
  place_id: string;
  place_name?: string;
  place_address?: string;
  category_name?: string;
  category_icon?: string;
  activity_name?: string;
  activity_start_date?: string;
  arrived_at: string;
  left_at: string;
  stay_duration_seconds: number;
  stay_latitude: number;
  stay_longitude: number;
  stay_type?: 'stop' | 'start' | 'end' | string;
  notes?: string;
  images?: StayLogImage[];
  place?: Place;
  created_at: string;
}

export interface Tag {
  id: number;
  name: string;
  created_at: string;
}

export interface DashboardSummary {
  summary: {
    total_distance_km: number;
    total_elevation_gain_m: number;
    total_ride_count: number;
    total_stay_spots: number;
  };
  recent_activities: Array<{
    id: number;
    name: string;
    start_date: string;
    bike_name: string;
    distance_km: number;
    elevation_gain: number;
  }>;
  ranking: Array<{
    place_id: string;
    place_name: string;
    category_name: string;
    visit_count: number;
    last_visited_at: string;
  }>;
  route_ranking?: Array<{
    route_id: number;
    name: string;
    activity_count: number;
  }>;
}

export interface AnalyticsMetric {
  period: string;
  distance_km: number;
  elevation_m: number;
  moving_hours: number;
  ride_count: number;
  calories_kcal: number;
}

export interface SearchPlaceResult {
  id: string;
  name: string;
  category_name?: string | null;
  category_icon?: string | null;
  address?: string | null;
  visit_count: number;
}

export interface SearchRouteResult {
  id: number;
  name: string;
  activity_count: number;
}

export interface SearchResponse {
  places: SearchPlaceResult[];
  routes: SearchRouteResult[];
}
