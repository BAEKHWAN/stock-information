"""텔레그램용 1분봉 차트 그림 (PNG). 한국시간 축, 상승 빨강·하락 파랑."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

KST = ZoneInfo("Asia/Seoul")


def _korean_font() -> None:
    have = {f.name for f in font_manager.fontManager.ttflist}
    for name in ("Malgun Gothic", "NanumGothic", "Noto Sans CJK KR", "AppleGothic"):
        if name in have:
            plt.rcParams["font.family"] = name
            break
    plt.rcParams["axes.unicode_minus"] = False


def _dt(ts: int) -> datetime:
    return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(KST)


def _pct(v: float) -> str:
    return ("+" if v > 0.0049 else "-" if v < -0.0049 else "") + f"{abs(v):.2f}%"


def render(rep: dict, out: Path) -> None:
    """D 모양: 시간대 색 띠 + 선 하나 + 핵심 지점(O·H·L·15:30·20:00·C·E) 점·화살표·약어/값.
    모두 0% 기준(기본 전일 클로즈) 대비 %. 지수 숫자는 넣지 않는다."""
    _korean_font()
    up, down = rep["colors"]["up"], rep["colors"]["down"]
    ink, sub = "#1d2433", "#6b7385"
    base = rep["base"]
    B = base["price"]

    def P(v: float) -> float:
        return (v / B - 1) * 100

    rows = rep["bars"]
    ts = [r[0] for r in rows]
    xs = [_dt(t) for t in ts]
    ys = [P(r[4]) for r in rows]

    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=180)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # 시간대 색 띠
    r1, r2 = rep["refs"][0], rep["refs"][1]
    reg = rep["regular"]
    bands = [(ts[0], r1["target_ts"], "#eef0f3", "한국장 중"),
             (r1["target_ts"], r2["target_ts"], "#fdf1dc", f"{r1['time']}~{r2['time']}"),
             (r2["target_ts"], reg["open_ts"], "#e6efff", f"{r2['time']}~정규장"),
             (reg["open_ts"], reg["close_ts"], "#eee8ff", "미국 정규장")]
    for a, b, c, _ in bands:
        ax.axvspan(_dt(a), _dt(b), color=c, lw=0, zorder=0)

    ax.axhline(0, color=ink, lw=1.3, zorder=2)
    ax.plot(xs, ys, color=ink, lw=1.0, zorder=3)

    hi, lo, last, st = rep["high"], rep["low"], rep["last"], rep.get("settle")
    col = lambda v: up if v > 0 else down if v < 0 else sub
    # 색: H 빨강 · 15:30/20:00 녹색 · L 파랑 · C/E 검정 (BH 요청)
    green, black = "#16a34a", ink
    pts = [("H", hi["ts"], hi["base_pct"], up, -1), ("L", lo["ts"], lo["base_pct"], down, 1)]
    pts += [(r["time"], r["target_ts"], r["base_pct"], green, 0) for r in rep["refs"]]
    if st:
        pts.append(("C", st["ts"], st["base_pct"], black, 0))
    pts.append(("E", last["ts"], last["base_pct"], black, 0))

    ymin, ymax = min(ys + [p[2] for p in pts] + [0]), max(ys + [p[2] for p in pts] + [0])
    span = (ymax - ymin) or 0.5
    ax.set_ylim(ymin - span * 0.32, ymax + span * 0.42)
    x0 = _dt(ts[0]) - timedelta(minutes=25)
    x1 = _dt(ts[-1]) + timedelta(minutes=25)
    ax.set_xlim(x0, x1)

    # 띠 이름
    for a, b, _, n in bands:
        ax.text(_dt(a) + (_dt(b) - _dt(a)) / 2, ymax + span * 0.36, n, ha="center", va="top", fontsize=7.5, color=sub)

    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=KST))
    ax.xaxis.set_major_locator(mdates.HourLocator(byhour=range(0, 24, 3), tz=KST))
    ax.yaxis.set_major_formatter(matplotlib.ticker.NullFormatter())
    ax.tick_params(colors=sub, labelsize=8, length=0)
    ax.grid(axis="y", color="#000000", alpha=0.05, lw=0.6)
    for sp in ax.spines.values():
        sp.set_visible(False)

    fig.text(0.015, 0.965, f"{rep['site_name']} · 전일 나스닥 100 선물", fontsize=12.5, fontweight="bold", color=ink, va="top")
    fig.text(0.015, 0.915, f"미국 {rep['us_date_ko']} 거래분 · 한국시간 · % = {base['name']}({base['kst_full']}) 대비",
             fontsize=8.5, color=sub, va="top")
    fig.text(0.015, 0.025, f"H 고가 · L 저가 · C 클로즈(정산가) · E 마감({last['kst']}) · 검은 실선 = {base['short']} 0%",
             fontsize=7.5, color=sub, va="bottom")
    fig.subplots_adjust(left=0.02, right=0.98, top=0.86, bottom=0.11)

    # 라벨 자리 잡기 (픽셀 좌표, 사이트와 같은 방식)
    fig.canvas.draw()
    bb = ax.get_window_extent()
    to_px = lambda t, v: ax.transData.transform((mdates.date2num(_dt(t)), v))
    BW, BH = 96, 64   # 라벨 상자 크기(픽셀, dpi 180 기준)
    placed = []
    order = {"H": 0, "L": 1, "C": 2, "E": 3, "O": 9}
    for n, t_, v, c, d0 in sorted(pts, key=lambda p: order.get(p[0], 5)):
        px, py = to_px(t_, v)
        if d0 == 0:  # 주변 선이 덜 지나가는 쪽 (위=+1 픽셀 방향)
            i = min(range(len(ts)), key=lambda k: abs(ts[k] - t_))
            win = ys[max(0, i - 90): i + 90]
            d0 = -1 if (v - min(win)) >= (max(win) - v) else 1
        best = None
        for d in (d0, -d0):
            for dx in (0,):  # 선은 항상 수직: 라벨은 점 바로 위/아래
                for ln in range(30, 170, 24):
                    cx = min(max(px + dx, bb.x0 + BW / 2 + 2), bb.x1 - BW / 2 - 2)
                    cy = py + ln + BH / 2 if d < 0 else py - ln - BH / 2   # d<0 = 위(픽셀 y 증가)
                    if not (bb.y0 + BH / 2 <= cy <= bb.y1 - BH / 2 - 14):
                        continue
                    if all(abs(qx - cx) >= BW + 4 or abs(qy - cy) >= BH + 4 for qx, qy in placed):
                        best = (cx, cy)
                        break
                if best:
                    break
            if best:
                break
        if not best:
            best = (px, py + 40)
        placed.append(best)
        lx, ly = fig.transFigure.inverted().transform(best)
        ax.plot([_dt(t_)], [v], marker="o", ms=5.5, mfc="white", mec=c, mew=1.8, zorder=6)
        # 화살표는 점에서 수직으로 (라벨이 가장자리에서 밀려도 선은 점의 x 그대로)
        tail_y = best[1] - BH / 2 if best[1] > py else best[1] + BH / 2
        tx, ty = fig.transFigure.inverted().transform((px, tail_y))
        ax.annotate("", xy=(_dt(t_), v), xycoords="data", xytext=(tx, ty), textcoords="figure fraction",
                    arrowprops=dict(arrowstyle="-|>", color=c, lw=1.1, shrinkA=0, shrinkB=4), zorder=6)
        ax.annotate(n + chr(10) + _pct(v), xy=(lx, ly), xycoords="figure fraction",
                    xytext=(lx, ly), textcoords="figure fraction", ha="center", va="center",
                    fontsize=8.5, fontweight="bold", color=c, linespacing=1.1, zorder=7,
                    bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.92))
    fig.savefig(out, facecolor="white")
    plt.close(fig)
