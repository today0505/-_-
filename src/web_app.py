"""웹 브라우저로 접속하는 서울 실시간 도시데이터 대시보드 서버.

터미널 실행(main.py)과 같은 모듈(AreaManager, SeoulAPI, DataAnalyzer,
Dashboard)을 사용하고, 결과를 웹 페이지로 보여 준다. 표준 라이브러리만 사용한다.

실행:
    python src/web_app.py
    → http://localhost:8000 접속

환경 변수:
    SEOUL_API_KEY  서울 열린데이터광장 인증키 (없으면 샘플 데이터)
    HOST           기본 0.0.0.0 (같은 네트워크/외부에서 접속 가능)
    PORT           기본 8000 (Render 등 배포 서비스가 지정하는 값을 그대로 사용)

경로:
    /                 대시보드 (예: /?area=강남역)
    /api/data?area=   선택 지역 데이터 JSON
    /healthz          상태 확인용
"""

import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from area_manager import AreaManager
from dashboard import Dashboard, MISSING
from data_analyzer import DataAnalyzer
from place import Place
from seoul_api import SeoulAPI

KST = timezone(timedelta(hours=9))


class WebApp:
    """요청 경로를 받아 (상태 코드, Content-Type, 본문)을 돌려준다."""

    def __init__(self, area_manager=None, api=None, analyzer=None,
                 dashboard=None, cache_seconds=60, clock=time.time):
        self.area_manager = area_manager or AreaManager()
        self.api = api or SeoulAPI()
        self.analyzer = analyzer or DataAnalyzer()
        self.dashboard = dashboard or Dashboard()
        self.cache_seconds = cache_seconds
        self.clock = clock
        self._cache = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    def area_names(self):
        return list(getattr(self.area_manager, "areas", []))

    def get_place(self, area_name):
        """목록에 있는 지역만 Place로 만든다. (API 코드는 확인 전이라 None)"""
        if area_name in self.area_names():
            return Place(area_name, None)
        return None

    def fetch(self, place):
        """SeoulAPI 결과를 잠시 저장해 같은 지역을 반복 요청하지 않게 한다."""
        now = self.clock()
        with self._lock:
            cached = self._cache.get(place.area_name)
            if cached and now - cached[0] < self.cache_seconds:
                return cached[1], cached[2]

        urban_data = self.api.get_data(place)
        fetched_at = datetime.fromtimestamp(now, KST).strftime("%H:%M:%S")

        if urban_data is not None:
            with self._lock:
                self._cache[place.area_name] = (now, urban_data, fetched_at)
        return urban_data, fetched_at

    def analyze(self, urban_data):
        if urban_data is None:
            return None
        return self.analyzer.analyze_congestion(
            getattr(urban_data, "congestion", None)
        )

    # ------------------------------------------------------------------
    def handle(self, raw_path):
        url = urlparse(raw_path)
        query = parse_qs(url.query)
        area_name = (query.get("area") or [None])[0]

        if url.path == "/healthz":
            return 200, "text/plain; charset=utf-8", b"ok"

        if url.path == "/":
            return self._page(area_name)

        if url.path == "/api/data":
            return self._data(area_name)

        return self._not_found("페이지를 찾을 수 없습니다.")

    def _page(self, area_name):
        areas = self.area_names()
        if not areas:
            return self._not_found("등록된 지역이 없습니다.")

        place = self.get_place(area_name or areas[0])
        if place is None:
            return self._not_found("지원하지 않는 지역입니다.")

        urban_data, fetched_at = self.fetch(place)
        error = None
        if urban_data is None:
            error = "도시 데이터를 가져오지 못했습니다. API 키와 네트워크 연결을 확인해 주세요."

        body = self.dashboard.render_html(
            place,
            urban_data,
            areas=areas,
            analysis=self.analyze(urban_data),
            updated_at=fetched_at,
            error=error,
        )
        return 200, "text/html; charset=utf-8", body.encode("utf-8")

    def _data(self, area_name):
        place = self.get_place(area_name)
        if place is None:
            return self._json(404, {"error": "지원하지 않는 지역입니다."})

        urban_data, fetched_at = self.fetch(place)
        if urban_data is None:
            return self._json(502, {
                "area": place.area_name,
                "error": "도시 데이터를 가져오지 못했습니다.",
            })

        congestion = getattr(urban_data, "congestion", None) or MISSING
        weather = getattr(urban_data, "weather", None) or MISSING
        return self._json(200, {
            "area": place.area_name,
            "congestion": congestion,
            "weather": weather,
            "level": Dashboard.congestion_level(congestion),
            "analysis": self.analyze(urban_data),
            "updated_at": fetched_at,
        })

    @staticmethod
    def _json(status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        return status, "application/json; charset=utf-8", body

    @staticmethod
    def _not_found(message):
        body = (
            '<!doctype html><meta charset="utf-8"><title>찾을 수 없음</title>'
            '<body style="font-family:sans-serif;padding:40px">'
            f"<h1>404</h1><p>{message}</p><p><a href=\"/\">대시보드로 돌아가기</a></p>"
        )
        return 404, "text/html; charset=utf-8", body.encode("utf-8")


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            try:
                status, content_type, body = app.handle(self.path)
            except Exception as error:  # 서버가 멈추지 않도록 안내만 한다.
                print(f"요청 처리 중 오류: {error}")
                status, content_type, body = (
                    500, "text/plain; charset=utf-8",
                    "서버 오류가 발생했습니다.".encode("utf-8"),
                )
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    return Handler


def run(host=None, port=None):
    host = host or os.getenv("HOST", "0.0.0.0")
    port = int(port or os.getenv("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), make_handler(WebApp()))
    print(f"대시보드 실행 중: http://localhost:{port}  (종료: Ctrl+C)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n서버를 종료합니다.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run()
