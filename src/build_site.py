"""GitHub Pages에 올릴 정적 대시보드를 만드는 스크립트.

main.py가 터미널에서 하는 흐름(지역 → SeoulAPI → DataAnalyzer → Dashboard)을
모든 지역에 대해 한 번씩 실행하고, 결과를 site/ 폴더에 저장한다.

실행:
    python src/build_site.py            # site/index.html 생성
    python src/build_site.py --out docs # 다른 폴더에 저장

환경 변수:
    SEOUL_API_KEY  서울 열린데이터광장 인증키 (없으면 샘플 데이터)
    SITE_URL       배포된 Pages 주소. 이전 data.json을 받아 추이 기록을 이어 간다.

추이 기록은 최근 HISTORY_LIMIT회(30분 간격이면 약 24시간)만 남긴다.
"""

import argparse
import json
import os
from datetime import datetime, timedelta, timezone

import requests

from area_manager import AreaManager
from dashboard import Dashboard
from data_analyzer import DataAnalyzer
from place import Place
from seoul_api import SeoulAPI

KST = timezone(timedelta(hours=9))
HISTORY_LIMIT = 48


def load_previous(out_dir, site_url=None):
    """이전 data.json을 읽는다. 로컬 파일 → 배포된 사이트 순서로 찾고, 없으면 {}."""
    local_path = os.path.join(out_dir, "data.json")
    if os.path.exists(local_path):
        try:
            with open(local_path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except (OSError, ValueError):
            pass

    if site_url:
        url = site_url.rstrip("/") + "/data.json"
        try:
            response = requests.get(url, timeout=10)
            if response.ok:
                data = response.json()
                if isinstance(data, dict):
                    return data
        except (requests.RequestException, ValueError) as error:
            print(f"이전 기록을 불러오지 못했습니다: {error}")
    return {}


def merge_history(previous, snapshot, limit=None):
    limit = limit or HISTORY_LIMIT
    history = [
        h for h in previous.get("history", [])
        if isinstance(h, dict) and isinstance(h.get("t"), str)
        and isinstance(h.get("values"), dict) and h["t"] != snapshot["t"]
    ]
    history.append(snapshot)
    history.sort(key=lambda h: h["t"])
    return history[-limit:]


def build(out_dir="site", site_url=None, area_manager=None, api=None,
          analyzer=None, dashboard=None, now=None):
    area_manager = area_manager or AreaManager()
    api = api or SeoulAPI()
    analyzer = analyzer or DataAnalyzer()
    dashboard = dashboard or Dashboard()
    now = now or datetime.now(KST)
    generated_at = now.isoformat(timespec="seconds")

    records = []
    for area_name in area_manager.areas:
        place = Place(area_name, None)  # 확인된 API 코드가 정해지면 교체
        print(f"- {area_name} 조회 중")
        urban_data = api.get_data(place)
        analysis = None
        if urban_data is not None:
            analysis = analyzer.analyze_congestion(
                getattr(urban_data, "congestion", None)
            )
        records.append(dashboard.to_record(place, urban_data, analysis))

    previous = load_previous(out_dir, site_url)
    history = merge_history(previous, dashboard.snapshot(records, generated_at))

    path = dashboard.write_site(out_dir, records, history, generated_at)
    print(f"완료: {path} (기록 {len(history)}회)")
    return path


def main():
    parser = argparse.ArgumentParser(description="서울 실시간 도시데이터 정적 대시보드 생성")
    parser.add_argument("--out", default="site", help="저장할 폴더 (기본: site)")
    args = parser.parse_args()
    build(out_dir=args.out, site_url=os.getenv("SITE_URL"))


if __name__ == "__main__":
    main()
