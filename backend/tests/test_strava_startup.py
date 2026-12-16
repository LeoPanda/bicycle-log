from unittest.mock import patch

from app.services.strava_service import has_strava_credentials


def test_has_strava_credentials():
    """[REQ-F02] Strava 認証情報の有無判定ロジックの検証"""
    with patch("app.services.strava_service.settings") as mock_settings:
        mock_settings.STRAVA_CLIENT_ID = "id"
        mock_settings.STRAVA_CLIENT_SECRET = "secret"
        mock_settings.STRAVA_REFRESH_TOKEN = "token"
        assert has_strava_credentials() is True

        mock_settings.STRAVA_CLIENT_ID = ""
        assert has_strava_credentials() is False
