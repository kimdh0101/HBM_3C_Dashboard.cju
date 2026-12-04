#!/usr/bin/env python3
"""네이버 뉴스 검색 API(개발자센터 또는 NAVER API HUB)로 HBM 관련 최신 보도를 받아 news.json으로 저장합니다.

사용법
  NAVER_CLIENT_ID=... NAVER_CLIENT_SECRET=... python3 fetch_news.py -o news.json
  python3 fetch_news.py --sample -o news.json      # 키 없이 화면 확인용 샘플

키는 환경변수로만 받습니다(코드·HTML에 넣지 않음).
"""
import argparse, datetime as dt, difflib, email.utils, html, json, os, re, sys, urllib.error, urllib.parse, urllib.request

# 두 가지 발급 경로 지원
#  - openapi: 네이버 개발자센터(developers.naver.com) 키
#  - hub    : NAVER API HUB(네이버 클라우드 콘솔) 키 — Client ID 약 10자, Secret 약 40자
ENDPOINTS = {
    "openapi": ("https://openapi.naver.com/v1/search/news.json", "X-Naver-Client-Id", "X-Naver-Client-Secret", {}),
    "hub": ("https://naverapihub.apigw.ntruss.com/search/v1/news", "X-NCP-APIGW-API-KEY-ID", "X-NCP-APIGW-API-KEY", {"format": "json"}),
}
QUERIES = ["HBM", "고대역폭메모리", "SK하이닉스 HBM", "삼성전자 HBM", "마이크론 HBM", "HBM4"]
# HBM이 다른 뜻으로 쓰인 기사를 거르기 위한 반도체 문맥 단어(하나 이상 포함해야 통과)
CONTEXT = ["반도체", "메모리", "D램", "DRAM", "하이닉스", "삼성", "마이크론", "Micron", "엔비디아", "NVIDIA",
           "AI", "TSMC", "웨이퍼", "패키징", "파운드리", "칩", "GPU", "HBM3", "HBM4"]
COMPANY = {"sk": ["SK하이닉스", "하이닉스", "SK hynix"], "sam": ["삼성전자", "삼성"], "mu": ["마이크론", "Micron"]}
PRESS = {  # originallink 도메인 → 매체명 (없으면 도메인 표시)
    "yna.co.kr": "연합뉴스", "hankyung.com": "한국경제", "mk.co.kr": "매일경제", "chosun.com": "조선일보",
    "biz.chosun.com": "조선비즈", "joongang.co.kr": "중앙일보", "donga.com": "동아일보", "sedaily.com": "서울경제",
    "etnews.com": "전자신문", "zdnet.co.kr": "지디넷코리아", "thelec.kr": "디일렉", "edaily.co.kr": "이데일리",
    "hani.co.kr": "한겨레", "khan.co.kr": "경향신문", "mt.co.kr": "머니투데이", "newsis.com": "뉴시스",
    "news1.kr": "뉴스1", "asiae.co.kr": "아시아경제", "fnnews.com": "파이낸셜뉴스", "heraldcorp.com": "헤럴드경제",
    "biz.sbs.co.kr": "SBS Biz", "ddaily.co.kr": "디지털데일리", "bloter.net": "블로터", "inews24.com": "아이뉴스24",
}

def clean(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text or ""))).strip()

def press_of(url):
    host = urllib.parse.urlsplit(url).hostname or ""
    host = host[4:] if host.startswith("www.") else host
    for dom, name in sorted(PRESS.items(), key=lambda kv: -len(kv[0])):  # 긴 도메인 우선
        if host == dom or host.endswith("." + dom):
            return name
    return host

def company_of(title):
    hits = [(min((title.find(k) for k in keys if k in title), default=-1), co) for co, keys in COMPANY.items()]
    hits = sorted(h for h in hits if h[0] >= 0)
    return hits[0][1] if hits else "etc"

def norm(title):
    return re.sub(r"[^0-9A-Za-z가-힣]", "", title).lower()

def find_items(obj):
    """응답에서 기사 목록(title이 있는 dict의 list)을 찾음. 응답 구조가 조금 달라도 동작하도록."""
    if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj) and any("title" in x for x in obj):
        return obj
    if isinstance(obj, dict):
        if "items" in obj and isinstance(obj["items"], list):
            return obj["items"]
        for v in obj.values():
            found = find_items(v)
            if found is not None:
                return found
    return None

