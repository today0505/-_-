"""Display Seoul real-time urban data in the console.

- 혼잡도 단계를 색상과 프로그레스 바로 표시
- 두 지역의 혼잡도/기온을 Matplotlib 그래프로 비교 (선택 기능)
"""

import os
import sys

NO_INFO = "정보 없음"

# 서울시 실시간 도시데이터 AREA_CONGEST_LVL 단계
CONGESTION_LEVELS = {
    "여유": 1,
    "보통": 2,
    "약간 붐빔": 3,
    "붐빔": 4,
}
MAX_LEVEL = 4

# ANSI 색상 코드
RESET = "\033[0m"
CONGESTION_COLORS = {
    "여유": "\033[32m",            # 초록
    "보통": "\033[33m",            # 노랑
    "약간 붐빔": "\033[38;5;208m",  # 주황
    "붐빔": "\033[31m",            # 빨강
}
CHART_COLORS = {
    "여유": "#2e7d32",
    "보통": "#f9a825",
    "약간 붐빔": "#ef6c00",
    "붐빔": "#c62828",
}


def _enable_windows_ansi():
    """Windows 콘솔(cmd, PowerShell)에서 ANSI 색상이 보이도록 설정."""
    if os.name == "nt":
        os.system("")


class Dashboard:
    """Display Seoul real-time urban data."""

    BAR_WIDTH = 20

    def __init__(self, use_color=None):
        # use_color=None 이면 터미널일 때만 색상 사용 (파일 출력·테스트에서는 끔)
        if use_color is None:
            use_color = sys.stdout.isatty() and "NO_COLOR" not in os.environ
        self.use_color = use_color
        if self.use_color:
            _enable_windows_ansi()

    # ---------- 값 정리 ----------

    @staticmethod
    def _value(obj, name):
        value = getattr(obj, name, None)
        if value is None or value == "":
            return NO_INFO
        return value

    @staticmethod
    def _area_name(place):
        if isinstance(place, str):  # main.py가 지역명 문자열을 넘기는 경우
            return place or NO_INFO
        return Dashboard._value(place, "area_name")

    @staticmethod
    def _to_float(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _colorize(self, text, congestion):
        color = CONGESTION_COLORS.get(congestion)
        if not self.use_color or color is None:
            return text
        return f"{color}{text}{RESET}"

    # ---------- 표시 요소 ----------

    def congestion_bar(self, congestion):
        """혼잡도 단계를 프로그레스 바 문자열로 변환."""
        level = CONGESTION_LEVELS.get(congestion)
        if level is None:
            return "[" + "·" * self.BAR_WIDTH + "] -/4"

        filled = round(self.BAR_WIDTH * level / MAX_LEVEL)
        bar = "█" * filled + "░" * (self.BAR_WIDTH - filled)
        return f"[{self._colorize(bar, congestion)}] {level}/{MAX_LEVEL}"

    def format_weather(self, weather):
        temp = self._to_float(weather)
        if temp is None:
            return str(weather)
        return f"{temp:g}°C"

    # ---------- 출력 (팀 합의 인터페이스) ----------

    def display(self, place, urban_data):
        area_name = self._area_name(place)
        congestion = self._value(urban_data, "congestion")
        weather = self._value(urban_data, "weather")

        print("\n" + "=" * 44)
        print("       SEOUL REAL-TIME URBAN DATA")
        print("=" * 44)

        print("\n[지역 정보]")
        print(f"지역 이름 : {area_name}")

        print("\n[실시간 도시 정보]")
        print(f"혼잡도    : {self._colorize(str(congestion), congestion)}")
        print(f"            {self.congestion_bar(congestion)}")
        print(f"날씨      : {self.format_weather(weather)}")

        print("\n" + "=" * 44)
        print("       데이터 조회가 완료되었습니다.")
        print("=" * 44 + "\n")

    # ---------- 두 지역 비교 그래프 ----------

    def compare(self, place1, data1, place2, data2, save_path=None, show=True):
        """두 지역의 혼잡도 단계와 기온을 막대그래프로 비교.

        Matplotlib이 없으면 안내만 출력하고 종료한다(프로그램 중단 없음).
        저장한 경우 저장 경로를 반환한다.
        """
        try:
            import matplotlib
            if not show:
                matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            from matplotlib import font_manager
        except ImportError:
            print("그래프 비교에는 matplotlib이 필요합니다: pip install matplotlib")
            return None

        # 한글 폰트 (Windows / macOS / Linux 순서로 찾기)
        installed = {f.name for f in font_manager.fontManager.ttflist}
        for font in ("Malgun Gothic", "AppleGothic", "NanumGothic"):
            if font in installed:
                plt.rcParams["font.family"] = font
                break
        plt.rcParams["axes.unicode_minus"] = False

        names = [self._area_name(place1), self._area_name(place2)]
        congestions = [self._value(data1, "congestion"),
                       self._value(data2, "congestion")]
        levels = [CONGESTION_LEVELS.get(c, 0) for c in congestions]
        temps = [self._to_float(self._value(d, "weather")) for d in (data1, data2)]

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 4))
        fig.suptitle("지역 비교")

        bars = ax1.bar(names, levels,
                       color=[CHART_COLORS.get(c, "#9e9e9e") for c in congestions])
        ax1.set_title("혼잡도")
        ax1.set_ylim(0, MAX_LEVEL)
        ax1.set_yticks(range(0, MAX_LEVEL + 1))
        ax1.set_yticklabels(["", "여유", "보통", "약간 붐빔", "붐빔"])
        for bar, label in zip(bars, congestions):
            ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                     label, ha="center", va="bottom")

        temp_values = [t if t is not None else 0 for t in temps]
        bars = ax2.bar(names, temp_values, color="#1e88e5")
        ax2.set_title("기온 (°C)")
        ax2.axhline(0, color="#616161", linewidth=0.8)
        for bar, t in zip(bars, temps):
            ax2.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                     NO_INFO if t is None else f"{t:g}°C",
                     ha="center", va="bottom")

        fig.tight_layout()
        if save_path:
            fig.savefig(save_path, dpi=120)
        if show:
            plt.show()
        plt.close(fig)
        return save_path
