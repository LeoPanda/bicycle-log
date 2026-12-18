/**
 * Decodes a Google Encoded Polyline string into an array of [latitude, longitude] pairs.
 */
export function decodePolyline(encoded: string): [number, number][] {
  if (!encoded) return [];
  const points: [number, number][] = [];
  let index = 0;
  const len = encoded.length;
  let lat = 0;
  let lng = 0;

  while (index < len) {
    let b: number;
    let shift = 0;
    let result = 0;
    do {
      b = encoded.charCodeAt(index++) - 63;
      result |= (b & 0x1f) << shift;
      shift += 5;
    } while (b >= 0x20);
    const dlat = result & 1 ? ~(result >> 1) : result >> 1;
    lat += dlat;

    shift = 0;
    result = 0;
    do {
      b = encoded.charCodeAt(index++) - 63;
      result |= (b & 0x1f) << shift;
      shift += 5;
    } while (b >= 0x20);
    const dlng = result & 1 ? ~(result >> 1) : result >> 1;
    lng += dlng;

    points.push([lat / 1e5, lng / 1e5]);
  }

  return points;
}

const EARTH_RADIUS_M = 6371000;

function haversineDistanceMeters(a: [number, number], b: [number, number]): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(b[0] - a[0]);
  const dLng = toRad(b[1] - a[1]);
  const lat1 = toRad(a[0]);
  const lat2 = toRad(b[0]);
  const sinDLat = Math.sin(dLat / 2);
  const sinDLng = Math.sin(dLng / 2);
  const h = sinDLat * sinDLat + Math.cos(lat1) * Math.cos(lat2) * sinDLng * sinDLng;
  return 2 * EARTH_RADIUS_M * Math.asin(Math.min(1, Math.sqrt(h)));
}

/**
 * Computes cumulative Haversine distances along polyline coordinates and
 * linearly interpolates the [lat, lng] position at a normalized ratio in [0, 1].
 */
export function getPointAtRatio(
  coords: [number, number][],
  ratio: number
): [number, number] | null {
  if (!coords || coords.length === 0) return null;
  if (coords.length === 1) return [coords[0][0], coords[0][1]];

  const clamped = Number.isFinite(ratio) ? Math.min(1, Math.max(0, ratio)) : 0;
  if (clamped === 0) return [coords[0][0], coords[0][1]];
  if (clamped === 1) {
    const last = coords[coords.length - 1];
    return [last[0], last[1]];
  }

  const cumDist = new Array<number>(coords.length);
  cumDist[0] = 0;
  for (let i = 1; i < coords.length; i++) {
    cumDist[i] = cumDist[i - 1] + haversineDistanceMeters(coords[i - 1], coords[i]);
  }

  const totalDist = cumDist[coords.length - 1];
  if (totalDist <= 0) return [coords[0][0], coords[0][1]];

  const targetDist = clamped * totalDist;
  for (let i = 1; i < coords.length; i++) {
    if (cumDist[i] >= targetDist) {
      const segStart = cumDist[i - 1];
      const segLen = cumDist[i] - segStart;
      if (segLen <= 0) return [coords[i][0], coords[i][1]];
      const t = (targetDist - segStart) / segLen;
      const lat = coords[i - 1][0] + (coords[i][0] - coords[i - 1][0]) * t;
      const lng = coords[i - 1][1] + (coords[i][1] - coords[i - 1][1]) * t;
      return [lat, lng];
    }
  }

  const last = coords[coords.length - 1];
  return [last[0], last[1]];
}
