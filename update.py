# 업체 정식 사이트의 '소식'을 갱신한다: 네이버 블로그 새 글(RSS) + 브랜드리움 어드민에서 쓴 글(서버 ?a=posts).
# 깃허브 자동 작업(.github/workflows/blog.yml)이 사이트 저장소 안에서 하루 한 번(새벽 5시쯤) 돌린다. 표준 라이브러리만 쓴다.
# 원본: 가맹모집홈페이지/tools/site-blog-update.py — 사이트 생성기가 update.py로 복사한다. 고칠 땐 원본을 고치고 생성기를 다시 돌린다.
# 하는 일: index.html의 <!--news-->~<!--/news--> 칸, blog/<글id>/index.html, blog/index.html, sitemap.xml, blog/data.json.
# 한쪽을 못 읽으면 지난번 글을 그대로 둔다(서버가 잠깐 멈춰도 글이 사라지지 않게). 글 모양은 index.html의 머리·바닥·꾸밈을 그대로 빌린다.
# 시험: python3 update.py --posts 예시.json  (어드민 서버 대신 파일을 읽고, 사진 자리에 내 컴퓨터 파일 경로도 받는다)
import hashlib, html, json, os, re, shutil, sys, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

os.chdir(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))
C = json.load(open('site.json', encoding='utf-8'))
D = json.load(open('blog/data.json', encoding='utf-8')) if os.path.exists('blog/data.json') else {'naver': [], 'posts': []}
TEST = sys.argv[2] if sys.argv[1:2] == ['--posts'] else ''
esc = html.escape
ID = re.compile(r'[a-z0-9][a-z0-9-]{0,59}')          # 글 주소(서버가 정함, 한 번 정하면 안 바뀜)
PHOTO = re.compile(r'[A-Za-z0-9_-]{10,100}')          # 드라이브 파일 번호
DAY = re.compile(r'\d{4}-\d{2}-\d{2}')
HOME_N, NAVER_N = 6, 12


def get(url, limit=4_000_000):
    # 사진 파일 이름에 한글이 있으면 그대로는 못 보낸다('ascii' 오류, 루미북 12-22) → 주소 글자로 바꾼다. 영문·%·?=& 는 그대로
    url = urllib.parse.quote(url, safe=':/?&=%#')
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (brandrium site updater)'})
    with urllib.request.urlopen(req, timeout=30) as r:
        b = r.read(limit + 1)
    if len(b) > limit:
        raise ValueError('너무 큼')
    return b


def cut(t, n):
    t = ' '.join(t.split())
    return t if len(t) <= n else t[:n].rstrip() + '…'


def naver():
    root = ET.fromstring(get(C['rss']))
    out = []
    for it in root.findall('./channel/item'):
        link = (it.findtext('link') or '').split('?')[0]
        if not re.fullmatch(r'https://blog\.naver\.com/[\w-]+/\d+', link):
            continue
        # site.json "cats": 이 분류의 글만 싣는다(블로그 하나를 두 사이트가 나눠 쓸 때, 수현원 음악·미술 12-22). 없으면 모두
        if C.get('cats') and (it.findtext('category') or '').strip() not in C['cats']:
            continue
        day = datetime.strptime((it.findtext('pubDate') or '').strip(), '%a, %d %b %Y %H:%M:%S %z').astimezone(KST).strftime('%Y-%m-%d')
        desc = html.unescape(it.findtext('description') or '')
        text = re.sub(r'<[^>]+>', ' ', desc)
        # site.json "skip": 사이트에 싣지 않을 말(예: 관계 확인 전인 다른 지점 이름, 수원점 12-21). 화면에 뜨는 제목·앞부분만 본다
        if any(w in cut(it.findtext('title') or '', 120) + cut(text, 120) for w in C.get('skip', []) if isinstance(w, str) and w):
            continue
        # 글의 대표 사진(블로그가 RSS에 넣어 주는 작은 사진). 네이버 사진 서버 주소만 받는다
        m = re.search(r'<img[^>]+src=["\'](https://blogthumb\.pstatic\.net/[\w./=%-]{10,300}(?:\?type=\w{1,8})?)["\']', desc)
        out.append({'title': cut(it.findtext('title') or '', 120), 'link': link, 'date': day,
                    'cat': cut(it.findtext('category') or '', 20), 'text': cut(text, 120), 'thumb': m[1] if m else ''})
        if len(out) == NAVER_N:
            break
    if not out:
        raise ValueError('글 없음')
    return out


