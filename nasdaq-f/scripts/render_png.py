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


def render(rep: dict, out: Path) -> None:
    _korean_font()
    up, down = rep["colors"]["up"], rep["colors"]["down"]
    ink, sub, grid = "#1d2433", "#6b7385", "#eceef3"

    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=180)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    w = timedelta(minutes=1).total_seconds() / 86400 * 0.72
    xs, opens, highs, lows, closes = [], [], [], [], []
    for t, o, h, l, c in rep["bars"]:
        xs.append(mdates.date2num(_dt(t)))
        opens.append(o); highs.append(h); lows.append(l); closes.append(c)
    colors = [up if c >= o else down for o, c in zip(opens, closes)]
    ax.vlines(xs, lows, highs, colors=colors, linewidth=0.5)
    bottoms = [min(o, c) for o, c in zip(opens, closes)]
    heights = [max(abs(c - o), 0.25) for o, c in zip(opens, closes)]
    ax.bar(xs, heights, bottom=bottoms, width=w, color=colors, linewidth=0)

    # 나스닥 정규장 (옅게)
    reg = rep["regular"]
    ax.axvspan(_dt(reg["open_ts"]), _dt(reg["close_ts"]), color="#8a93a6", alpha=0.08, linewidth=0)
    ymin, ymax = min(lows), max(highs)
    pad = (ymax - ymin) * 0.08 or 1
    ax.set_ylim(ymin - pad, ymax + pad * 2.2)
    ax.text(_dt(reg["open_ts"]), ymax + pad * 1.9, f" 나스닥 정규장 {reg['open_kst']}~{reg['close_kst']}",
            fontsize=7.5, color=sub, va="top")

    # 기준 시각 세로선 + 기준가 가로 점선
    for r in rep["refs"]:
        x = _dt(r["target_ts"])
        ax.axvline(x, color=ink, linewidth=1.1, linestyle=(0, (4, 3)))
        ax.axhline(r["price"], color=ink, linewidth=0.6, alpha=0.35, linestyle=":")
        col = up if r["diff"] > 0 else down if r["diff"] < 0 else sub
        ax.text(x, ymax + pad * 1.3, f" {r['time']} {r['short']}\n {r['pct']:+.2f}%",
                fontsize=8.5, color=col, fontweight="bold", va="top")

    # 마지막 가격 점
    last = rep["last"]
    ax.plot([_dt(last["ts"])], [last["price"]], marker="o", markersize=4, color=ink)
    ax.annotate(f"마감 {last['price']:,.2f}", (_dt(last["ts"]), last["price"]),
                xytext=(-8, -16), textcoords="offset points", ha="right", fontsize=8, color=ink,
                bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.9))

    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=KST))
    ax.xaxis.set_major_locator(mdates.HourLocator(byhour=range(0, 24, 2), tz=KST))
    ax.set_xlim(_dt(rep["range"]["start_ts"]), _dt(rep["range"]["close_ts"]) + timedelta(minutes=10))
    ax.yaxis.tick_right()
    ax.tick_params(colors=sub, labelsize=8, length=0)
    ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
    ax.grid(True, color=grid, linewidth=0.7)
    for sp in ax.spines.values():
        sp.set_visible(False)

    fig.text(0.015, 0.965, f"{rep['site_name']} · {rep['ticker_name']} 1분봉", fontsize=12.5,
             fontweight="bold", color=ink, va="top")
    fig.text(0.015, 0.915, f"미국 {rep['us_date_ko']} 거래분 · 시간은 한국시간 · {rep['ticker']} 야후 1분봉 · 마감 {rep['last']['price']:,.2f}",
             fontsize=8.5, color=sub, va="top")
    fig.subplots_adjust(left=0.02, right=0.92, top=0.86, bottom=0.07)
    fig.savefig(out, facecolor="white")
    plt.close(fig)
