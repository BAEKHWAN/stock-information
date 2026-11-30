"""텔레그램으로 '한 줄 결론 + 두 기준 등락 + 차트 그림 + 사이트 주소'를 보낸다.

비밀 값은 환경 변수(.env 또는 GitHub Secrets)에서만 읽고, 절대 화면에 찍지 않는다.
  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

사용법:
  python scripts/send_telegram.py            # data/latest.json + chart.png 보내기
  python scripts/send_telegram.py --check    # 값이 들어 있는지만 확인 (값은 안 보여 줌)
  python scripts/send_telegram.py --fail "이유"   # 실패 알림 한 줄 보내기
"""
from __future__ import annotations

import argparse
import html
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env() -> tuple[str, str]:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env", override=False)
    except Exception:
        pass
    return os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT_ID", "").strip()


def scrub(text: str, token: str) -> str:
    """오류 문구에 토큰이 섞여 나오지 않게 지운다."""
    return text.replace(token, "***") if token else text


def sgn(v: float) -> str:
    return ("+" if v > 0 else "−" if v < 0 else "±") + f"{abs(v):,.2f}"


def caption(rep: dict) -> str:
    e = html.escape
    day = rep["us_date_ko"].split("일")[0].replace("월 ", "/") + "(" + rep["us_date_ko"].split("(")[1]
    lines = [f"<b>📊 {e(rep['ticker_name'])} · {e(day)} 거래분 — {e(rep['mood_word'])}</b>",
             e(rep["conclusion"]), ""]
    for r in rep["refs"]:
        icon = "🔴" if r["diff"] > 0 else "🔵" if r["diff"] < 0 else "⚪"
        lines.append(f"{icon} {r['time']} {e(r['short'])} · {e(rep['base']['name'])} 대비 <b>{sgn(r['pct'])}%</b> ({sgn(r['diff'])}pt)")
    st = rep.get("settle")
    if st:
        icon = "🔴" if st["to_last_diff"] > 0 else "🔵" if st["to_last_diff"] < 0 else "⚪"
        lines.append(f"{icon} 클로즈({st['kst']}) → 마감({rep['last']['kst']}) <b>{sgn(st['to_last_pct'])}%</b> ({sgn(st['to_last_diff'])}pt)")
    lines.append(f"• 마감가 {rep['last']['price']:,.2f} (한국 {rep['last']['kst']})")
    if "base" in rep:
        b = rep["base"]
        lines.append(f"• % = {e(b['name'])}({b['kst_full']}) 대비 · 마감({rep['last']['kst']}) {sgn(rep['last']['base_pct'])}%")
    for n in rep.get("notices", []):
        lines.append(f"※ {e(n)}")
    lines += ["", f"🔗 {e(rep['site_url'])}", f"— {e(rep['site_name'])}"]
    text = "\n".join(lines)
    return text if len(text) <= 1024 else text[:1000] + "…"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--fail", metavar="이유")
    args = ap.parse_args()

    token, chat = load_env()
    if args.check:
        print(f"TELEGRAM_BOT_TOKEN: {'들어 있음 ✔' if token else '비어 있음 ✘'}")
        print(f"TELEGRAM_CHAT_ID: {'들어 있음 ✔' if chat else '비어 있음 ✘'}")
        return 0 if token and chat else 1
    if not token or not chat:
        print("텔레그램 값(TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID)이 비어 있어서 보내지 않고 건너뛰어요.")
        return 0

    import requests

    api = f"https://api.telegram.org/bot{token}"
    try:
        if args.fail:
            s = json.loads((ROOT / "my-settings.json").read_text(encoding="utf-8"))
            msg = f"⚠️ {s['site_name']} · {s['page_title']}\n오늘 아침 자동 실행이 실패했어요.\n{args.fail}"
            r = requests.post(f"{api}/sendMessage", data={"chat_id": chat, "text": msg}, timeout=30)
        else:
            rep = json.loads((ROOT / "data" / "latest.json").read_text(encoding="utf-8"))
            cap = caption(rep)
            png = ROOT / "chart.png"
            if png.exists():
                with open(png, "rb") as f:
                    r = requests.post(f"{api}/sendPhoto",
                                      data={"chat_id": chat, "caption": cap, "parse_mode": "HTML"},
                                      files={"photo": ("chart.png", f, "image/png")}, timeout=60)
            else:
                r = requests.post(f"{api}/sendMessage",
                                  data={"chat_id": chat, "text": cap, "parse_mode": "HTML"}, timeout=30)
        ok = r.ok and r.json().get("ok")
    except Exception as ex:  # 네트워크 오류 문구에 주소(토큰 포함)가 섞일 수 있어 지운다
        print("✘ 텔레그램 전송 중 오류:", scrub(str(ex), token))
        return 1
    if ok:
        print("✔ 텔레그램 전송 완료")
        return 0
    try:
        desc = r.json().get("description", "")
    except Exception:
        desc = r.text[:200]
    print(f"✘ 텔레그램 전송 실패 (HTTP {r.status_code}): {scrub(desc, token)}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
