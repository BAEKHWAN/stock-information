"""매일 아침 실행 입구.

1) 가장 최근에 끝난 미국 거래일을 고른다 (월요일 아침이면 금요일 밤 거래분)
2) 야후 NQ=F 1분봉을 받아 15:30·20:00 기준 등락을 계산한다
3) data/latest.json, data/archive/<날짜>.json, index.html, chart.png 를 만든다

사용법:
  python scripts/make_report.py                 # 자동으로 날짜 고르기
  python scripts/make_report.py --date 2026-11-27   # 미국 거래일 직접 지정
"""
from __future__ import annotations

import argparse
import json
import sys
import time as _time
from datetime import date, datetime, timedelta

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import nqf  # noqa: E402
from nqf import ROOT, UTC  # noqa: E402

MIN_BARS = 30  # 이보다 적으면 그날은 거래가 없었다(휴장)고 본다


def fetch_for(us_date: date, s: dict, z: nqf.Zones, now_utc: datetime):
    start = nqf.chart_start_utc(us_date, s, z)
    close = nqf.session_close_utc(us_date, s, z)
    # 기준 시각 봉이 비었을 때 앞 봉을 찾을 수 있도록 며칠 앞부터 받는다 (1분봉은 최근 7일까지만)
    look_from = max(start - timedelta(days=4), now_utc - timedelta(days=7) + timedelta(hours=1))
    return nqf.fetch_bars(s["ticker"], look_from, close)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="미국 거래일 YYYY-MM-DD (생략하면 자동)")
    ap.add_argument("--no-wait", action="store_true", help="마감 직후 데이터가 덜 왔을 때 기다리지 않기")
    args = ap.parse_args()

    s = nqf.load_settings()
    z = nqf.Zones.from_settings(s)
    now = datetime.now(UTC)
    notices: list[str] = []

    us_date = date.fromisoformat(args.date) if args.date else nqf.latest_finished_session(now, s, z)
    print(f"[1/4] 대상 미국 거래일: {us_date} ({nqf.kdate(us_date)})")

    all_bars = fetch_for(us_date, s, z, now)
    bars = nqf.window(all_bars, us_date, s, z)

    # 마감 직후라 야후 데이터(약 10분 지연)가 덜 왔으면 잠깐 기다렸다 다시 받기
    close = nqf.session_close_utc(us_date, s, z)
    retry = s.get("fetch_retry", {})
    tries = 0
    while (not args.no_wait and not args.date and len(bars) >= MIN_BARS
           and bars.index[-1].to_pydatetime() < close - timedelta(minutes=3)
           and now < close + timedelta(minutes=45)
           and not nqf.us_holiday_name(us_date)
           and tries < int(retry.get("times", 0))):
        tries += 1
        wait = int(retry.get("wait_seconds", 120))
        print(f"      마지막 봉이 아직 {nqf.kfmt(bars.index[-1].to_pydatetime(), z)} 이라 {wait}초 뒤 다시 받아요 ({tries})")
        _time.sleep(wait)
        now = datetime.now(UTC)
        all_bars = fetch_for(us_date, s, z, now)
        bars = nqf.window(all_bars, us_date, s, z)

    # 거래가 거의 없으면(휴장) 직전 거래일로
    if len(bars) < MIN_BARS:
        hol = nqf.us_holiday_name(us_date)
        prev = nqf.previous_weekday(us_date)
        why = f"'{hol}' 휴장" if hol else "휴장(거래 없음)"
        notices.append(f"{us_date.month}/{us_date.day}({nqf.WEEKDAY_KO[us_date.weekday()]})은 미국 {why}이라 선물 거래 기록이 없어요. "
                       f"직전 거래일 {nqf.kdate(prev)} 기록을 보여 드려요.")
        print(f"      {us_date} 봉 {len(bars)}개 → 휴장으로 보고 {prev}로 바꿔요")
        us_date = prev
        all_bars = fetch_for(us_date, s, z, now)
        bars = nqf.window(all_bars, us_date, s, z)
        if len(bars) < MIN_BARS:
            print("✘ 직전 거래일 데이터도 없어요. 야후 연결을 확인해 주세요.")
            return 2

    # 월요일 아침(또는 주말을 건너뛴 경우) 안내
    kst_today = now.astimezone(z.kr).date()
    if not args.date and (kst_today - us_date).days > 1:
        if kst_today.weekday() == 0 and us_date.weekday() == 4:
            notices.insert(0, "월요일 아침이라 지난 금요일 밤(한국시간) 거래분을 보여 드려요.")
        else:
            notices.insert(0, f"가장 최근에 끝난 거래일인 {nqf.kdate(us_date)} 기록이에요.")

    print(f"[2/4] 1분봉 {len(bars)}개 받음 · 마지막 봉 한국시간 {nqf.kfmt(bars.index[-1].to_pydatetime(), z, '%m/%d %H:%M')}")
    daily = nqf.fetch_daily_close(s["ticker"], us_date - timedelta(days=10), us_date)
    rep = nqf.build_report(us_date, all_bars, s, z, now, notices, daily=daily)

    data_dir = ROOT / "data"
    (data_dir / "archive").mkdir(parents=True, exist_ok=True)
    payload = json.dumps(rep, ensure_ascii=False, separators=(",", ":"))
    (data_dir / "latest.json").write_text(payload, encoding="utf-8")
    (data_dir / "archive" / f"{us_date.isoformat()}.json").write_text(payload, encoding="utf-8")
    # 야후에서 받은 원본 1분봉 (최근 7일만 받을 수 있어서 따로 보관, 시간은 UTC)
    raw = all_bars.copy()
    raw.index.name = "time_utc"
    raw.to_csv(data_dir / "archive" / f"{us_date.isoformat()}.raw.csv", float_format="%.2f")

    tpl = (ROOT / "templates" / "index.template.html").read_text(encoding="utf-8")
    safe = payload.replace("</", "<\\/")
    html = (tpl.replace("/*__DATA__*/null", safe)
               .replace("__SITE_NAME__", s["site_name"])
               .replace("__PAGE_TITLE__", s["page_title"])
               .replace("__SITE_URL__", s["site_url"]))
    (ROOT / "index.html").write_text(html, encoding="utf-8")
    print("[3/4] data/latest.json · index.html 저장")

    import render_png
    render_png.render(rep, ROOT / "chart.png")
    print("[4/4] chart.png 저장")

    print("—" * 30)
    print(rep["conclusion"])
    for r in rep["refs"]:
        print(f"  {r['label']} {r['time']} 값 {r['price']:,.2f} vs {rep['base']['name']}({rep['base']['kst_full']}) {rep['base']['price']:,.2f} "
              f"= {r['diff']:+,.2f}pt ({r['pct']:+.2f}%) [{r['used']}]")
    if rep.get("settle"):
        st = rep["settle"]
        print(f"  클로즈 {st['kst']} {st['price']:,.2f} ({st['source']}) → 마감 {rep['last']['price']:,.2f} = {st['to_last_pct']:+.2f}%")
    if rep.get("prev_tail"):
        pt = rep["prev_tail"]
        print(f"  전일 클로즈 {pt['settle']:,.2f} → 전일 마감 {pt['last']:,.2f} = {pt['pct']:+.2f}%")
    for n in rep["notices"]:
        print("  ※", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
