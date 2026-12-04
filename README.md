# HBM_3C_Dashboard.cju

SK하이닉스·삼성전자·마이크론 HBM 3사 비교 대시보드 (단일 HTML).

- 사이트: https://kimdh0101.github.io/HBM_3C_Dashboard.cju/
- 상단 뉴스 티커: 네이버 뉴스 검색 API로 HBM 관련 최신 보도를 하루 4번 받아 배포 시 삽입합니다. 표시 문구 "보도 · 검증 전"과 갱신 시각이 함께 나옵니다.

## 구성
| 경로 | 역할 |
|---|---|
| `index.html` | 대시보드 원본(티커 없음). 이 파일만 열어도 동작 |
| `ticker/fetch_news.py` | 네이버 API → 정제·중복 제거 → `news.json` |
| `ticker/inject_ticker.py` | `news.json`을 대시보드 상단 티커로 삽입(CSP 해시 자동 추가) |
| `.github/workflows/pages.yml` | 수집 → 삽입 → GitHub Pages 배포 |

## 최초 1회 설정
1. Settings → Pages → Build and deployment → Source: **GitHub Actions**
2. Settings → Secrets and variables → Actions → New repository secret: `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`
3. Actions 탭 → "Deploy dashboard with HBM news ticker" → Run workflow

API 키는 저장소 Secrets에만 있고, 배포되는 HTML에는 뉴스 목록만 들어갑니다.

## 로컬에서 확인
```bash
python3 ticker/fetch_news.py --sample -o news.json
python3 ticker/inject_ticker.py index.html news.json -o preview.html
```
