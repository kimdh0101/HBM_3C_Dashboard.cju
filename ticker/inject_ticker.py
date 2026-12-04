#!/usr/bin/env python3
"""news.json을 대시보드 HTML 상단 뉴스 티커로 넣습니다. 원본은 바꾸지 않고 새 파일로 저장합니다.

사용법
  python3 inject_ticker.py 대시보드.html news.json -o 출력.html

- 여러 번 실행해도 기존 티커를 교체만 합니다(중복 삽입 없음).
- 페이지 보안정책(CSP)에 티커 스크립트 해시를 자동 추가합니다. 외부 통신은 열지 않습니다.
"""
import argparse, base64, hashlib, json, re, sys

START, END = "<!-- hbm-news-ticker:start -->", "<!-- hbm-news-ticker:end -->"

CSS = """
#hbm-news-ticker{position:relative;z-index:2;display:flex;align-items:center;gap:10px;height:28px;padding:0 12px;font-size:12px;line-height:28px;color:#2b3448;background:rgba(255,255,255,.74);-webkit-backdrop-filter:blur(8px);backdrop-filter:blur(8px);border-bottom:1px solid #dce3ed;overflow:hidden}
#hbm-news-ticker[hidden]{display:none}
#hbm-news-ticker .hnt-label{flex:none;font-weight:700;color:#1b2233;letter-spacing:-.01em}
#hbm-news-ticker .hnt-viewport{flex:1;min-width:0;overflow:hidden;-webkit-mask-image:linear-gradient(90deg,transparent,#000 24px,#000 calc(100% - 24px),transparent);mask-image:linear-gradient(90deg,transparent,#000 24px,#000 calc(100% - 24px),transparent)}
#hbm-news-ticker .hnt-track{display:flex;width:max-content;margin:0;padding:0;list-style:none;animation:hnt-scroll var(--hnt-duration,60s) linear infinite}
#hbm-news-ticker .hnt-track li{flex:none;padding-right:40px}
#hbm-news-ticker .hnt-track a{color:inherit;text-decoration:none;white-space:nowrap}
#hbm-news-ticker .hnt-track a:hover,#hbm-news-ticker .hnt-track a:focus-visible{text-decoration:underline}
#hbm-news-ticker .hnt-track a:focus-visible{outline:2px solid #3563d8;outline-offset:1px;border-radius:3px}
#hbm-news-ticker .hnt-dot{display:inline-block;width:6px;height:6px;margin-right:6px;border-radius:50%;vertical-align:1px;background:#8b93a7}
#hbm-news-ticker .hnt-dot[data-co=sk]{background:#EE6A3C}
#hbm-news-ticker .hnt-dot[data-co=sam]{background:#3563D8}
#hbm-news-ticker .hnt-dot[data-co=mu]{background:#2BA38A}
#hbm-news-ticker .hnt-src{margin-left:6px;color:#6b7489}
#hbm-news-ticker .hnt-meta{flex:none;color:#6b7489;font-size:11px}
#hbm-news-ticker .hnt-pause{flex:none;width:22px;height:22px;padding:0;border:0;border-radius:6px;background:none;color:#6b7489;font:inherit;line-height:22px;cursor:pointer}
#hbm-news-ticker .hnt-pause:hover{background:#eef1f6;color:#1b2233}
#hbm-news-ticker .hnt-pause:focus-visible{outline:2px solid #3563d8}
#hbm-news-ticker .hnt-viewport:hover .hnt-track,#hbm-news-ticker:has(a:focus-visible) .hnt-track,#hbm-news-ticker[data-paused=true] .hnt-track{animation-play-state:paused}
#hbm-news-ticker[data-mode=rotate] .hnt-viewport{-webkit-mask-image:none;mask-image:none}
#hbm-news-ticker[data-mode=rotate] .hnt-track{display:block;width:auto;animation:none}
#hbm-news-ticker[data-mode=rotate] .hnt-track li{display:none;padding:0}
#hbm-news-ticker[data-mode=rotate] .hnt-track li.is-current{display:block}
#hbm-news-ticker[data-mode=rotate] .hnt-track a{display:block;overflow:hidden;text-overflow:ellipsis}
@keyframes hnt-scroll{to{transform:translateX(-50%)}}
@media (max-width:639px){#hbm-news-ticker .hnt-meta{display:none}}
@media print{#hbm-news-ticker{display:none}}
"""

MARKUP = """<div id="hbm-news-ticker" role="region" aria-label="HBM 관련 최신 보도" hidden>
 <span class="hnt-label">HBM 뉴스</span>
 <div class="hnt-viewport"><ul class="hnt-track"></ul></div>
 <span class="hnt-meta"></span>
 <button type="button" class="hnt-pause" aria-pressed="false" aria-label="뉴스 흐름 일시정지" title="일시정지">&#10073;&#10073;</button>
</div>"""