def fetch(query, cid, secret, display, mode):
    base, hid, hsec, extra = ENDPOINTS[mode]
    url = base + "?" + urllib.parse.urlencode({"query": query, "display": display, "start": 1, "sort": "date", **extra})
    req = urllib.request.Request(url, headers={hid: cid, hsec: secret, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            body = json.load(r)
            items = find_items(body)
            if items is None:
                raise RuntimeError("응답에 기사 목록 없음 (최상위 키: " + ", ".join(list(body)[:10]) + ")")
            return items
    except urllib.error.HTTPError as e:  # 네이버 오류 코드·설명을 그대로 남김(키 값은 출력하지 않음)
        try:
            body = json.loads(e.read().decode("utf-8", "replace"))
            detail = f"{body.get('errorCode', '')} {body.get('errorMessage', '')}".strip()
        except Exception:
            detail = ""
        raise RuntimeError(f"HTTP {e.code} {detail}") from None

def build(raw, days, limit, now):
    items, seen = [], []
    for it in raw:
        title = clean(it.get("title"))
        url = it.get("originallink") or it.get("link") or ""
        if not title or not re.match(r"^https?://", url):
            continue
        text = title + " " + clean(it.get("description"))
        if not re.search(r"HBM|고대역폭", text, re.I) or not any(k.lower() in text.lower() for k in CONTEXT):
            continue
        try:
            pub = email.utils.parsedate_to_datetime(it["pubDate"])
        except Exception:
            continue
        if now - pub > dt.timedelta(days=days):
            continue
        n = norm(title)  # 같은 기사가 여러 매체에 실린 경우 제거
        if any(n == s or difflib.SequenceMatcher(None, n, s).ratio() > 0.82 for s in seen):
            continue
        seen.append(n)
        items.append({"title": title, "url": url, "press": press_of(url), "co": company_of(title),
                      "published": pub.isoformat()})
    items.sort(key=lambda x: x["published"], reverse=True)
    return items[:limit]

def sample(now):
    """화면 확인용. 실제 공식 발표(자료집 확인분)를 헤드라인처럼 요약한 것이며 언론 기사 아님."""
    rows = [
        ("sk", 2, "SK하이닉스 3분기 매출 104.6조원… 분기 첫 100조 돌파, LTA 14개 고객", "https://news.skhynix.com/en/q3-2026-business-results/"),
        ("sam", 5, "삼성전자 3분기 영업이익 107.4조원, 2026년 시설투자 84.4조원 계획", "https://news.samsung.com/global/samsung-electronics-announces-third-quarter-2026-results"),
        ("mu", 9, "마이크론 FQ4 매출 542억 달러… CY2027 HBM 공급 대부분 계약", "https://investors.micron.com/"),
        ("sam", 14, "삼성전자, 업계 최초 HBM4E 샘플 출하", "https://news.samsung.com/global/samsung-electronics-begins-shipment-of-industry-first-hbm4e-samples"),
        ("sk", 20, "SK하이닉스, 12단 HBM4E 샘플 주요 고객 출하", "https://news.skhynix.com/en/sk-hynix-ships-samples-of-12-layer-next-gen-hbm4e-2/"),
        ("sk", 26, "SK하이닉스–엔비디아 다년 기술 파트너십 체결", "https://news.skhynix.com/en/multi-year-tech-partnership-with-nvidia/"),
        ("sam", 31, "삼성전자–AMD, MI455X용 HBM4 공급 MOU", "https://news.samsung.com/global/samsung-and-amd-expand-strategic-collaboration-on-next-generation-ai-memory-solutions"),
        ("sk", 40, "SK하이닉스 인디애나 첨단 패키징 팹 착공", "https://news.skhynix.com/en/groundbreaking-ceremony-in-indiana/"),
    ]
    return [{"title": t, "url": u, "press": "샘플(공식 발표 요약)", "co": co,
             "published": (now - dt.timedelta(hours=h)).isoformat()} for co, h, t, u in rows]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", default="news.json")
    ap.add_argument("--days", type=int, default=3, help="최근 N일 기사만")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--display", type=int, default=30, help="검색어당 요청 건수(최대 100)")
    ap.add_argument("--sample", action="store_true", help="API 없이 샘플 데이터 생성")
    a = ap.parse_args()
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    if a.sample:
        items, is_sample = sample(now), True
    else:
        cid, secret = os.environ.get("NAVER_CLIENT_ID"), os.environ.get("NAVER_CLIENT_SECRET")
        if not cid or not secret:
            sys.exit("NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 환경변수가 필요합니다 (샘플은 --sample).")
        print(f"Client ID 길이 {len(cid.strip())}자, Secret 길이 {len(secret.strip())}자"
              + (" (앞뒤 공백 있음)" if cid != cid.strip() or secret != secret.strip() else ""), file=sys.stderr)
        cid, secret = cid.strip(), secret.strip()
        # NAVER_API=hub|openapi 로 지정 가능. 미지정 시 키 길이로 추정하고, 실패하면 다른 쪽도 시도
        pref = os.environ.get("NAVER_API", "").strip().lower()
        if pref not in ENDPOINTS:
            pref = "hub" if len(secret) >= 30 else "openapi"
        modes = [pref] + [m for m in ENDPOINTS if m != pref]
        raw = []
        for mode in modes:
            failed = 0
            print(f"[정보] {mode} 방식으로 요청", file=sys.stderr)
            for q in QUERIES:
                try:
                    raw += fetch(q, cid, secret, a.display, mode)
                except Exception as e:  # 한 검색어 실패는 건너뜀
                    failed += 1
                    print(f"[경고] '{q}' 요청 실패: {e}", file=sys.stderr)
            if failed < len(QUERIES):
                break
        else:
            sys.exit("모든 검색어 요청 실패: 키 값·검색 API(뉴스) 사용 설정을 확인하세요.")
        items, is_sample = build(raw, a.days, a.limit, now), False
        print(f"[정보] 받은 기사 {len(raw)}건 → 필터 후 {len(items)}건", file=sys.stderr)
        if raw and not items:
            print("[정보] 첫 기사 필드: " + ", ".join(raw[0].keys()) + " / pubDate=" + str(raw[0].get("pubDate")), file=sys.stderr)
        if not items and os.path.exists(a.out):
            sys.exit("새 기사 0건: 기존 news.json을 유지합니다.")
    data = {"generated_at": now.isoformat(timespec="minutes"), "source": "네이버 뉴스 검색 API",
            "sample": is_sample, "items": items}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"{len(items)}건 저장 → {a.out}")

if __name__ == "__main__":
    main()
