# stock-information · BH 투자 연구소

주식 정보 프로젝트를 폴더별로 모아 둔 저장소예요. 폴더 하나 = 프로젝트 하나 = Vercel 프로젝트 하나(Root Directory = 폴더 이름).

| 폴더 | 내용 | 사이트 |
|---|---|---|
| [`nasdaq-f/`](nasdaq-f/) | 나스닥100 선물 아침 차트 (15:30·20:00 기준 등락, 매일 07:10) | https://nasdaq-f.vercel.app |

- 자동 실행: `.github/workflows/` (파일 이름 앞에 폴더 이름)
- 비밀 값은 각 폴더의 `.env`에만 두고, GitHub에는 저장소 Secrets로 넣어요. `.env`는 `.gitignore`로 막혀 있어요.