def posts():
    j = json.loads(open(TEST, encoding='utf-8').read() if TEST else get(C['posts']))
    if not isinstance(j, dict) or j.get('ok') is not True or not isinstance(j.get('posts'), list):
        raise ValueError(str(j.get('error') or '글 목록 없음') if isinstance(j, dict) else '응답 이상')
    out, seen = [], set()
    for p in j['posts'][:100]:
        ok = isinstance(p, dict) and isinstance(p.get('id'), str) and ID.fullmatch(p['id']) and p['id'] not in seen \
            and isinstance(p.get('title'), str) and 0 < len(p['title'].strip()) <= 100 \
            and isinstance(p.get('date'), str) and DAY.fullmatch(p['date']) \
            and isinstance(p.get('body'), str) and len(p['body']) <= 20000 and isinstance(p.get('photos', []), list)
        if not ok:
            print('건너뜀(형식):', str(p)[:80])
            continue
        seen.add(p['id'])
        photos = [x for x in p.get('photos', [])[:20] if isinstance(x, str) and (PHOTO.fullmatch(x) or (TEST and os.path.isfile(x)))]
        up = str(p.get('updated', ''))[:10]
        out.append({'id': p['id'], 'title': ' '.join(p['title'].split()), 'date': p['date'], 'updated': up if DAY.fullmatch(up) else p['date'],
                    'body': p['body'].replace('\r', ''), 'photos': photos})
    return out


def kind(b):
    return 'jpg' if b[:2] == b'\xff\xd8' else 'png' if b[:4] == b'\x89PNG' else 'webp' if b[8:12] == b'WEBP' else ''


def save_photos(p):
    # 사진은 사이트 저장소에 내려받아 둔다(드라이브 주소를 바로 띄우지 않음). 같은 사진은 다시 받지 않는다
    d = f'blog/{p["id"]}/'
    os.makedirs(d, exist_ok=True)
    names = []
    for x in p['photos']:
        h = hashlib.sha1(x.encode()).hexdigest()[:12]
        have = [f for f in os.listdir(d) if f.startswith(h + '.')]
        if have:
            names.append(have[0])
            continue
        try:
            b = open(x, 'rb').read() if TEST else get(f'https://lh3.googleusercontent.com/d/{x}=w1600', 8_000_000)
            k = kind(b)
            if not k:
                raise ValueError('그림 파일이 아님')
            open(d + f'{h}.{k}', 'wb').write(b)
            names.append(f'{h}.{k}')
        except Exception as e:
            print('사진 못 받음:', x[:20], e)
            names.append('')  # 빈자리로 남겨 뒤 사진의 [사진N] 번호가 밀리지 않게
    for f in os.listdir(d):  # 글에서 뺀 사진 파일 정리
        if f != 'index.html' and f not in names:
            os.remove(d + f)
    return names


try:
    D['naver'] = naver()
except Exception as e:
    print('네이버 블로그를 못 읽어 지난 목록 유지:', e)
try:
    new = posts()
    for old in D['posts']:  # 어드민에서 지우거나 숨긴 글의 페이지는 지운다
        if old['id'] not in {p['id'] for p in new} and ID.fullmatch(old['id']) and os.path.isdir('blog/' + old['id']):
            shutil.rmtree('blog/' + old['id'])
    D['posts'] = new
except Exception as e:
    print('어드민 글을 못 읽어 지난 목록 유지:', e)
for p in D['posts']:
    p['files'] = save_photos(p)
cover = lambda p: next(filter(None, p['files']), '')  # 받은 사진 중 첫 장(못 받은 자리는 빈칸)


