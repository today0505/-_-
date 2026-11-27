"""Dashboard 출력 확인 (API·네트워크 호출 없음)."""

import json
import os
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from dashboard import Dashboard  # noqa: E402


def make(congestion="붐빔", weather="12.3°C", area="강남역"):
    place = types.SimpleNamespace(area_name=area)
    data = types.SimpleNamespace(congestion=congestion, weather=weather)
    return place, data


def embedded_data(page):
    start = page.index('<script id="dash-data" type="application/json">')
    start = page.index(">", start) + 1
    end = page.index("</script>", start)
    return json.loads(page[start:end])


def test_display_prints_values(capsys):
    place, data = make()
    Dashboard().display(place, data)
    out = capsys.readouterr().out
    assert "강남역" in out and "붐빔" in out and "12.3°C" in out


def test_display_shows_missing_for_none_and_absent(capsys):
    place = types.SimpleNamespace(area_name=None)
    data = types.SimpleNamespace(congestion=None)  # weather 속성 없음
    Dashboard().display(place, data)
    out = capsys.readouterr().out
    assert "None" not in out
    assert out.count("정보 없음") == 3


def test_display_accepts_area_name_string(capsys):
    Dashboard().display("명동", None)
    assert "명동" in capsys.readouterr().out


def test_congestion_level():
    level = Dashboard.congestion_level
    assert level("여유") == 0
    assert level("보통 (샘플)") == 1
    assert level("약간 붐빔") == 2
    assert level("붐빔") == 3
    assert level("정보 없음") is None
    assert level(None) is None


def test_parse_temperature():
    parse = Dashboard.parse_temperature
    assert parse("12.3°C") == 12.3
    assert parse("-4") == -4.0
    assert parse(7) == 7.0
    assert parse("정보 없음") is None
    assert parse(None) is None


def test_to_record():
    place, data = make("약간 붐빔", "3°C")
    rec = Dashboard().to_record(place, data, "현재 다소 혼잡합니다.")
    assert rec == {
        "area": "강남역", "congestion": "약간 붐빔", "level": 2,
        "weather": "3°C", "temp": 3.0,
        "analysis": "현재 다소 혼잡합니다.", "sample": False,
    }


def test_to_record_with_missing_data():
    rec = Dashboard().to_record(types.SimpleNamespace(area_name="명동"), None)
    assert rec["congestion"] == "정보 없음"
    assert rec["level"] is None and rec["temp"] is None
    assert rec["analysis"] == "정보 없음"


def test_render_html_embeds_data():
    dash = Dashboard()
    place, data = make()
    rec = dash.to_record(place, data, "현재 매우 혼잡합니다.")
    hist = [dash.snapshot([rec], "2026-11-05T09:00:00+09:00")]
    page = dash.render_html([rec], hist, "2026-11-05T09:00:00+09:00")
    assert page.startswith("<!doctype html>")
    payload = embedded_data(page)
    assert payload["areas"][0]["area"] == "강남역"
    assert payload["history"][0]["values"]["강남역"]["level"] == 3
    assert payload["sample"] is False


def test_render_html_escapes_script_breakout():
    dash = Dashboard()
    place, data = make(congestion="</script><script>alert(1)</script>")
    page = dash.render_html([dash.to_record(place, data)])
    assert "</script><script>alert(1)" not in page
    assert embedded_data(page)["areas"][0]["congestion"].startswith("</script>")


def test_sample_flag():
    dash = Dashboard()
    place, data = make(congestion="보통 (샘플)")
    page = dash.render_html([dash.to_record(place, data)])
    assert embedded_data(page)["sample"] is True


def test_write_site(tmp_path):
    dash = Dashboard()
    place, data = make()
    rec = dash.to_record(place, data)
    path = dash.write_site(str(tmp_path), [rec], [], "2026-11-05T09:00:00+09:00")
    assert os.path.basename(path) == "index.html"
    assert (tmp_path / ".nojekyll").exists()
    saved = json.loads((tmp_path / "data.json").read_text(encoding="utf-8"))
    assert saved["areas"][0]["area"] == "강남역"
