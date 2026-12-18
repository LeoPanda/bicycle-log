import { http, HttpResponse } from 'msw';
import type { components } from '../types/api.generated';
import { handlersV23 } from './handlers_v23';

type Schemas = components['schemas'];

export const handlers = [
  http.get('/api/health', () =>
    HttpResponse.json({
      status: 'ok',
      db: 'ok',
      project: 'bicycle-log',
      version: '2.3.0',
    })
  ),

  http.get('/api/bikes', () => {
    const res: Schemas['BikeResponse'][] = [
      {
        id: 1,
        bike_code: 'BIKE-001',
        name: 'Road Bike Alpha',
        brand: 'Trek',
        model: 'Emonda',
        created_at: '2026-08-01T00:00:00+09:00',
        updated_at: '2026-08-01T00:00:00+09:00',
      },
      {
        id: 2,
        bike_code: 'BIKE-002',
        name: 'Gravel Bike Beta',
        brand: 'Cannondale',
        model: 'Topstone',
        created_at: '2026-08-01T00:00:00+09:00',
        updated_at: '2026-08-01T00:00:00+09:00',
      },
    ];
    return HttpResponse.json(res);
  }),

  http.get('/api/place-categories', () => {
    const res: Schemas['PlaceCategoryResponse'][] = [
      {
        id: 1,
        name: 'カフェ',
        icon: 'coffee',
        sort_order: 10,
        description: 'カフェ・喫茶店',
        created_at: '2026-08-01T00:00:00+09:00',
        updated_at: '2026-08-01T00:00:00+09:00',
      },
      {
        id: 2,
        name: '公園',
        icon: 'trees',
        sort_order: 20,
        description: '公園・景勝地',
        created_at: '2026-08-01T00:00:00+09:00',
        updated_at: '2026-08-01T00:00:00+09:00',
      },
      {
        id: 3,
        name: '道の駅',
        icon: 'store',
        sort_order: 30,
        description: '道の駅・休憩所',
        created_at: '2026-08-01T00:00:00+09:00',
        updated_at: '2026-08-01T00:00:00+09:00',
      },
    ];
    return HttpResponse.json(res);
  }),

  http.get('/api/tags', () => {
    const res: Schemas['TagResponse'][] = [
      { id: 1, name: 'ヒルクライム', created_at: '2026-08-01T00:00:00+09:00' },
      { id: 2, name: 'ロングライド', created_at: '2026-08-01T00:00:00+09:00' },
      { id: 3, name: 'ポタリング', created_at: '2026-08-01T00:00:00+09:00' },
    ];
    return HttpResponse.json(res);
  }),

  http.get('/api/places', () => {
    const res: Schemas['PlaceListResponse'] = {
      items: [
        {
          id: 'place_mock_01',
          name: '奥多摩湖展望台',
          category_id: 2,
          category_name: '公園',
          category_icon: 'trees',
          address: '東京都西多摩郡奥多摩町原',
          latitude: 35.7905,
          longitude: 139.0512,
          exclude_from_analytics: false,
          exclusion_locked: false,
          visit_count: 5,
        },
        {
          id: 'place_anchor_home',
          name: '自宅',
          category_id: 1,
          category_name: '拠点',
          category_icon: 'home',
          address: '大阪府高槻市',
          latitude: 34.8482,
          longitude: 135.6174,
          exclude_from_analytics: true,
          exclusion_locked: true,
          visit_count: 566,
        },
        {
          id: 'place_anchor_mizue',
          name: '瑞江ルミエール',
          category_id: 1,
          category_name: '拠点',
          category_icon: 'home',
          address: '東京都江戸川区瑞江',
          latitude: 35.6938,
          longitude: 139.8981,
          exclude_from_analytics: true,
          exclusion_locked: true,
          visit_count: 97,
        },
      ],
      total: 3,
      page: 1,
      per_page: 20,
      total_pages: 1,
    };
    return HttpResponse.json(res);
  }),

  http.get('/api/activities', () => {
    const res: Schemas['ActivityListResponse'] = {
      items: [
        {
          id: 1001,
          name: '奥多摩ヒルクライムライド',
          bike_id: 1,
          bike_name: 'Road Bike Alpha',
          start_date: '2026-08-20T08:00:00+09:00',
          distance: 45500.0,
          moving_time: 7200,
          elapsed_time: 9000,
          total_elevation_gain: 850.0,
          calories: 1200.0,
          summary_polyline: '',
          stay_count: 2,
          tags: [{ id: 1, name: 'ヒルクライム' }],
        },
      ],
      total: 1,
      page: 1,
      per_page: 20,
      total_pages: 1,
    };
    return HttpResponse.json(res);
  }),

  http.get('/api/analytics/dashboard', () => {
    const res: Schemas['DashboardResponse'] = {
      summary: {
        total_distance_km: 1250.5,
        total_elevation_gain_m: 14500.0,
        total_ride_count: 24,
        total_stay_spots: 18,
      },
      recent_activities: [
        {
          id: 1001,
          name: '奥多摩ヒルクライムライド',
          start_date: '2026-08-20T08:00:00+09:00',
          bike_name: 'Road Bike Alpha',
          distance_km: 45.5,
          elevation_gain: 850.0,
        },
      ],
      ranking: [
        {
          place_id: 'place_mock_01',
          place_name: '奥多摩湖展望台',
          category_name: '公園',
          visit_count: 5,
          last_visited_at: '2026-08-20T10:00:00+09:00',
        },
      ],
      route_ranking: [],
    };
    return HttpResponse.json(res);
  }),

  http.get('/api/analytics/heatmap', () => {
    const res: Schemas['HeatmapResponse'] = {
      available_years: ['2026'],
      selected_year: '2026',
      polylines: [],
      routes: [],
      markers: [
        {
          place_id: 'place_mock_01',
          name: '奥多摩湖展望台',
          address: '東京都西多摩郡奥多摩町原',
          latitude: 35.7905,
          longitude: 139.0512,
          category_name: '公園',
          category_icon: 'trees',
          visit_count: 5,
        },
      ],
    };
    return HttpResponse.json(res);
  }),

  ...handlersV23,
];