def save_thumbs():
    # 블로그 글 대표 사진을 blog/n/에 받아 둔다(업체 허락 2026-12-14, 애플스퀘어). 못 받으면 글자 카드로
    d = 'blog/n/'
    os.makedirs(d, exist_ok=True)
    keep = set()
    for x in D['naver']:
        x['img'] = ''
        if not x.get('thumb'):
            continue
        h = hashlib.sha1(x['thumb'].encode()).hexdigest()[:12]
        have = [f for f in os.listdir(d) if f.startswith(h + '.')]
        try:
            if not have:
                b = get(x['thumb'], 2_000_000)
                k = kind(b)
                if not k:
                    raise ValueError('그림 파일이 아님')
                open(d + f'{h}.{k}', 'wb').write(b)
                have = [f'{h}.{k}']
            x['img'] = d + have[0]
            keep.add(have[0])
        except Exception as e:
            print('블로그 사진 못 받음:', x['link'][-12:], e)
    for f in os.listdir(d):
        if f not in keep:
            os.remove(d + f)


save_thumbs()

# ---- 그리기: index.html에서 꾸밈·머리·바닥을 빌린다 ----
idx = open('index.html', encoding='utf-8').read()
part = lambda a, b: idx[idx.index(a): idx.index(b, idx.index(a)) + len(b)]
STYLE, FONT = part('<style>', '</style>'), part('<link rel="preconnect"', '.css">')
# site.json "parts": 머리·바닥·아래 고정 줄의 여는 태그가 다른 틀(고급형 더순결 header.hd 등, 12-22)
P = {'header': '<header class="top">', 'footer': '<footer class="foot">', 'dock': '<nav class="dock"'} | C.get('parts', {})
SHELL = [part(P['header'], '</header>'), part(P['footer'], '</footer>'), part(P['dock'], '</nav>')]
NOINDEX = '<meta name="robots" content="noindex">\n' if 'content="noindex"' in idx else ''
TRACK = (re.search(r'<script src="https://brandrium\.kr/t\.js"[^>]*></script>\n?', idx) or [''])[0]  # 방문 통계(없으면 빈칸)
DRAFT = (re.search(r'<p class="draft">.*?</p>\n?', idx, re.S) or [''])[0]  # 초안 띠(공식 페이지 아님)도 첫 화면과 같이
# 소식 목록의 설명·소개 줄에 첫 화면 설명(지역·업종·주소)을 붙인다: 26자 설명은 구글이 '색인 안 함'으로 둠(서치 콘솔 2026-12-21)
HOME_DESC = html.unescape((re.search(r'<meta name="description" content="([^"]*)"', idx) or ['', ''])[1])
SITE, NAME = C['site'], C['name']
kday = lambda d: f'{int(d[:4])}년 {int(d[5:7])}월 {int(d[8:])}일'


def items(n_naver, tag=True):  # tag=False: 칸 머리글이 이미 '매장 소식'·'네이버 블로그'라 카드 앞머리를 뺌
    a = [{'href': f'blog/{p["id"]}/', 'img': f'blog/{p["id"]}/{cover(p)}' if cover(p) else '', 'k': C.get('news', '매장 소식') if tag else '', 'title': p['title'],
          'text': cut(re.sub(r'\[사진\d+\]|^## ', ' ', p['body'], flags=re.M), 120), 'date': p['date'], 'out': False} for p in D['posts']]
    b = [{'href': x['link'], 'img': x.get('img', ''), 'k': ('네이버 블로그' + (f' · {x["cat"]}' if x['cat'] else '')) if tag else x['cat'], 'title': x['title'],
          'text': x['text'], 'date': x['date'], 'out': True} for x in D['naver'][:n_naver]]
    return sorted(a + b, key=lambda x: x['date'], reverse=True)


def cards(lst, root):
    li = []
    for x in lst:
        href = x['href'] if x['out'] else root + x['href']
        tgt = ' target="_blank" rel="noopener"' if x['out'] else ''
        img = f'<img src="{esc(root + x["img"])}" alt="" loading="lazy" decoding="async">' if x['img'] else ''
        li.append(f'<li><a href="{esc(href)}"{tgt}>{img}' + (f'<span class="k">{esc(x["k"])}</span>' if x['k'] else '') + f'<strong>{esc(x["title"])}</strong>'
                  f'<span class="t">{esc(x["text"])}</span><time datetime="{x["date"]}">{kday(x["date"])}</time></a></li>')
    return '<ul class="news">' + ''.join(li) + '</ul>'


