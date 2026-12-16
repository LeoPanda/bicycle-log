import pytest

from app.services.polyline_utils import (
    calculate_fast_similarity,
    decode_polyline,
    haversine_distance,
)


def test_decode_polyline():
    """[REQ-F05] Polyline デコードが座標リストへ変換されること"""
    encoded = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
    pts = decode_polyline(encoded)
    assert len(pts) == 3
    assert pytest.approx(pts[0][0], rel=1e-3) == 38.5
    assert pytest.approx(pts[0][1], rel=1e-3) == -120.2


def test_haversine_distance():
    """[REQ-F05] Haversine 距離計算が東京-大阪間を約400kmとして算出すること"""
    tokyo = (35.6812, 139.7671)
    osaka = (34.6937, 135.5023)
    dist = haversine_distance(tokyo, osaka)
    assert 390000 < dist < 410000


def test_calculate_fast_similarity_identical():
    """[REQ-F05] 同一ポイント列の類似度が 1.0 となること"""
    pts = [(35.0 + i * 0.001, 135.0 + i * 0.001) for i in range(10)]
    sim = calculate_fast_similarity(pts, pts)
    assert sim == 1.0


def test_calculate_fast_similarity_different():
    """[REQ-F05] 離れたポイント列の類似度が 0.0 となること"""
    pts1 = [(35.0 + i * 0.001, 135.0 + i * 0.001) for i in range(10)]
    pts2 = [(36.0 + i * 0.001, 136.0 + i * 0.001) for i in range(10)]
    sim = calculate_fast_similarity(pts1, pts2)
    assert sim == 0.0
