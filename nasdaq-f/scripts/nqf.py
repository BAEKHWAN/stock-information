"""나스닥100 선물 아침 차트 — 핵심 계산.

- 거래일 판단 (서머타임은 zoneinfo가 자동 처리)
- 야후 1분봉 받기 (yfinance)
- 기준 시각(15:30, 20:00 등) 기준가와 마감가 비교
설정값은 모두 my-settings.json 에서 읽는다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
UTC = timezone.utc
WEEKDAY_KO = "월화수목금토일"

HOLIDAY_KO = {
    "New Year's Day": "새해 첫날",
    "Martin Luther King Jr. Day": "마틴 루터 킹 데이",
    "Washington's Birthday": "대통령의 날",
    "Good Friday": "성금요일",
    "Memorial Day": "메모리얼 데이",
    "Juneteenth National Independence Day": "준틴스(노예해방 기념일)",
    "Independence Day": "독립기념일",
    "Labor Day": "노동절",
    "Thanksgiving Day": "추수감사절",
    "Christmas Day": "크리스마스",
}


def load_settings() -> dict:
    with open(ROOT / "my-settings.json", encoding="utf-8") as f:
        return json.load(f)


def hm(text: str) -> time:
    h, m = text.split(":")
    return time(int(h), int(m))


@dataclass
class Zones:
    kr: ZoneInfo
    us: ZoneInfo

    @classmethod
    def from_settings(cls, s: dict) -> "Zones":
        return cls(ZoneInfo(s["kr_timezone"]), ZoneInfo(s["us_timezone"]))


def at(d: date, hhmm: str, tz: ZoneInfo) -> datetime:
    """d 날짜의 hh:mm (tz 기준) → UTC 시각."""
    return datetime.combine(d, hm(hhmm), tzinfo=tz).astimezone(UTC)


def session_open_utc(us_date: date, s: dict, z: Zones) -> datetime:
    """선물 거래 세션 시작 = 전날(미국 동부) 18:00. 월요일 세션은 일요일 18:00에 시작."""
    return at(us_date - timedelta(days=1), s.get("futures_open_et", "18:00"), z.us)


def kst_point(us_date: date, value: str, s: dict, z: Zones) -> datetime:
    """설정값 'session' 이면 세션 시작, 'HH:MM' 이면 그 날짜 한국시간."""
    if value == "session":
        return session_open_utc(us_date, s, z)
    return at(us_date, value, z.kr)


def chart_start_utc(us_date: date, s: dict, z: Zones) -> datetime:
    return kst_point(us_date, s.get("chart_start_kst", "session"), s, z)


def base_label(us_date: date, s: dict, z: Zones) -> str:
    """0% 기준 시각을 한국시간 'HH:MM' 으로."""
    return kst_point(us_date, s.get("chart_base_kst", s.get("chart_start_kst", "session")), s, z)         .astimezone(z.kr).strftime("%H:%M")


def session_close_utc(us_date: date, s: dict, z: Zones) -> datetime:
    return at(us_date, s["futures_close_et"], z.us)


def latest_finished_session(now_utc: datetime, s: dict, z: Zones) -> date:
    """지금 기준으로 가장 최근에 '마감까지 끝난' 미국 평일 거래일."""
    d = now_utc.astimezone(z.us).date()
    for _ in range(10):
        if d.weekday() < 5 and session_close_utc(d, s, z) <= now_utc:
            return d
        d -= timedelta(days=1)
    raise RuntimeError("최근 거래일을 찾지 못했어요")


def previous_weekday(d: date) -> date:
    d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def us_holiday_name(d: date) -> str | None:
    try:
        import holidays

        name = holidays.financial_holidays("NYSE", years=d.year).get(d)
    except Exception:
        return None
    if not name:
        return None
    return HOLIDAY_KO.get(name, name)


def fetch_bars(ticker: str, start_utc: datetime, end_utc: datetime) -> pd.DataFrame:
    """야후 1분봉. 인덱스는 UTC, 열은 open/high/low/close/volume. [start, end) 범위."""
    import yfinance as yf

    df = yf.Ticker(ticker).history(
        start=start_utc - timedelta(minutes=5),
        end=end_utc + timedelta(minutes=2),
        interval="1m",
        prepost=True,
        auto_adjust=False,
        actions=False,
    )
    if df is None or df.empty:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    df = df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]
    df.index = pd.to_datetime(df.index).tz_convert("UTC")
    df = df[(df.index >= start_utc) & (df.index < end_utc)]
    df = df.dropna(subset=["open", "high", "low", "close"])
    return df.sort_index()


def fetch_daily_close(ticker: str, d_from: date, d_to: date) -> dict:
    """야후 일봉 Close (선물은 거래일별 정산가). {미국 거래일: 값}"""
    import yfinance as yf

    try:
        df = yf.Ticker(ticker).history(start=d_from.isoformat(), end=(d_to + timedelta(days=2)).isoformat(),
                                       interval="1d", auto_adjust=False, actions=False)
    except Exception:
        return {}
    if df is None or df.empty:
        return {}
    return {pd.Timestamp(i).date(): float(c) for i, c in zip(df.index, df["Close"]) if pd.notna(c)}


def settlement(us_date: date, all_bars: pd.DataFrame, daily: dict, s: dict, z: Zones,
               session_last: float | None = None) -> dict | None:
    """us_date 세션의 클로즈(정산가, 미국 동부 settle_et).
    야후 일봉 Close 를 쓰고, 없거나 '마지막 거래가'와 같아 아직 정산 전으로 보이면 1분봉 정산 직전 봉 종가로 대신한다."""
    ts = at(us_date, s.get("settle_et", "16:00"), z.us)
    before = all_bars[all_bars.index < ts]
    bar_close = float(before["close"].iloc[-1]) if not before.empty else None
    bar_ts = before.index[-1].to_pydatetime() if not before.empty else None
    after = all_bars[all_bars.index >= ts]
    bar_open = float(after["open"].iloc[0]) if not after.empty else None
    val, src = daily.get(us_date), "daily"
    if val is None or (session_last is not None and abs(val - session_last) < 1e-9 and bar_close is not None):
        val, src = bar_close, "bar"
    if val is None:
        return None
    return {"price": round(val, 2), "ts": int(ts.timestamp()), "kst": kfmt(ts, z),
            "kst_full": kfmt(ts, z, "%m/%d %H:%M"), "source": src,
            "bar_close": bar_close, "bar_open": bar_open,
            "bar_kst": kfmt(bar_ts, z) if bar_ts else None}


def kfmt(dt_utc: datetime, z: Zones, fmt: str = "%H:%M") -> str:
    return dt_utc.astimezone(z.kr).strftime(fmt)


def josa(word: str, with_batchim: str, without: str) -> str:
    """받침 유무에 맞는 조사 (예: 선물+은, 지수+는)."""
    ch = word.strip()[-1]
    if "가" <= ch <= "힣":
        return word + (with_batchim if (ord(ch) - 0xAC00) % 28 else without)
    return word + with_batchim


def kdate(d: date) -> str:
    return f"{d.month}월 {d.day}일({WEEKDAY_KO[d.weekday()]})"


def window(bars: pd.DataFrame, us_date: date, s: dict, z: Zones) -> pd.DataFrame:
    """차트에 그릴 구간: 한국시간 chart_start ~ 선물 마감."""
    start_utc = chart_start_utc(us_date, s, z)
    close_utc = session_close_utc(us_date, s, z)
    return bars[(bars.index >= start_utc) & (bars.index < close_utc)]


def build_report(us_date: date, all_bars: pd.DataFrame, s: dict, z: Zones,
                 now_utc: datetime, notices: list[str] | None = None, daily: dict | None = None) -> dict:
    """1분봉과 설정으로 화면·텔레그램에 쓸 숫자를 모두 만든다.
    all_bars 에는 기준 시각 봉이 비었을 때를 대비해 앞 거래일 봉까지 들어 있다."""
    notices = list(notices or [])
    close_utc = session_close_utc(us_date, s, z)
    start_utc = chart_start_utc(us_date, s, z)
    bars = window(all_bars, us_date, s, z)

    last_ts = bars.index[-1].to_pydatetime()
    last = float(bars["close"].iloc[-1])
    # 정상이라면 마지막 봉은 마감 1분 전(16:59 ET). 30분 넘게 이르면 조기 마감으로 본다.
    early_close = last_ts < close_utc - timedelta(minutes=30)
    holiday = us_holiday_name(us_date)

    refs = []
    for r in s["references_kst"]:
        target = at(us_date, r["time"], z.kr)
        before = all_bars[all_bars.index <= target]
        if before.empty:
            row_ts, used = bars.index[0], "after"
            price = float(bars["close"].iloc[0])
        else:
            row_ts = before.index[-1]
            gap = target - row_ts.to_pydatetime()
            used = "exact" if gap == timedelta(0) else ("previous" if gap <= timedelta(minutes=10) else "stale")
            price = float(before["close"].iloc[-1])
        row_ts = row_ts.to_pydatetime()
        diff = last - price
        pct = diff / price * 100 if price else 0.0
        note = ""
        if used == "previous":
            note = f"{r['time']} 봉이 비어 있어 바로 앞 {kfmt(row_ts, z)} 봉 종가를 썼어요."
        elif used == "stale":
            note = (f"{r['time']} 앞뒤로 야후 1분봉이 비어 있어, 가장 가까운 앞 봉인 "
                    f"{kfmt(row_ts, z, '%m/%d %H:%M')} 종가를 썼어요. 이 기준은 참고만 하세요.")
            notices.append(f"{r['label']}({r['time']}) 무렵 야후 1분봉이 비어 있어요. "
                           f"가장 가까운 앞 봉({kfmt(row_ts, z, '%m/%d %H:%M')}) 값으로 계산했어요.")
        elif used == "after":
            note = f"{r['time']} 이전 봉이 없어 첫 봉({kfmt(row_ts, z)}) 종가를 썼어요."
        refs.append({
            "time": r["time"], "label": r["label"], "short": r["short"],
            "target_ts": int(target.timestamp()),
            "bar_ts": int(row_ts.timestamp()), "bar_kst": kfmt(row_ts, z),
            "used": used, "note": note,
            "price": round(price, 2), "diff": round(diff, 2), "pct": round(pct, 2),
        })

    # 구간별 움직임 (기준1 → 기준2 → 마감)
    segments = []
    points = [(f"{r['short']}({r['time']})", r["price"]) for r in refs] + [("마감", last)]
    for (a_name, a), (b_name, b) in zip(points, points[1:]):
        segments.append({"from": a_name, "to": b_name, "diff": round(b - a, 2),
                         "pct": round((b - a) / a * 100 if a else 0, 2)})

    # 차트 0% 기준 (my-settings.json chart_base_kst)
    #  "prev_close" = 전날 클로즈(정산가, 미국 동부 settle_et=16:00 / 한국 겨울 06:00·여름 05:00)
    #  "session" = 세션 첫 봉 시가, "HH:MM" = 그 한국시간 봉 시가
    daily = daily or {}
    base_mode = s.get("chart_base_kst", "prev_close")
    sess_open = session_open_utc(us_date, s, z)
    first_ts = bars.index[0].to_pydatetime()
    open_price = float(bars["open"].iloc[0])
    base_note = ""
    base_row_ts = None
    prev_date = max([d for d in daily if d < us_date], default=previous_weekday(us_date))
    prev_settle = settlement(prev_date, all_bars, daily, s, z)
    tail = all_bars.iloc[0:0]
    if base_mode == "prev_close" and prev_settle:
        base_price = prev_settle["price"]
        base_row_ts = datetime.fromtimestamp(prev_settle["ts"], UTC)
        base_name, base_short = "전일 클로즈", "전일 클로즈"
        if prev_settle["source"] == "daily":
            base_note = (f"0% 기준은 야후 일봉의 {prev_date.month}/{prev_date.day} 정산가(Close) {base_price:,.2f}예요. "
                         f"1분봉 {prev_settle['bar_kst']} 종가({prev_settle['bar_close']:,.2f})"
                         + (f"·{prev_settle['kst']} 시가({prev_settle['bar_open']:,.2f})" if prev_settle['bar_open'] else "")
                         + "와 조금 다를 수 있어요. 정산가는 마감 직전 짧은 구간의 평균으로 정해져요.")
        else:
            base_note = (f"야후 일봉 정산가가 없어 1분봉 {prev_settle['bar_kst']} 종가를 전일 클로즈로 썼어요 (정산가와 조금 다를 수 있어요).")
        # 전날 클로즈 뒤 ~ 전날 세션 마감까지의 봉 (차트 왼쪽에 함께 그림)
        tail = all_bars[(all_bars.index >= base_row_ts) & (all_bars.index < sess_open)]
    elif base_mode == "prev_close":
        base_mode = "session"
        notices.append("전일 클로즈 값을 받지 못해 세션 첫 봉 시가를 0%로 썼어요.")
    if base_row_ts is None:
        base_target = kst_point(us_date, base_mode, s, z)
        after = bars[bars.index >= base_target]
        base_row_ts = (after.index[0] if not after.empty else bars.index[0]).to_pydatetime()
        base_price = float(bars.loc[bars.index == base_row_ts, "open"].iloc[0])
        base_name = f"{kfmt(base_row_ts, z)} 시가"
        base_short = "시가"

    # 이번 세션 클로즈(정산가) → 마감, 전날 클로즈 → 전날 마감
    cur_settle = settlement(us_date, all_bars, daily, s, z, session_last=last)
    if cur_settle and cur_settle["ts"] > int(last_ts.timestamp()):
        cur_settle = None  # 조기 마감 등으로 정산 시각 전에 거래가 끝난 날
    if cur_settle:
        cur_settle["to_last_diff"] = round(last - cur_settle["price"], 2)
        cur_settle["to_last_pct"] = round((last / cur_settle["price"] - 1) * 100, 2)
        if cur_settle["source"] == "bar":
            notices.append(f"이번 클로즈(정산가)가 아직 야후 일봉에 없어 1분봉 {cur_settle['bar_kst']} 종가로 대신했어요.")
    prev_tail = None
    if prev_settle and not tail.empty:
        pl = float(tail["close"].iloc[-1])
        prev_tail = {"settle": prev_settle["price"], "settle_kst": prev_settle["kst_full"],
                     "last": round(pl, 2), "last_kst": kfmt(tail.index[-1].to_pydatetime(), z, "%m/%d %H:%M"),
                     "diff": round(pl - prev_settle["price"], 2),
                     "pct": round((pl / prev_settle["price"] - 1) * 100, 2)}

    def bpct(v: float) -> float:
        return round((v / base_price - 1) * 100, 2) if base_price else 0.0

    # 카드·텔레그램 숫자 = 기준 시각 값이 시가보다 얼마나 높/낮은지 (BH 요청, 2026-12-01)
    # 예전 방식(그 시각 → 마감 등락)은 close_diff/close_pct 로 남겨 둔다.
    for r in refs:
        r["close_diff"], r["close_pct"] = r["diff"], r["pct"]
        r["base_pct"] = bpct(r["price"])
        r["pct"] = r["base_pct"]
        r["diff"] = round(r["price"] - base_price, 2)

    hi_ts = bars["high"].idxmax().to_pydatetime()
    lo_ts = bars["low"].idxmin().to_pydatetime()

    reg_open = at(us_date, s["us_regular_session_et"][0], z.us)
    reg_close = at(us_date, s["us_regular_session_et"][1], z.us)
    dst = bool(datetime.combine(us_date, time(12), tzinfo=z.us).dst())

    if holiday:
        notices.append(f"이날({us_date.month}/{us_date.day}) 미국 증시는 '{holiday}' 휴장이었어요. "
                       "선물만 짧게 거래돼서 평소보다 움직임이 작을 수 있어요.")
    elif early_close:
        notices.append(f"이날({us_date.month}/{us_date.day})은 미국 단축 거래일(조기 마감)이라 선물 마지막 봉이 "
                       f"한국시간 {kfmt(last_ts, z)}(미국 동부 {last_ts.astimezone(z.us):%H:%M})이에요. 이 봉 종가를 마감가로 썼어요.")

    up_n = sum(1 for r in refs if r["diff"] > 0)
    dn_n = sum(1 for r in refs if r["diff"] < 0)
    if up_n == len(refs):
        mood, mood_word = "up", f"{base_short}보다 높음"
    elif dn_n == len(refs):
        mood, mood_word = "down", f"{base_short}보다 낮음"
    elif up_n == 0 and dn_n == 0:
        mood, mood_word = "flat", f"{base_short}와 같음"
    else:
        mood, mood_word = "mixed", "기준에 따라 엇갈림"

    def move(r, last_one: bool) -> str:
        who = f"{r['short']}({r['time']})에"
        if r["diff"] > 0:
            return f"{who} {abs(r['pct']):.2f}% " + ("높았어요" if last_one else "높았고")
        if r["diff"] < 0:
            return f"{who} {abs(r['pct']):.2f}% " + ("낮았어요" if last_one else "낮았고")
        return f"{who} " + ("같았어요" if last_one else "같았고")

    parts = [move(r, i == len(refs) - 1) for i, r in enumerate(refs)]
    conclusion = (josa(s["ticker_name"], "은", "는") + f" {base_name}보다 " + ", ".join(parts) + ".")

    close_kst_date = last_ts.astimezone(z.kr).date()
    draw = bars  # 차트는 세션 첫 봉(한국 08:00/여름 07:00)부터 (BH 요청). 전날 클로즈 뒤 봉은 표의 숫자로만
    bar_rows = [[int(ts.timestamp()), round(float(o), 2), round(float(h), 2), round(float(l), 2), round(float(c), 2)]
                for ts, o, h, l, c in zip(draw.index, draw["open"], draw["high"], draw["low"], draw["close"])]

    return {
        "site_name": s["site_name"], "page_title": s["page_title"], "site_url": s["site_url"],
        "ticker": s["ticker"], "ticker_name": s["ticker_name"], "colors": s["colors"],
        "us_date": us_date.isoformat(),
        "us_date_ko": kdate(us_date),
        "kst_start": start_utc.astimezone(z.kr).strftime("%Y-%m-%d %H:%M"),
        "kst_close_ko": f"{kdate(close_kst_date)} {kfmt(last_ts, z)}",
        "dst": dst,
        "holiday": holiday, "early_close": early_close,
        "range": {"start_ts": int(start_utc.timestamp()), "close_ts": int(close_utc.timestamp())},
        "regular": {"open_ts": int(reg_open.timestamp()), "close_ts": int(reg_close.timestamp()),
                    "open_kst": kfmt(reg_open, z), "close_kst": kfmt(reg_close, z)},
        "futures_close_kst": kfmt(close_utc, z),
        "last": {"price": round(last, 2), "ts": int(last_ts.timestamp()), "kst": kfmt(last_ts, z),
                 "base_pct": bpct(last)},
        "high": {"price": round(float(bars["high"].max()), 2), "kst": kfmt(hi_ts, z),
                 "ts": int(hi_ts.timestamp()), "base_pct": bpct(float(bars["high"].max()))},
        "low": {"price": round(float(bars["low"].min()), 2), "kst": kfmt(lo_ts, z),
                "ts": int(lo_ts.timestamp()), "base_pct": bpct(float(bars["low"].min()))},
        "base": {"price": round(base_price, 2), "ts": int(base_row_ts.timestamp()),
                 "kst": kfmt(base_row_ts, z), "kst_full": kfmt(base_row_ts, z, "%m/%d %H:%M"),
                 "mode": base_mode, "name": base_name, "short": base_short, "note": base_note},
        "settle": (dict(cur_settle, base_pct=bpct(cur_settle["price"])) if cur_settle else None),
        "prev_tail": prev_tail,
        "tail_count": len(tail),
        "open": {"price": round(open_price, 2), "ts": int(first_ts.timestamp()), "kst": kfmt(first_ts, z),
                 "base_pct": bpct(open_price)},
        "refs": refs, "segments": segments,
        "mood": mood, "mood_word": mood_word, "conclusion": conclusion,
        "notices": notices,
        "bar_count": len(bars),
        "generated_kst": now_utc.astimezone(z.kr).strftime("%Y-%m-%d %H:%M"),
        "bars": bar_rows,
    }