def page(root, title, desc, canon, main, ld, img=''):
    # 첫 화면에서 빌린 조각의 '#…'·'img/…' 주소를 이 페이지 깊이에 맞춘다(로고·아이콘 그림)
    rel = lambda h: h.replace('href="#', f'href="{root}#').replace('src="img/', f'src="{root}img/').replace('href="img/', f'href="{root}img/')
    og = ''.join(f'<meta property="{k}" content="{esc(v)}">\n' for k, v in [('og:type', 'article'), ('og:site_name', C['place']), ('og:title', title),
                 ('og:description', desc), ('og:url', canon), ('og:image', img or SITE + 'og.jpg'), ('og:locale', 'ko_KR')]) + '<meta name="twitter:card" content="summary_large_image">\n'
    return (f'<!doctype html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n'
            f'<title>{esc(title)}</title>\n<meta name="description" content="{esc(desc)}">\n{NOINDEX}<link rel="canonical" href="{canon}">\n{og}'
            f'{rel(FONT)}\n<script type="application/ld+json">\n{json.dumps(ld, ensure_ascii=False).replace("<", chr(92) + "u003c")}\n</script>\n{STYLE}\n</head>\n<body>\n'
            f'<a class="skip" href="#main">본문 바로가기</a>\n{DRAFT}{rel(SHELL[0])}\n<main id="main">\n{main}\n</main>\n{rel(SHELL[1])}\n{rel(SHELL[2])}\n{TRACK}</body>\n</html>\n')


def body_html(p, root):
    figs = [f and f'<figure><img src="{f}" alt="{esc(p["title"])} 사진 {i + 1}" loading="{"eager" if i == 0 else "lazy"}" decoding="async"></figure>' for i, f in enumerate(p['files'])]
    out, used, para = [], set(), []
    def flush():
        if para: out.append('<p>' + '<br>'.join(esc(l) for l in para) + '</p>'); para.clear()
    # 줄 단위 약속: 빈 줄 = 문단 끝, '## '로 시작하는 줄 = 소제목, 한 줄에 [사진N]만 = 그 사진
    for line in p['body'].replace('\r\n', '\n').strip().split('\n'):
        t = line.strip()
        m = re.fullmatch(r'\[사진(\d+)\]', t)
        if not t:
            flush()
        elif m and 0 < int(m[1]) <= len(figs):
            flush(); used.add(int(m[1]) - 1)
            if figs[int(m[1]) - 1]: out.append(figs[int(m[1]) - 1])
        elif t.startswith('## ') and t[3:].strip():
            flush(); out.append(f'<h2>{esc(t[3:].strip())}</h2>')
        else:
            para.append(t)
    flush()
    return '\n'.join(out + [f for i, f in enumerate(figs) if i not in used and f])


# 본문 규칙 자체 점검(소제목 바로 아래 줄이 문단으로 남는지, 태그가 글자로 남는지)
assert body_html({'body': '가\n\n## 소\n나 <b>\r\n다\n[사진1]\n라', 'files': ['a.jpg'], 'title': 't'}, '') == (
    '<p>가</p>\n<h2>소</h2>\n<p>나 &lt;b&gt;<br>다</p>\n<figure><img src="a.jpg" alt="t 사진 1" loading="eager" decoding="async"></figure>\n<p>라</p>')
# 사진 1을 못 받아도 [사진2] 자리에는 2번 사진이 나온다
assert body_html({'body': '[사진1]\n가\n[사진2]', 'files': ['', 'b.jpg'], 'title': 't'}, '') == (
    '<p>가</p>\n<figure><img src="b.jpg" alt="t 사진 2" loading="lazy" decoding="async"></figure>')


