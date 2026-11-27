"""build_site 흐름 확인 (실제 API·네트워크 호출 없음)."""

import json
import os
import sys
import types
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import build_site  # noqa: E402

KST = timezone(timedelta(hours=9))


class FakeAreaManager:
    areas = ["강남역", "명동"]


class FakeAPI:
    def __init__(self, results):
        self.results = results
        self.calls = []

    def get_data(self, place):
        self.calls.append(place.area_name)
        result = self.results.get(place.area_name)
        if result is None:
            return None
        congestion, weather = result
        return types.SimpleNamespace(congestion=congestion, weather=weather)


class FakeAnalyzer:
    def analyze_congestion(self, congestion):
        return f"분석: {congestion}"


def run(tmp_path, results, minute=0):
    api = FakeAPI(results)
    build_site.build(
        out_dir=str(tmp_path), site_url=None,
        area_manager=FakeAreaManager(), api=api, analyzer=FakeAnalyzer(),
        now=datetime(2026, 11, 5, 9, minute, tzinfo=KST),
    )
    data = json.loads((tmp_path / "data.json").read_text(encoding="utf-8"))
    return api, data


def test_build_queries_every_area(tmp_path):
    api, data = run(tmp_path, {"강남역": ("붐빔", "10°C"), "명동": ("여유", "9°C")})
    assert api.calls == ["강남역", "명동"]
    assert [a["area"] for a in data["areas"]] == ["강남역", "명동"]
    assert data["areas"][0]["analysis"] == "분석: 붐빔"
    assert (tmp_path / "index.html").exists()


def test_build_keeps_going_when_one_area_fails(tmp_path):
    _, data = run(tmp_path, {"강남역": ("붐빔", "10°C")})
    assert data["areas"][1]["congestion"] == "정보 없음"
    assert data["areas"][1]["analysis"] == "정보 없음"


def test_history_accumulates_and_is_limited(tmp_path, monkeypatch):
    monkeypatch.setattr(build_site, "HISTORY_LIMIT", 2)
    results = {"강남역": ("보통", "10°C"), "명동": ("여유", "9°C")}
    for minute in (0, 30):
        run(tmp_path, results, minute)
    _, data = run(tmp_path, results, 59)
    times = [h["t"] for h in data["history"]]
    assert times == ["2026-11-05T09:30:00+09:00", "2026-11-05T09:59:00+09:00"]


def test_merge_history_ignores_broken_entries():
    snap = {"t": "2026-11-05T10:00:00+09:00", "values": {}}
    prev = {"history": [None, {"t": 1}, {"t": "2026-11-05T09:00:00+09:00", "values": {}}]}
    merged = build_site.merge_history(prev, snap)
    assert [h["t"] for h in merged] == ["2026-11-05T09:00:00+09:00", snap["t"]]
