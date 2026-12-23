"""Unit tests for tiered traffic providers (Mappls -> TomTom -> Google Routes -> proxy)."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock, patch

import backend.services.traffic_service as traffic_service
from backend.config import settings


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict:
        return self._payload


def _reset_cache() -> None:
    traffic_service._traffic_cache._store.clear()


def test_mappls_priority_one_live():
    _reset_cache()
    fake_settings = replace(
        settings,
        mappls_api_key="mappls-test-key",
        tomtom_api_key="tomtom-test-key",
        google_routes_api_key="google-test-key",
    )
    # Distance 3000m @ 40 km/h baseline = 270s; actual duration 405s -> multiplier 1.5
    fake_resp = _FakeResponse(
        200,
        {
            "responseCode": 200,
            "routes": [{"distance": 3000.0, "duration": 405.0}],
        },
    )
    mock_get = AsyncMock(return_value=fake_resp)
    with patch.object(traffic_service, "settings", fake_settings), patch(
        "backend.services.traffic_service.httpx.AsyncClient.get", mock_get
    ):
        result = asyncio.run(traffic_service.fetch_traffic(17.4065, 78.4772))

    assert result.source == "mappls-live"
    assert result.traffic_multiplier == 1.5
    assert result.label == "Elevated / Rush"
    assert mock_get.call_count == 1  # TomTom never called when Mappls succeeds


def test_tomtom_fallback_and_clamping_formula():
    _reset_cache()
    fake_settings = replace(
        settings,
        mappls_api_key="mappls-secret",
        tomtom_api_key="tomtom-secret",
        google_routes_api_key="",
    )

    # First call (Mappls) fails with 403; second call (TomTom) succeeds: 50 / 25 = 2.0
    async def _side_effect(url, *args, **kwargs):
        if "mappls" in url:
            return _FakeResponse(403, {})
        return _FakeResponse(200, {"flowSegmentData": {"currentSpeed": 25, "freeFlowSpeed": 50}})

    with patch.object(traffic_service, "settings", fake_settings), patch(
        "backend.services.traffic_service.httpx.AsyncClient.get", AsyncMock(side_effect=_side_effect)
    ):
        result = asyncio.run(traffic_service.fetch_traffic(17.4065, 78.4772))

    assert result.source == "tomtom-live"
    assert result.traffic_multiplier == 2.0
    assert result.warning is not None
    assert "mappls-secret" not in result.warning

    # Verify clamp upper bound (3.0) with currentSpeed=0 (uses max(currentSpeed, 1))
    _reset_cache()
    with patch.object(traffic_service, "settings", replace(settings, mappls_api_key="", tomtom_api_key="t", google_routes_api_key="")), patch(
        "backend.services.traffic_service.httpx.AsyncClient.get",
        AsyncMock(return_value=_FakeResponse(200, {"flowSegmentData": {"currentSpeed": 0, "freeFlowSpeed": 40}})),
    ):
        res_hi = asyncio.run(traffic_service.fetch_traffic(17.4065, 78.4772))
    assert res_hi.source == "tomtom-live"
    assert res_hi.traffic_multiplier == 3.0

    # Verify clamp lower bound (1.0) when currentSpeed > freeFlowSpeed
    _reset_cache()
    with patch.object(traffic_service, "settings", replace(settings, mappls_api_key="", tomtom_api_key="t", google_routes_api_key="")), patch(
        "backend.services.traffic_service.httpx.AsyncClient.get",
        AsyncMock(return_value=_FakeResponse(200, {"flowSegmentData": {"currentSpeed": 60, "freeFlowSpeed": 40}})),
    ):
        res_lo = asyncio.run(traffic_service.fetch_traffic(17.4065, 78.4772))
    assert res_lo.source == "tomtom-live"
    assert res_lo.traffic_multiplier == 1.0


def test_google_routes_priority_three_fallback():
    _reset_cache()
    fake_settings = replace(
        settings,
        mappls_api_key="m",
        tomtom_api_key="t",
        google_routes_api_key="g",
    )
    mock_get = AsyncMock(return_value=_FakeResponse(500, {}))
    mock_post = AsyncMock(
        return_value=_FakeResponse(200, {"routes": [{"duration": "480s", "staticDuration": "320s"}]})
    )
    with patch.object(traffic_service, "settings", fake_settings), patch(
        "backend.services.traffic_service.httpx.AsyncClient.get", mock_get
    ), patch(
        "backend.services.traffic_service.httpx.AsyncClient.post", mock_post
    ):
        result = asyncio.run(traffic_service.fetch_traffic(17.4065, 78.4772))

    assert result.source == "google-routes-live"
    assert result.traffic_multiplier == 1.5
    assert mock_get.call_count == 2  # Mappls + TomTom both tried first


def test_all_providers_fail_falls_back_to_proxy():
    _reset_cache()
    fake_settings = replace(
        settings,
        mappls_api_key="m-secret",
        tomtom_api_key="t-secret",
        google_routes_api_key="g-secret",
    )
    mock_get = AsyncMock(side_effect=RuntimeError("timeout for m-secret and t-secret"))
    mock_post = AsyncMock(side_effect=RuntimeError("timeout for g-secret"))

    with patch.object(traffic_service, "settings", fake_settings), patch(
        "backend.services.traffic_service.httpx.AsyncClient.get", mock_get
    ), patch(
        "backend.services.traffic_service.httpx.AsyncClient.post", mock_post
    ):
        result = asyncio.run(traffic_service.fetch_traffic(17.4065, 78.4772))

    assert result.source == "rush-hour-proxy"
    assert result.warning is not None
    assert "()" not in result.warning
    assert "m-secret" not in result.warning
    assert "t-secret" not in result.warning
    assert "g-secret" not in result.warning


def test_sanitize_error_handles_empty_exception_message():
    assert traffic_service._sanitize_error(TimeoutError(), ("sec",)) == "TimeoutError"
    assert traffic_service._sanitize_error(TimeoutError("   "), ("sec",)) == "TimeoutError"
    assert "sec" not in traffic_service._sanitize_error(RuntimeError("bad key sec"), ("sec",))
