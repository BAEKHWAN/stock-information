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
    """차트는 모두 '0% 기준(chart_base_kst, 기본 전일 종가) 대비 %'로 그린다. 지수 숫자는 넣지 않는다."""
    _korean_font()
    up, down = rep["colors"]["up"], rep["colors"]["down"]
    ink, sub, grid, base_red = "#1d2433", "#6b7385", "#eceef3", "#e0313b"
    B = rep["base"]["price"]

    def P(v: float) -> float:
        return (v / B - 1) * 100

    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=180)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    w = timedelta(minutes=1).total_seconds() / 86400 * 0.72
    # 전날 클로즈 뒤 봉(tail)이 주말 등으로 멀리 떨어져 있으면 세션 시작 1시간 전 자리로 당겨 그림
    start_ts = rep["range"]["start_ts"]
    tail_ts = [r[0] for r in rep["bars"] if r[0] < start_ts]
    shift = 0
    if tail_ts and start_ts - tail_ts[-1] > 3 * 3600:
        shift = (start_ts - 3600 - 60) - tail_ts[-1]
    xs, opens, highs, lows, closes = [], [], [], [], []
    for t, o, h, l, c in rep["bars"]:
        xs.append(mdates.date2num(_dt(t + (shift if t < start_ts else 0))))
        opens.append(P(o)); highs.append(P(h)); lows.append(P(l)); closes.append(P(c))
    colors = [up if c >= o else down for o, c in zip(opens, closes)]
    ax.vlines(xs, lows, highs, colors=colors, linewidth=0.5)
    bottoms = [min(o, c) for o, c in zip(opens, closes)]
    ymin, ymax = min(lows + [0]), max(highs + [0])
    heights = [max(abs(c - o), (ymax - ymin) / 900) for o, c in zip(opens, closes)]
    ax.bar(xs, heights, bottom=bottoms, width=w, color=colors, linewidth=0)

    # 나스닥 정규장 (옅게)
    reg = rep["regular"]
    ax.axvspan(_dt(reg["open_ts"]), _dt(reg["close_ts"]), color="#8a93a6", alpha=0.08, linewidth=0)
    pad = (ymax - ymin) * 0.08 or 0.1
    ax.set_ylim(ymin - pad, ymax + pad * 2.4)
    ax.text(_dt(reg["open_ts"]), ymin - pad * 0.6, f" 나스닥 정규장 {reg['open_kst']}~{reg['close_kst']}",
            fontsize=7.5, color=sub, va="center")

    # 가로선: 시가 0%(빨강), 고가·저가, 종가, 기준 시각 값
    hi, lo, last = rep["high"], rep["low"], rep["last"]
    base = rep["base"]
    marks = [(0.0, f"{base['short']} 0%", base_red, "base"),
             (hi["base_pct"], f"고가 {_pct(hi['base_pct'])}", up, "hl"),
             (lo["base_pct"], f"저가 {_pct(lo['base_pct'])}", down, "hl"),
             (last["base_pct"], f"마감({last['kst']}) {_pct(last['base_pct'])}", ink, "last")]
    st = rep.get("settle")
    if st:
        marks.append((st["base_pct"], f"클로즈 {_pct(st['base_pct'])}", "#7c3aed", "hl"))
    if base.get("mode") != "session" and "open" in rep:
        marks.append((rep["open"]["base_pct"], f"시가 {_pct(rep['open']['base_pct'])}", "#b45309", "hl"))
    # 15:30·20:00 가로 기준선 (오른쪽 라벨 없음)
    for r in rep["refs"]:
        ax.axhline(r["base_pct"], color=ink, linewidth=0.7, linestyle=(0, (4, 3)), alpha=0.55, zorder=1)
    style = {"base": dict(lw=1.6, ls="-"), "hl": dict(lw=0.8, ls=":"), "last": dict(lw=0.8, ls="-"),
             "ref": dict(lw=0.7, ls=(0, (4, 3)))}
    for v, _, col, kind in marks:
        ax.axhline(v, color=col, linewidth=style[kind]["lw"], linestyle=style[kind]["ls"],
                   alpha=1 if kind in ("base", "hl") else 0.55, zorder=1)

    # 고가·저가 표시
    ax.plot([_dt(hi["ts"])], [hi["base_pct"]], marker="v", markersize=5, color=up, zorder=4)
    ax.plot([_dt(lo["ts"])], [lo["base_pct"]], marker="^", markersize=5, color=down, zorder=4)

    # 기준 시각 세로선 (글씨도 시가 대비 %)
    for i, r in enumerate(rep["refs"]):
        x = _dt(r["target_ts"])
        ax.axvline(x, color=ink, linewidth=1.1, linestyle=(0, (4, 3)))
        col = up if r["base_pct"] > 0 else down if r["base_pct"] < 0 else sub
        ax.text(x, ymax + pad * (2.1 - i * 0.75), f" {r['time']} {_pct(r['base_pct'])}",
                fontsize=8.5, color=col, fontweight="bold", va="top")

    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=KST))
    ax.xaxis.set_major_locator(mdates.HourLocator(byhour=range(0, 24, 2), tz=KST))
    # 이번 클로즈(정산 시각) 세로선
    if st:
        sx = _dt(st["ts"])
        ax.axvline(sx, color="#7c3aed", linewidth=1.1, linestyle=(0, (4, 3)))
        ax.text(sx, ymax + pad * (2.1 - len(rep["refs"]) * 0.75), f"{st['kst']} 클로즈 {_pct(st['base_pct'])} ",
                fontsize=8.5, color="#7c3aed", fontweight="bold", va="top", ha="right")
    # 맨 왼쪽 = 전일 클로즈 지점(0%)
    x_left = mdates.num2date(xs[0], tz=KST) if xs else _dt(start_ts)
    if base.get("mode") == "prev_close":
        bx = _dt(base["ts"] + shift) if tail_ts else x_left - timedelta(minutes=30)
        ax.plot([bx], [0], marker="o", markersize=4, color=base_red, zorder=5)
        x_left = min(x_left, bx)
    ax.set_xlim(x_left - timedelta(minutes=10), _dt(rep["range"]["close_ts"]) + timedelta(minutes=10))
    ax.tick_params(colors=sub, labelsize=8, length=0)
    ax.yaxis.set_major_formatter(matplotlib.ticker.NullFormatter())  # 축 숫자 숨김 (0%는 기준 라벨)
    ax.grid(True, color=grid, linewidth=0.7)
    for sp in ax.spines.values():
        sp.set_visible(False)

    fig.text(0.015, 0.965, f"{rep['site_name']} · {rep['ticker_name']} 1분봉", fontsize=12.5,
             fontweight="bold", color=ink, va="top")
    fig.text(0.015, 0.915, f"미국 {rep['us_date_ko']} 거래분 · 한국시간 · % = {base['name']}({base['kst_full']}) 대비",
             fontsize=8.5, color=sub, va="top")
    fig.subplots_adjust(left=0.02, right=0.86, top=0.86, bottom=0.07)

    # 오른쪽 라벨: 값 높이에 두고, 겹치면 위아래로 밀기 (픽셀 단위)
    fig.canvas.draw()
    gap = 9.5 / 72 * fig.dpi * 1.45
    y0, y1 = ax.get_window_extent().y0, ax.get_window_extent().y1
    items = sorted(([ax.transData.transform((0, v))[1], txt, col, kind] for v, txt, col, kind in marks),
                   key=lambda m: m[0])
    for i in range(len(items)):
        items[i][0] = max(items[i][0], y0 + gap / 2, items[i - 1][0] + gap if i else -1e9)
    for i in range(len(items) - 1, -1, -1):
        cap = y1 - gap / 2 if i == len(items) - 1 else items[i + 1][0] - gap
        items[i][0] = min(items[i][0], cap)
    x_fig = ax.get_window_extent().x1 + 6
    for y, txt, col, kind in items:
        fx, fy = fig.transFigure.inverted().transform((x_fig, y))
        solid = kind in ("base", "last")
        fig.text(fx, fy, txt, fontsize=8, fontweight="bold", va="center", ha="left",
                 color="white" if solid else col,
                 bbox=dict(boxstyle="round,pad=0.28", fc=col if solid else "white",
                           ec=col, lw=0.8))
    fig.savefig(out, facecolor="white")
    plt.close(fig)