org = {'@type': 'LocalBusiness', '@id': SITE + '#store', 'name': C['place'], 'url': SITE}
for p in D['posts']:
    canon, root = f'{SITE}blog/{p["id"]}/', '../../'
    desc = cut(re.sub(r'\[사진\d+\]|^## ', ' ', p['body'], flags=re.M), 150)
    img = canon + cover(p) if cover(p) else ''
    ld = {'@context': 'https://schema.org', '@type': 'BlogPosting', 'headline': p['title'], 'datePublished': p['date'], 'dateModified': p['updated'],
          'mainEntityOfPage': canon, 'author': org, 'publisher': org, 'description': desc} | ({'image': img} if img else {})
    main = (f'<article class="post"><p class="k"><a href="../">소식</a></p><h1>{esc(p["title"])}</h1><time datetime="{p["date"]}">{kday(p["date"])}</time>\n'
            f'<div class="body">\n{body_html(p, root)}\n</div>\n<p class="back"><a class="pill" href="{C["call"]}">전화 문의</a><a class="pill line" href="../">소식 목록</a></p></article>')
    open(f'blog/{p["id"]}/index.html', 'w', encoding='utf-8').write(page(root, f'{p["title"]} | {C["place"]}', desc, canon, main, ld, img))

os.makedirs('blog', exist_ok=True)
mine = cards(items(0, False), '../')
blog_desc = cut(f'{C["place"]}의 {C.get("news", "매장 소식")}과 네이버 블로그 글을 최신순으로 모았습니다. {HOME_DESC}'.strip(), 155)
lst = (f'<section class="sec"><div class="wrap"><h1 class="h-page">소식</h1><p class="sub">{esc(blog_desc)}</p>'
       + (f'<h2 class="h-sub">{C.get("news", "매장 소식")}</h2>{mine}' if D['posts'] else '')
       + (f'<h2 class="h-sub">네이버 블로그 최근 글</h2>{cards([x for x in items(NAVER_N, False) if x["out"]], "../")}' if D['naver'] else '')
       + f'<p class="more-links"><a href="{esc(C["blog"])}" target="_blank" rel="noopener">네이버 블로그 전체 보기 ›</a></p></div></section>')
open('blog/index.html', 'w', encoding='utf-8').write(page('../', f'소식 | {C["place"]}', blog_desc, SITE + 'blog/', lst,
                                                         {'@context': 'https://schema.org', '@type': 'Blog', 'name': f'{NAME} 소식', 'url': SITE + 'blog/', 'publisher': org}))

home = items(NAVER_N)[:HOME_N]
if all(x['out'] for x in home):  # 첫 화면 카드가 모두 블로그 글이면 앞머리 '네이버 블로그'는 빼고 분류만
    home = items(NAVER_N, False)[:HOME_N]
news = (cards(home, '') if home else '') + f'<p class="more-links"><a href="blog/">소식 전체 보기 ›</a><a href="{esc(C["blog"])}" target="_blank" rel="noopener">네이버 블로그 ›</a></p>'
a, b = idx.index('<!--news-->') + len('<!--news-->'), idx.index('<!--/news-->')
open('index.html', 'w', encoding='utf-8').write(idx[:a] + '\n' + news + '\n' + idx[b:])

last = max([x['date'] for x in home] + [C['built']])
urls = [(SITE, last), (SITE + 'blog/', last)] + [(f'{SITE}blog/{p["id"]}/', p['updated']) for p in D['posts']]
open('sitemap.xml', 'w').write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                               + ''.join(f'  <url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n' for u, d in urls) + '</urlset>\n')
json.dump({k: D[k] for k in ('naver', 'posts')}, open('blog/data.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
# shortcut: 공개 저장소는 60일 동안 변화가 없으면 정해진 시간 자동 작업이 꺼진다(깃허브 문서) → 달마다 한 줄 바꿔 커밋이 생기게 한다
open('blog/checked.txt', 'w').write(datetime.now(KST).strftime('%Y-%m') + '\n')

assert '<!--news-->' in open('index.html', encoding='utf-8').read() and all(os.path.isfile(f'blog/{p["id"]}/index.html') for p in D['posts'])
print('소식 갱신: 네이버', len(D['naver']), '어드민', len(D['posts']), '첫 화면', len(home))
