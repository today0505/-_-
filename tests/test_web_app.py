"""WebApp 경로 처리 확인 (실제 API·네트워크 호출 없음)."""

import json
import os
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from web_app import WebApp  # noqa: E402


class FakeAreaManager:
    areas = ["강남역", "명동"]


class FakeAPI:
    def __init__(self, result="붐빔"):
        self.result = result
        self.calls = []

    def get_data(self, place):
        self.calls.append(place.area_name)
        if self.result is None:
            return None
        return types.SimpleNamespace(congestion=self.result, weather="10°C")


class FakeAnalyzer:
    def analyze_congestion(self, congestion):
        return f"분석: {congestion}"


def make_app(result="붐빔", now=1000.0):
    clock = types.SimpleNamespace(now=now)
    app = WebApp(
        area_manager=FakeAreaManager(),
        api=FakeAPI(result),
        analyzer=FakeAnalyzer(),
        cache_seconds=60,
        clock=lambda: clock.now,
    )
    return app, clock


def test_index_shows_first_area_by_default():
    app, _ = make_app()
    status, ctype, body = app.handle("/")
    page = body.decode("utf-8")
    assert status == 200
    assert ctype.startswith("text/html")
    assert app.api.calls == ["강남역"]
    assert "분석: 붐빔" in page


def test_index_with_selected_area():
    app, _ = make_app()
    status, _, _ = app.handle("/?area=%EB%AA%85%EB%8F%99")  # 명동
    assert status == 200
    assert app.api.calls == ["명동"]


def test_unknown_area_is_rejected_without_api_call():
    app, _ = make_app()
    assert app.handle("/?area=없는곳")[0] == 404
    assert app.handle("/api/data?area=없는곳")[0] == 404
    assert app.api.calls == []


def test_api_data_json():
    app, _ = make_app("약간 붐빔")
    status, ctype, body = app.handle("/api/data?area=강남역")
    data = json.loads(body)
    assert status == 200
    assert ctype.startswith("application/json")
    assert data["area"] == "강남역"
    assert data["level"] == 2
    assert data["analysis"] == "분석: 약간 붐빔"


def test_api_failure_is_reported():
    app, _ = make_app(result=None)
    status, _, body = app.handle("/")
    assert status == 200
    assert "도시 데이터를 가져오지 못했습니다" in body.decode("utf-8")
    assert app.handle("/api/data?area=강남역")[0] == 502


def test_results_are_cached_for_a_while():
    app, clock = make_app()
    app.handle("/api/data?area=강남역")
    app.handle("/api/data?area=강남역")
    assert app.api.calls == ["강남역"]
    clock.now += 61
    app.handle("/api/data?area=강남역")
    assert app.api.calls == ["강남역", "강남역"]


def test_healthz_and_404():
    app, _ = make_app()
    assert app.handle("/healthz")[0] == 200
    assert app.handle("/nope")[0] == 404