# 데이터와 분리된 고정 스크립트 → 해시가 바뀌지 않아 뉴스만 갱신할 때 CSP 수정 불필요
RUNTIME = r"""
(() => {
  'use strict';
  const host = document.getElementById('hbm-news-ticker');
  const dataEl = document.getElementById('hbm-news-data');
  if (!host || !dataEl) return;
  let data;
  try { data = JSON.parse(dataEl.textContent); } catch (e) { return; }
  const items = (data.items || []).filter(x => x && x.title && /^https?:\/\//.test(x.url || ''));
  if (!items.length) return;
  const track = host.querySelector('.hnt-track'), meta = host.querySelector('.hnt-meta'), btn = host.querySelector('.hnt-pause');
  const ago = iso => {
    const t = Date.parse(iso); if (!t) return '';
    const m = Math.max(1, Math.round((Date.now() - t) / 60000));
    return m < 60 ? m + '분 전' : m < 1440 ? Math.round(m / 60) + '시간 전' : Math.round(m / 1440) + '일 전';
  };
  const stamp = iso => {
    const d = new Date(iso); if (isNaN(d)) return '';
    const p = n => String(n).padStart(2, '0');
    return p(d.getMonth() + 1) + '/' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes()) + ' 기준';
  };
  const make = (x, copy) => {
    const li = document.createElement('li'), a = document.createElement('a'), dot = document.createElement('i'), src = document.createElement('span');
    a.href = x.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
    dot.className = 'hnt-dot'; dot.dataset.co = x.co || 'etc';
    src.className = 'hnt-src'; src.textContent = [x.press, ago(x.published)].filter(Boolean).join(' · ');
    a.append(dot, document.createTextNode(x.title), src); li.append(a);
    if (copy) { li.setAttribute('aria-hidden', 'true'); a.tabIndex = -1; }
    return li;
  };
  items.forEach(x => track.append(make(x, false)));
  items.forEach(x => track.append(make(x, true)));   // 끊김 없는 반복용 복제본
  meta.textContent = [data.sample ? '시안 · 샘플 데이터' : '보도 · 검증 전', stamp(data.generated_at)].filter(Boolean).join(' · ');
  host.hidden = false;

  const speed = 45; // px/초
  const setDuration = () => host.style.setProperty('--hnt-duration', Math.max(20, track.scrollWidth / 2 / speed) + 's');
  let paused = false, timer = 0, idx = 0;
  const originals = [...track.children].slice(0, items.length);
  const show = i => originals.forEach((li, k) => li.classList.toggle('is-current', k === i));
  const rotateMq = matchMedia('(prefers-reduced-motion: reduce), (max-width: 639px)');
  const apply = () => {
    clearInterval(timer);
    if (rotateMq.matches) {
      host.dataset.mode = 'rotate'; show(idx);
      timer = setInterval(() => { if (!paused && !host.querySelector('.hnt-viewport:hover, a:focus-visible')) { idx = (idx + 1) % originals.length; show(idx); } }, 5000);
    } else { delete host.dataset.mode; setDuration(); }
  };
  btn.addEventListener('click', () => {
    paused = !paused; host.dataset.paused = String(paused);
    btn.setAttribute('aria-pressed', String(paused));
    btn.setAttribute('aria-label', paused ? '뉴스 흐름 재생' : '뉴스 흐름 일시정지');
    btn.title = paused ? '재생' : '일시정지';
    btn.innerHTML = paused ? '&#9654;' : '&#10073;&#10073;';
  });
  rotateMq.addEventListener('change', apply);
  addEventListener('resize', () => { if (!rotateMq.matches) setDuration(); });
  apply();
})();
"""

def sha(t):
    return "'sha256-" + base64.b64encode(hashlib.sha256(t.encode("utf-8")).digest()).decode() + "'"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html"); ap.add_argument("news"); ap.add_argument("-o", "--out", required=True)
    a = ap.parse_args()
    if a.out == a.html:
        sys.exit("원본 덮어쓰기 방지: 다른 출력 파일명을 지정하세요.")
    s = open(a.html, encoding="utf-8").read()
    news = json.load(open(a.news, encoding="utf-8"))
    # 이전 삽입분 제거
    s = re.sub(re.escape(START) + r".*?" + re.escape(END) + r"\n?", "", s, flags=re.S)
    data = json.dumps(news, ensure_ascii=False).replace("<", "\\u003c")
    block = (f"{START}\n<style id=\"hbm-news-ticker-style\">{CSS}</style>\n{MARKUP}\n"
             f"<script id=\"hbm-news-data\" type=\"application/json\">{data}</script>\n"
             f"<script id=\"hbm-news-ticker-runtime\">{RUNTIME}</script>\n{END}\n")
    anchor = '<div id="root">'
    if s.count(anchor) != 1:
        sys.exit("삽입 위치(<div id=\"root\">)를 찾지 못했습니다.")
    s = s.replace(anchor, block + anchor)
    # CSP: 티커 스크립트 해시 추가 (외부 통신 허용은 추가하지 않음)
    h = sha(RUNTIME)
    m = re.search(r'(<meta http-equiv="Content-Security-Policy" content="[^"]*?script-src )', s)
    if m and h not in s[m.start():s.find(">", m.end())]:
        s = s[:m.end()] + h + " " + s[m.end():]
    open(a.out, "w", encoding="utf-8").write(s)
    print(f"티커 {len(news.get('items', []))}건 삽입 → {a.out}")

if __name__ == "__main__":
    main()
