# 나스닥100 선물 아침 차트 · BH 투자 연구소

매일 아침 **한국시간 07:10**에 어젯밤 나스닥100 선물(`NQ=F`) 1분봉을 받아,
**15:30(KRX 정규장 마감)** · **20:00(NXT 마감)** 대비 마감가가 얼마나 올랐는지/내렸는지 보여 줘요.

- 사이트: https://nasdaq-f.vercel.app (Vercel 연결 후)
- 텔레그램: 한 줄 결론 + 두 기준 등락률 + 1분봉 차트 그림 + 사이트 주소

## 흐름

```
GitHub Actions (저장소 BAEKHWAN/stock-information, 매일 한국 07:10, 월~금)
  → scripts/make_report.py : 야후 1분봉 받기 → 계산 → index.html · chart.png · data/
  → 커밋·푸시 → Vercel 자동 배포
  → scripts/send_telegram.py : 텔레그램 전송
```

- 화~금 아침: 전날 밤 거래분 / **월요일 아침: 지난 금요일 밤 거래분**
- 미국 휴장·단축 거래일이면 화면과 텔레그램에 그렇게 적어요.
- GitHub Actions 예약 실행은 **몇 분~수십 분 늦게** 시작할 수 있어요.

## 바꾸고 싶을 때

`my-settings.json` 한 곳만 고치면 돼요 (기준 시각, 종목 코드, 이름, 사이트 주소, 색).

## 처음 한 번 해야 하는 설정 (BH가 직접)

### ① 텔레그램 봇 만들기 (BotFather)
1. 텔레그램 앱 → 위쪽 **검색(돋보기)** → `@BotFather` 입력 → 파란 체크 표시가 있는 **BotFather** 선택
2. 아래 **시작(START)** 누르기 → 입력창에 `/newbot` 보내기
3. 봇 이름(보이는 이름) 보내기: 예) `BH 투자 연구소 알림`
4. 봇 아이디 보내기: 끝이 `bot`으로 끝나야 해요. 예) `bh_nasdaq_f_bot` (이미 있으면 다른 이름)
5. BotFather가 보내 준 메시지의 `Use this token to access the HTTP API:` 아래 긴 글자(숫자:영문)가 **봇 토큰**이에요.
   → **복사만** 해 두고, 대화창이나 다른 곳에 붙여 넣지 마세요.

### ② 채팅 ID 알아내기
- **나 혼자 받을 때**: 방금 만든 봇을 검색해서 열고 **시작(START)** → 아무 말(예: `안녕`) 보내기.
  그다음 텔레그램에서 `@userinfobot` 검색 → **시작** → 답장에 나온 `Id:` 숫자가 **채팅 ID**예요.
- **단톡방에서 받을 때**: 단톡방 → 방 이름 누르기 → **멤버 추가** → 내 봇 추가.
  그다음 단톡방에 `/start` 한 번 보내고, PC 브라우저 주소창에
  `https://api.telegram.org/bot봇토큰/getUpdates` (봇토큰 자리에 토큰 붙여 넣기) 를 열면
  `"chat":{"id":-100…` 처럼 **마이너스로 시작하는 숫자**가 단톡방 채팅 ID예요. (이 주소는 남에게 보여 주지 마세요)

### ③ `.env`에 넣기 (내 PC에서 테스트용)
1. 파일 탐색기 → `C:\workspace\stock-information\nasdaq-f` → `.env` 파일 **오른쪽 클릭 → 연결 프로그램 → 메모장**
2. `TELEGRAM_BOT_TOKEN=` 바로 뒤에 토큰, `TELEGRAM_CHAT_ID=` 바로 뒤에 채팅 ID 붙여 넣기 (띄어쓰기·따옴표 없이) → **Ctrl+S** 저장
3. Claude에게 "넣었어" 라고만 말해 주세요. 값은 보지 않고 들어갔는지만 확인해요.

### ④ GitHub 저장소 Secrets (자동 실행용)
GitHub → `BAEKHWAN/stock-information` → 위쪽 **Settings** → 왼쪽 **Secrets and variables → Actions** →
초록 **New repository secret** 버튼을 두 번 눌러 아래처럼 넣기:

| Name 칸 | Secret 칸 |
|---|---|
| `TELEGRAM_BOT_TOKEN` | 봇 토큰 |
| `TELEGRAM_CHAT_ID` | 채팅 ID |

### ⑤ Vercel 연결
1. https://vercel.com 로그인 → 오른쪽 위 **Add New… → Project**
2. **Import Git Repository** 목록에서 `stock-information` 옆 **Import**
   (목록에 없으면 **Adjust GitHub App Permissions** → `stock-information` 저장소 허용 → Save)
3. **Project Name** 칸: `nasdaq-f`
4. **Root Directory** 옆 **Edit** → `nasdaq-f` 폴더 선택 → **Continue**
5. **Framework Preset**: `Other` · Build and Output Settings는 그대로
6. **Deploy** 누르기 → 끝나면 주소가 `https://nasdaq-f.vercel.app` 인지 확인
   (다르면 Claude에게 알려 주면 `my-settings.json`의 `site_url`을 고쳐요)

## 내 PC에서 직접 돌려 보기

```powershell
.venv\Scripts\python scripts\make_report.py
.venv\Scripts\python scripts\send_telegram.py --check
.venv\Scripts\python scripts\send_telegram.py
```

## 주의
- 선물(NQ=F)은 나스닥100 지수와 값·움직임이 조금 달라요.
- 야후 1분봉은 약 10분 지연되고, 빈 봉이 생길 수 있어요. 기준 시각 봉이 비면 바로 앞 봉을 쓰고 화면에 적어요.
- 투자 권유가 아닌 참고 자료예요.

차트: [TradingView Lightweight Charts™](https://www.tradingview.com/lightweight-charts/) (Apache-2.0, `vendor/LICENSE-lightweight-charts.txt`)
