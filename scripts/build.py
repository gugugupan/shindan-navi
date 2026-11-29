import json,sys,os,urllib.parse,shutil,html,datetime,re,unicodedata
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from sourcekey import product_code

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GA_ID=os.environ.get('GA_ID','')
SITE_HOST='shindan-navi.app'
SITE=f'https://{SITE_HOST}'
META=json.load(open(os.path.join(ROOT,'data/meta.json')))
UPDATED=META['updated']
TODAY=os.environ.get('BUILD_TODAY') or datetime.date.today().isoformat()
DOW='月火水木金土日'

# Game registry (contracts/games.md): one row per title; every game list below and in the page scripts comes from it.
REG=json.load(open(os.path.join(ROOT,'data/games.json')))
# paths a hub slug or a lowercased code must not take (built pages, public/ entries)
RESERVED={'releases','events','voices','item','privacy','feedback','api','fonts','sitemap.xml','robots.txt',*os.listdir(os.path.join(ROOT,'public'))}
def registry_errors(reg):
    err=[]
    def uniq(name,vals):
        vals=[v for v in vals if v is not None]
        for v in {v for v in vals if vals.count(v)>1}: err.append(f'duplicate {name} {v!r}')
    uniq('code',[g['code'] for g in reg]); uniq('slug',[g['slug'] for g in reg]); uniq('label',[g['label'] for g in reg])
    uniq('release label',[l for g in reg for l in g['sources']['releases']])
    uniq('events.bit',[(g['sources']['events'] or {}).get('bit') for g in reg]); uniq('events.sort',[(g['sources']['events'] or {}).get('sort') for g in reg])
    uniq('colour.slot',[(g['colour'] or {}).get('slot') for g in reg])
    slugs={g['slug'] for g in reg}
    for g in reg:
        c,ev=g['code'],g['sources']['events']
        if not re.fullmatch(r'[A-Z][A-Z0-9]{1,7}',c): err.append(f'{c}: bad code')
        if g['slug'] is not None and not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',g['slug']): err.append(f'{c}: bad slug')
        for p in {g['slug'],c.lower()}-{None}:
            if p in RESERVED or re.fullmatch(r'\d{4}-\d{2}',p): err.append(f'{c}: {p!r} is a built path')
        if c.lower() in slugs and c.lower()!=g['slug']: err.append(f'{c}: lowercased code is another game\'s slug')
        if ev and not (isinstance(ev['bit'],int) and 0<ev['bit']<2**30 and ev['bit']&(ev['bit']-1)==0): err.append(f'{c}: events.bit not a power of two < 2^30')
        need=(['slug','short','title_alt','official'] if g['hub'] else [])+(['slug','official','short','chip','colour'] if ev else [])+(['chip','colour'] if g['sources']['voices'] else [])
        for k in dict.fromkeys(need):
            if not g[k]: err.append(f'{c}: {k} missing')
        if g['label'] not in g['sources']['releases']: err.append(f'{c}: label not in sources.releases')
        if g['official_url'] is not None and not urllib.parse.urlparse(g['official_url']).hostname: err.append(f'{c}: official_url has no host')
        # voice topics carry the code (contracts/voices.schema.json allows only letters)
        if g['sources']['voices'] and not re.fullmatch(r'[A-Z]{2,6}',c): err.append(f'{c}: not a voices code (^[A-Z]{{2,6}}$)')
        ic=g['icon']
        if ic and (not os.path.exists(os.path.join(ROOT,'public/gi',ic)) if ic.endswith(('.png','.svg')) else len(ic)!=1): err.append(f'{c}: icon {ic!r} is neither a public/gi/ file nor one character')
    return err
if (_e:=registry_errors(REG)): sys.exit('data/games.json: '+'; '.join(_e))
# events games in /events/ order (events.sort = D1 games.sort_order); voices games: those, then the rest in registry order
EV_REG=sorted((g for g in REG if g['sources']['events']),key=lambda g:g['sources']['events']['sort'])
VOICE_REG=[g for g in EV_REG if g['sources']['voices']]+[g for g in REG if g['sources']['voices'] and not g['sources']['events']]
# titles the home page's 表示中 picker offers: the events games, then the other voices games
HOME_REG=EV_REG+[g for g in VOICE_REG if not g['sources']['events']]
# page-script game lists (slots like /*EV_GAMES*/[]) with the keys the scripts read: name = label, short = chip,
# c / cd = palette colours, bit = events.bit, hub = the hub's slug or ''
PAGE_KEY={'code':lambda g:g['code'],'name':lambda g:g['label'],'short':lambda g:g['chip'],'c':lambda g:g['colour']['light'],
    'cd':lambda g:g['colour']['dark'],'bit':lambda g:g['sources']['events']['bit'],'hub':lambda g:g['slug'] if g['hub'] else ''}
def page_games(rows,keys): return [{k:PAGE_KEY[k](g) for k in keys} for g in rows]
def js(v): return json.dumps(v,ensure_ascii=False).replace('</','<\\/')
OFFICIAL={l:g['official_url'] for g in REG if g['official_url'] for l in g['sources']['releases']}
# items.json `game` -> the row's label: a title's second release label groups and links as that title everywhere
CANON={l:g['label'] for g in REG for l in g['sources']['releases']}
# slug, data game key, official name, common short name
GAMES=[(g['slug'],g['label'],g['official'],g['short']) for g in REG if g['hub']]
# extra names people search with, and the second name in a title page's <title>
ALIAS={g['slug']:g['aliases'] for g in REG if g['hub']}
TITLE_ALT={g['slug']:g['title_alt'] for g in REG if g['hub']}
# Icon next to every game name on every page, by display name (owner decision 2026-11-20): `x.png` = official site
# favicon kept in public/gi/ (identification only, never hotlinked), `x.svg` = an icon we drew ourselves (no official
# asset), otherwise a one-character monogram tile in the game's colour. Never a KONAMI asset for 遊戯王. Titles
# without an icon get their first character.
GAME_ICON={l:g['icon'] for g in REG if g['icon'] for l in g['sources']['releases']}
# display name -> hub slug, for game labels that link their hub
GHUB={l:g['slug'] for g in REG if g['hub'] for l in [g['label'],*g['sources']['releases']]}
OFFDOM=[h for u in OFFICIAL.values() if (h:=urllib.parse.urlparse(u).netloc.replace('www.',''))]+['ws-rose.com','magic.wizards.com','pokemon-card.com']
# gi(name) in every page script (slot /*GICON*/); decorative, the name always sits next to it
GICON_JS=('const GICON = '+json.dumps(GAME_ICON,ensure_ascii=False)+';\n'
    "const gi = n => { const v=GICON[n]||[...String(n||'?')][0].toUpperCase(); return /\\.(png|svg)$/.test(v) ? `<img class=\"gi\" src=\"/gi/${esc(v)}\" width=\"16\" height=\"16\" alt=\"\" aria-hidden=\"true\">` : `<span class=\"gi\" aria-hidden=\"true\">${esc(v)}</span>`; };"
    # gl(name, inner, cls, attrs): a game label as a link to its hub (registry `hub` rows); plain on that hub and for other titles
    +'\nconst GHUB = '+json.dumps(GHUB,ensure_ascii=False)+';\n'
    "const gl = (n,inner,cls='',at='') => { const s=GHUB[n], h=s&&location.pathname!==`/${s}/`; return h ? `<a class=\"gl${cls?' '+cls:''}\" href=\"/${s}/\"${at}>${inner}</a>` : `<span${cls?` class=\"${cls}\"`:''}${at}>${inner}</span>`; };")

# Prices come as 6600円(税込) / 6,050円 / 240円 depending on the source; pages say once that prices include tax.
def price_label(s):
    s=re.sub(r'\s*[（(]税込み?\s*(?:\d+\s*[%％])?[)）]','',s or '').strip()
    return re.sub(r'(?<![\d,.])\d{4,}(?=円)',lambda m:f'{int(m.group()):,}',s)
for _a,_b in [('6600円(税込)','6,600円'),('6600円（税込）','6,600円'),('6600円(税込み)','6,600円'),('6600円(税込10%)','6,600円'),
              ('6,050円','6,050円'),('240円','240円'),('2026年版 1100円','2026年版 1,100円'),('1.5000','1.5000'),('1.5000円','1.5000円'),
              ('値段設定なし','値段設定なし'),('','')]:
    assert price_label(_a)==_b,(_a,price_label(_a))

overrides=json.load(open(os.path.join(ROOT,'data/overrides.json')))
it=json.load(open(os.path.join(ROOT,'data/items.json')))
keep=['id','date','game','name','pack','box','per_box','per_pack','url','thumb','approx']
data=[]
for i in it:
    ov=overrides.get(i['id'],{})
    if ov.get('hide'): continue
    d={k:i.get(k,'') for k in keep}
    d.update({k:v for k,v in ov.items() if k in keep})
    d['game']=CANON.get(d['game'],d['game'])
    if 'url' not in ov and not any(urllib.parse.urlparse(d['url']).netloc.replace('www.','').endswith(x) for x in OFFDOM): d['url']=''
    if d['thumb'] and not d['thumb'].startswith('/'): d['thumb']='/'+d['thumb']
    for k in ('pack','box'): d[k]=price_label(d[k])
    data.append(d)
data.sort(key=lambda d:(d['date'],d['game']))
# released items that left items.json (contracts/releases.md › Archive): only their /item/<id>/ page, marked 発売済み; never
# in the calendars, title / month pages or /. A thumbnail no longer in public/ shows the placeholder (nothing is fetched).
ap=os.path.join(ROOT,'data/items-archive.json')
ARCHIVE=json.load(open(ap)) if os.path.exists(ap) else []
_live={d['id'] for d in data}|{i['id'] for i in it}
archived=[]
for a in ARCHIVE:
    ov=overrides.get(a['id'],{})
    if ov.get('hide') or a['id'] in _live: continue
    d={k:a.get(k,'') for k in keep}
    d.update({k:v for k,v in ov.items() if k in keep})
    d['game']=CANON.get(d['game'],d['game'])
    if 'url' not in ov and not any(urllib.parse.urlparse(d['url']).netloc.replace('www.','').endswith(x) for x in OFFDOM): d['url']=''
    if d['thumb'] and not os.path.exists(os.path.join(ROOT,'public',d['thumb'].lstrip('/'))): d['thumb'],d['approx']='',False
    if d['thumb'] and not d['thumb'].startswith('/'): d['thumb']='/'+d['thumb']
    for k in ('pack','box'): d[k]=price_label(d[k])
    d['archived']=True
    archived.append(d)
archived.sort(key=lambda d:(d['date'],d['game']))
# per-item change date for the sitemap (contracts/releases.md › changed); items the updater has not stamped yet: meta.updated.
# A calendar item wins over a stale archive entry with the same id.
CHANGED={i['id']:i.get('changed') or UPDATED for i in ARCHIVE+it}
def lastmod(items): return max((CHANGED[d['id']] for d in items),default=UPDATED)
used={d['game'] for d in data}
# Thin hubs (docs/design/game-hub.md › 8) are noindex,follow and out of the sitemap and the footer's タイトル別 row. The
# rule reads build inputs only (visible releases, the registry's events bit), so it cannot flap with D1; topics never
# count. Index: ≥ 3 releases or events collected. Thin: < 2 releases without events. Exactly 2 without events: the ten
# title pages that existed before the hubs stay indexed, later hubs do not.
TITLE_PAGES_BEFORE_HUBS={'pokemon','onepiece','mtg','yugioh','duelmasters','weiss','unionarena','gundam','dragonball','digimon'}
_n_rel=__import__('collections').Counter(d['game'] for d in data)
def hub_indexable(g):
    n=_n_rel[g['label']]
    return n>=3 or bool(g['sources']['events']) or (n==2 and g['slug'] in TITLE_PAGES_BEFORE_HUBS)
HUB_INDEX={g['slug']:hub_indexable(g) for g in REG if g['hub']}
_unmapped=sorted({i['game'] for i in it}-{l for g in REG for l in g['sources']['releases']})
if _unmapped: print('WARN: items.json titles without a data/games.json row (sources.releases): '+', '.join(_unmapped),file=sys.stderr)
off={k:v for k,v in OFFICIAL.items() if k in used}
template=open(os.path.join(ROOT,'src/template.html')).read()
template=template.replace('/*GICON*/',GICON_JS).replace('/*DATA*/',json.dumps(data,ensure_ascii=False).replace('</','<\\/')).replace('/*OFFICIAL*/',json.dumps(off,ensure_ascii=False))
months=sorted({d['date'][:7] for d in data})

esc=lambda t: html.escape(str(t),quote=True)
def jd(s):
    y,m,d=map(int,s.split('-')); return datetime.date(y,m,d)
def fmt(s,year=False):
    x=jd(s); return (f'{x.year}/' if year else '')+f'{x.month}/{x.day}({DOW[x.weekday()]})'
def mlabel(ym): y,m=ym.split('-'); return f'{int(y)}年{int(m)}月'
upd=jd(UPDATED); upd_label=f'{upd.year}年{upd.month}月{upd.day}日'

def static_list(items,heading,note,show_game=True):
    if not items: return ''
    days={}
    for d in items: days.setdefault(d['date'],[]).append(d)
    # closed by default (owner 2026-11-24); the full list stays in the HTML for crawlers. The h2 sits outside the
    # summary, which some screen readers expose as a button that flattens a heading inside it
    out=[f'<section class="seo seo-list" aria-labelledby="seo-h"><h2 id="seo-h">{esc(heading)}<span class="ct">（{len(items)}件）</span></h2><details class="seo-fold" id="seo-list"><summary><span class="so">一覧を表示</span><span class="sc">一覧を閉じる</span></summary><p>{esc(note)}</p><div class="seo-days">']
    for k,its in days.items():
        out.append(f'<div class="seo-day"><h3><time datetime="{k}">{fmt(k,True)}</time></h3><ul>')
        for d in its:
            name=esc(d['name'])
            g=(f'<a class="sg" href="/{SLUG[d["game"]]}/">{esc(d["game"])}</a>' if d['game'] in SLUG else f'<span class="sg">{esc(d["game"])}</span>') if show_game else ''
            a=f'<a href="/item/{d["id"]}/">{name}</a>'
            pr=f'<span class="sp">{esc(d["pack"])}</span>' if d['pack'] else ''
            out.append(f'<li>{g}{a}{pr}</li>')
        out.append('</ul></div>')
    out.append('</div></details></section>')
    return ''.join(out)

SLUG={k:s for s,k,n,sh in GAMES}
COMMON_KW=['TCG','トレカ','トレーディングカードゲーム','新弾','発売日','発売スケジュール','カレンダー','拡張パック','ブースターパック','スターターデッキ','予約']

def about_block(heading,paras):
    body=''.join(f'<p>{x}</p>' for x in paras)
    return f'<section class="seo about"><h2>{esc(heading)}</h2>{body}</section>'

# event type names (the API's TYPE_LABELS) for the per-type lines on / and the hubs
def type_labels():
    cts=open(os.path.join(ROOT,'api/src/constants.ts')).read()
    assert 'TYPE_LABELS: Record<string, string> = {' in cts,'TYPE_LABELS not found in api/src/constants.ts'
    block=cts.split('TYPE_LABELS: Record<string, string> = {',1)[1].split('};',1)[0]
    types=dict(re.findall(r"^\s+(\w+): '([^']*)',$",block,re.M))
    lines=[l for l in block.splitlines() if l.strip()]
    if not types or len(types)!=len(lines):
        sys.exit(f"api/src/constants.ts: parsed {len(types)} of {len(lines)} TYPE_LABELS lines (one `code: 'name',` per line)")
    return types
# event landing page locations (/events/<slug>/<loc>/): names from the API's PREFECTURES, URL segments from the Worker's
# PREF_SLUGS (both JIS order), then online
def landing_locs():
    names=re.findall(r"\['JP-\d\d', '([^']+)'\]",open(os.path.join(ROOT,'api/src/constants.ts')).read())
    block=open(os.path.join(ROOT,'api/src/landing.ts')).read().split('PREF_SLUGS = [',1)[1].split('];',1)[0]
    slugs=re.findall(r"'([a-z]+)'",block)
    if len(names)!=47 or len(slugs)!=47: sys.exit(f'api/src: parsed {len(names)} PREFECTURES and {len(slugs)} PREF_SLUGS (47 each)')
    return list(zip(slugs,names))+[('online','オンライン')]
# hub → landing (M4, LANDING_ENABLED only): one static row of the game's /events/<slug>/<loc>/ pages
def hub_landing_links(g):
    if not (LANDING_ENABLED and g['sources']['events']): return ''
    links=''.join(f'<a href="/events/{g["slug"]}/{s}/">{esc(n)}</a>' for s,n in landing_locs())
    return f'<section class="seo lpref" aria-labelledby="lpref-h"><h2 id="lpref-h">都道府県別の{esc(g["short"])}大会・イベント</h2><p>{links}</p></section>'
# hub mode of the release app on the title pages (docs/design/game-hub.md): switcher list, and the voices API for 話題
HUB_REG=[g for g in REG if g['hub']]
def hub_js(slug,key):
    g=next(g for g in HUB_REG if g['slug']==slug)
    c=g['colour'] or {}
    js={'game':key,'hub':{'slug':slug,'code':g['code'],'chip':g['chip'] or g['short'],'short':g['short'],'c':c.get('light'),'cd':c.get('dark')},
        'hubs':[{'slug':h['slug'],'label':h['label'],'short':h['short']} for h in HUB_REG]}
    if VOICES_ENABLED and g['sources']['voices']: js['voicesApi']=EVENTS_API_BASE+'/voices'
    # per-type event counts for the player's location (M2): events games on builds with the Worker API
    if BUILD_EVENTS and g['sources']['events']: js['eventsApi']=EVENTS_API_BASE; js['types']=type_labels()
    return js
# /<code>/ -> /<slug>/ for hub games whose code differs from the slug; both spellings and cases, since hosts differ on
# case and trailing-slash matching
def redirects():
    out=[]
    for g in HUB_REG:
        c=g['code']
        if c.lower()==g['slug']: continue
        out+=[f'/{v}{t} /{g["slug"]}/ 301' for v in (c.lower(),c) for t in ('','/')]
    return '\n'.join(out)+'\n'

def page_def():
    pages=[]
    up=[d for d in data if d['date']>=TODAY]
    soon=[d for d in up if d['date']<=(jd(TODAY)+datetime.timedelta(days=30)).isoformat()]
    gl='・'.join(f'<a href="/{s}/">{esc(sh)}</a>' for s,k,n,sh in GAMES if HUB_INDEX[s])
    pages.append(dict(path='/releases/',slug='releases',og='home',
        title='TCG・トレカ新弾 発売日カレンダー（ポケカ・ワンピ・MTGほか）｜トレカカレンダー',
        desc=f'TCG・トレカ新弾の発売日カレンダー。ポケカ（ポケモンカード）・ワンピカード・MTG・遊戯王・デュエマ・ヴァイス・ユニアリなど{len(used)}タイトルの拡張パック・スターターデッキの発売日と価格を一覧でチェック。お気に入り登録・Googleカレンダー追加にも対応。',
        keywords=COMMON_KW+['ポケカ','ワンピカード','MTG','遊戯王','デュエマ','ヴァイス','ユニアリ'],
        h1='TCG・トレカ新弾 発売日カレンダー',
        lead=f'{len(used)}タイトル・{len(data)}件の新弾／新商品を掲載（{upd_label}更新）',
        crumbs=[('トップ','/'),('新弾カレンダー',None)], js=None,
        list=static_list(soon,'全タイトルの直近30日の発売予定',f'{fmt(TODAY,True)}から30日以内に発売されるTCG・トレカ新弾 {len(soon)}件（上のカレンダーの絞り込みにかかわらず、全タイトルを掲載）。価格は税込。')
            +about_block('新弾カレンダーについて',[
              f'トレカカレンダーの新弾カレンダーは、TCG（トレーディングカードゲーム）の新弾・新商品の発売日をひとつのカレンダーにまとめたページです。ポケモンカード、ONE PIECEカードゲーム、マジック：ザ・ギャザリング、遊戯王OCG、デュエル・マスターズ、ヴァイスシュヴァルツ、UNION ARENA など{len(used)}タイトルの拡張パック・ブースターパック・スターターデッキの発売日と価格（税込）を掲載しています。',
              'タイトルで絞り込んで推しのTCGだけを表示したり、☆でお気に入り登録した商品をまとめて確認・予算計算したりできます。お気に入りの商品は Google カレンダーや iPhone のカレンダーに追加でき、発売日の前日に通知を受け取れます。',
              f'タイトル別の発売日一覧：{gl}']),
        ld_items=soon,lastmod=lastmod(data)))
    for slug,key,name,short in GAMES:
        # every registered hub is built, also with no visible release (its events, topics and landing links stay)
        its=[d for d in data if d['game']==key]
        u=[d for d in its if d['date']>=TODAY]
        al=ALIAS[slug]
        names=list(dict.fromkeys([name,short]+al))
        if u:
            nxt=u[0]; lst=u
            upcoming='、'.join(f'{fmt(d["date"])}「{esc(d["name"])}」' for d in u[:3])
            desc_next=f'次の発売は{fmt(nxt["date"])}「{nxt["name"][:36]}」。'
            lead=f'発売予定 {len(u)}件・次の発売は{fmt(nxt["date"])}（{upd_label}更新）'
            list_head,list_note=f'{short} 新弾の発売予定',f'{name}の今後の発売予定 {len(u)}件。価格は税込。'
            about_next=f'次に発売されるのは{upcoming}です。'
        elif not its:
            lst=[]
            desc_next='現在、発売予定の新弾は掲載していません。'
            lead=f'現在、発売予定の新弾はありません（{upd_label}更新）'
            list_head=list_note=''
            about_next='現在、発売予定の新弾は掲載していません。新しい発売予定が発表され次第掲載します。'
        else:
            # only past releases are left in the data (it keeps ~30 days back); never present them as upcoming
            lst=its[::-1]; last=lst[0]
            desc_next=f'現在、発売予定の新弾は掲載していません（最近の発売は{fmt(last["date"])}「{last["name"][:36]}」）。'
            lead=f'現在、発売予定の新弾はありません・最近の発売は{fmt(last["date"])}（{upd_label}更新）'
            list_head,list_note=f'{short} 最近の発売',f'{name}の最近発売された商品 {len(lst)}件。新しい発売予定が発表され次第掲載します。価格は税込。'
            about_next=f'現在、発売予定の新弾は掲載していません。最近の発売は{fmt(last["date"])}「{esc(last["name"])}」です。'
        # M5 (docs/design/game-hub.md › 8): the title names only what this hub shows on this build (event counts on
        # events games with the Worker API, topics with VOICES_ENABLED); a hub with neither keeps the title page's wording
        g=next(g for g in HUB_REG if g['slug']==slug)
        ev,tp=BUILD_EVENTS and bool(g['sources']['events']),VOICES_ENABLED and g['sources']['voices']
        shows='・'.join(['発売日']+['イベント']*ev+['話題']*tp)
        extra='と、'.join(['選んだ地域の店舗大会・イベント数']*ev+['Xで話題になっていること']*tp)
        # a hub without its own share image (og.py renders none without a real package photo) uses the site's
        pages.append(dict(path=f'/{slug}/',slug=slug,og=slug if os.path.exists(os.path.join(ROOT,'public/og',f'{slug}.png')) else 'home',
            title=f'{short} 新弾 {shows}カレンダー（{TITLE_ALT[slug]}）｜トレカカレンダー' if extra else f'{short} 新弾 発売日一覧（{TITLE_ALT[slug]}）｜トレカカレンダー',
            desc=(f'{name}（{short}）の新弾・拡張パック・スターターデッキの発売日と価格をカレンダーでチェック。{desc_next}{extra}も日ごとに確認でき、お気に入り登録やGoogleカレンダー追加もできます。' if extra else
                  f'{name}（{short}）の新弾・拡張パック・スターターデッキの発売日と価格を一覧でチェック。{desc_next}今後の発売スケジュールをカレンダーで確認、お気に入り登録やGoogleカレンダー追加もできます。'),
            keywords=names+[f'{short} 新弾',f'{short} 発売日']+[f'{short} 大会',f'{short} イベント']*ev+[f'{short} 話題']*tp+COMMON_KW,
            h1=(f'{name} 新弾 {shows}カレンダー' if short in name else f'{name}（{short}）新弾 {shows}カレンダー'),
            lead=lead,
            crumbs=[('トップ','/'),('新弾カレンダー','/releases/'),(f'{short} 新弾',None)], js=hub_js(slug,key),
            list=static_list(lst,list_head,list_note,show_game=False)
                +about_block(f'{short}の新弾情報について',[
                  f'{"・".join(esc(x) for x in names)}の新弾（拡張パック・ブースターパック・スターターデッキなど）の発売日と価格をまとめています。{about_next}',
                  f'カレンダーでは{esc(short)}の発売予定{"".join("と、"+x for x in ["選んだ地域の店舗大会・イベント数"]*ev+["Xで話題になっていること"]*tp)}を表示しています。ほかのタイトルへはカレンダー上のタイトル名から切り替えられ、全タイトルの新弾は<a href="/releases/">新弾カレンダー</a>でまとめて確認できます。気になる商品は☆でお気に入りに追加でき、商品を開いて「カレンダーに追加」を押すと Google カレンダーやスマホのカレンダーに登録できます。'])
                +hub_landing_links(next(g for g in HUB_REG if g['slug']==slug)),
            ld_items=lst,lastmod=lastmod(its),noindex=not HUB_INDEX[slug]))
    for ym in months:
        its=[d for d in data if d['date'].startswith(ym)]
        cnt=__import__('collections').Counter(d['game'] for d in its)
        top='・'.join([g for g,_ in cnt.most_common(5)])
        main_links='・'.join(f'<a href="/{SLUG[g]}/">{esc(g)}</a>' if g in SLUG else esc(g) for g,_ in cnt.most_common(8))
        days=sorted({d['date'] for d in its})
        pages.append(dict(path=f'/{ym}/',slug=ym,og='home',
            title=f'{mlabel(ym)}発売のTCG・トレカ新弾一覧｜トレカカレンダー',
            desc=f'{mlabel(ym)}発売のTCG・トレカ新弾{len(its)}件（{top}ほか）の発売日と価格を一覧でチェック。拡張パック・スターターデッキの発売スケジュールをカレンダーで確認できます。',
            keywords=[f'{mlabel(ym)} 新弾',f'{int(ym[5:])}月 トレカ 発売',f'{int(ym[5:])}月 TCG 新弾']+COMMON_KW,
            h1=f'{mlabel(ym)} TCG・トレカ新弾 発売日一覧',
            lead=f'{len(its)}件・{len(cnt)}タイトル（{upd_label}更新）',
            crumbs=[('トップ','/'),('新弾カレンダー','/releases/'),(mlabel(ym),None)], js={'month':ym},
            list=static_list(its,f'{mlabel(ym)}の発売日一覧',f'{mlabel(ym)}に発売されるTCG・トレカ新弾・新商品 {len(its)}件。価格は税込。')
                +about_block(f'{mlabel(ym)}のTCG新弾について',[
                  f'{mlabel(ym)}は{len(cnt)}タイトル・{len(its)}件の新弾・新商品が発売予定です（{fmt(days[0])}〜{fmt(days[-1])}）。発売件数が多いのは {main_links} です。',
                  'タイトルで絞り込むと、推しのTCGの発売日だけを確認できます。お気に入り登録した商品は、まとめて Google カレンダーやスマホのカレンダーに追加できます。']),
            ld_items=its,lastmod=lastmod(its)))
    return pages

ICO=lambda d:f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{d}</svg>'
# path, name (two parts, joined), icon
# BUILD_EVENTS=0 leaves /events/ out entirely (page, sitemap, tool tabs): hosts without the /api/ Worker (the Pages site before cutover).
BUILD_EVENTS=os.environ.get('BUILD_EVENTS','1')!='0'
EVENTS_API_BASE=os.environ.get('EVENTS_API_BASE','/api/v1')
TOOLS=[('/releases/','新弾','カレンダー',ICO('<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M12 7.5l1.3 3.2 3.2 1.3-3.2 1.3-1.3 3.2-1.3-3.2-3.2-1.3 3.2-1.3z" fill="currentColor" stroke="none"/>')),
       ('/events/','イベント','カレンダー',ICO('<path d="M8 4h8v5a4 4 0 0 1-8 0z"/><path d="M8 6H5.5a2.5 2.5 0 0 0 2.6 3.6M16 6h2.5a2.5 2.5 0 0 1-2.6 3.6M12 13v4M8.5 20h7"/>')),
       ('/voices/','話題','カレンダー',ICO('<path d="M4 5h16v11H9l-4 4v-4H4z"/><path d="M8 9h8M8 12h5"/>'))]
if not BUILD_EVENTS: TOOLS=[t for t in TOOLS if t[0]!='/events/']
# 話題カレンダー (/voices/, contracts/voices.md): VOICES_ENABLED=1 builds the page, its tool tab, the home page's いま話題
# and the VOICES parts of /privacy/. Both pages fetch the snapshots from /api/v1/voices* (D1, docs/design/voices-db.md),
# so like login it is always off with BUILD_EVENTS=0 (no Worker behind that build).
VOICES_ENABLED=BUILD_EVENTS and os.environ.get('VOICES_ENABLED','')=='1'
if not VOICES_ENABLED: TOOLS=[t for t in TOOLS if t[0]!='/voices/']
# Login UI (user control in the corner, sync wording in the legends, LOGIN parts of /privacy/): LOGIN_ENABLED=1, a repo
# variable passed to the Worker build only; always off with BUILD_EVENTS=0 (no Worker behind that build).
LOGIN_ENABLED=BUILD_EVENTS and os.environ.get('LOGIN_ENABLED','')=='1'
# Feedback form (/feedback/, its links in the footer and both corner menus, FEEDBACK parts of /privacy/ and 404.html):
# FEEDBACK_ENABLED=1, Worker build only like LOGIN_ENABLED. TURNSTILE_SITE_KEY is the widget's public site key.
FEEDBACK_ENABLED=BUILD_EVENTS and os.environ.get('FEEDBACK_ENABLED','')=='1'
TURNSTILE_SITE_KEY=os.environ.get('TURNSTILE_SITE_KEY','').strip()
# Event landing pages /events/<slug>/<pref>/ (docs/design/event-landing.md): LANDING_ENABLED=1, Worker build only, writes
# the shell dist/_landing.html the Worker fills from D1 and names the Worker's /events/sitemap.xml in robots.txt. The
# Worker only serves the pages when remote-config.mjs routes them (same variable).
LANDING_ENABLED=BUILD_EVENTS and os.environ.get('LANDING_ENABLED','')=='1'
if FEEDBACK_ENABLED and not re.fullmatch(r'[0-9A-Za-z_-]{10,100}',TURNSTILE_SITE_KEY):
    sys.exit('FEEDBACK_ENABLED=1 needs TURNSTILE_SITE_KEY (the Turnstile widget site key, a repo variable)')
def flags(src):
    # STORE: parts about data kept on the server (login or feedback)
    for tag,keep in (('EVENTS',BUILD_EVENTS),('LOGIN',LOGIN_ENABLED),('NOLOGIN',not LOGIN_ENABLED),
                     ('FEEDBACK',FEEDBACK_ENABLED),('VOICES',VOICES_ENABLED),('LANDING',LANDING_ENABLED),('STORE',LOGIN_ENABLED or FEEDBACK_ENABLED),('NOSTORE',not (LOGIN_ENABLED or FEEDBACK_ENABLED))):
        src=re.sub(rf'<!--{tag}-->(.*?)<!--/{tag}-->\n?',(lambda m:m.group(1)) if keep else '',src,flags=re.S)
    return src
def tooltabs(tool):
    if len(TOOLS)<2: return ''
    return '<nav class="tooltabs" aria-label="ツール">'+''.join(
        f'<a href="{p}" aria-label="{a}{b}"{" aria-current=\"true\"" if p==tool else ""}>{ic}<span>{a}<span class="tl2">{b}</span></span></a>' for p,a,b,ic in TOOLS)+'</nav>'
CORNER_SRC=open(os.path.join(ROOT,'src/corner.html')).read()
# location picker of /events/ and / (src/locpick.html), inserted before the page script at the LOCPICK slot
LOCPICK=re.sub(r'\A<!--.*?-->\n','',open(os.path.join(ROOT,'src/locpick.html')).read(),count=1,flags=re.S).strip()
# event rows shared by /events/ and / (src/evrow.html, window.snEv), inserted before the page script at the EVROW slot
EVROW=re.sub(r'\A<!--.*?-->\n','',open(os.path.join(ROOT,'src/evrow.html')).read(),count=1,flags=re.S).strip()
def corner(tool):
    # logo-row controls of every page: product switch, settings and user together on the right (src/corner.html)
    return flags(re.sub(r'\A<!--.*?-->\n','',CORNER_SRC,count=1,flags=re.S)).replace('<!--TOOLTABS-->',tooltabs(tool)).strip()
def siterow(cur):
    cur_=lambda p:' aria-current="page"' if cur==p else ''
    fb=''
    if FEEDBACK_ENABLED:
        fb=f'<a href="/feedback/"{cur_("/feedback/")}>ご意見・ご要望</a>' if cur=='/feedback/' else f'<a href="/feedback/?from={urllib.parse.quote(cur)}">ご意見・ご要望</a>'
    brand='トレカカレンダー<small>（旧・新弾ナビ）</small>' if cur=='/' else 'トレカカレンダー'
    # the site's one notice about changing prices / dates (owner 2026-11-24: no note paragraphs above the footer)
    return (f'<div><b>{brand}</b><a href="/"{cur_("/")}>トップ</a><a href="/privacy/"{cur_("/privacy/")}>プライバシーポリシー・外部送信について</a>{fb}</div>'
            '<p class="sitenote">価格・日程は変更されることがあります。購入前に公式情報をご確認ください。</p>')
def toolrow(cur):
    if len(TOOLS)<2: return ''
    return '<div><b>ツール</b>'+''.join(f'<a href="{p}"{" aria-current=\"page\"" if cur==p else ""}>{a}{b}</a>' for p,a,b,ic in TOOLS)+'</div>'

def sitenav(cur):
    # thin hubs stay out of the footer (the game switcher still lists every hub)
    g=''.join(f'<a href="/{s}/"{" aria-current=\"page\"" if cur==f"/{s}/" else ""}>{esc(short)}</a>' for s,k,n,short in GAMES if HUB_INDEX[s])
    m=''.join(f'<a href="/{ym}/"{" aria-current=\"page\"" if cur==f"/{ym}/" else ""}>{mlabel(ym)}</a>' for ym in months)
    # タイトル別 / 月別 folded (owner 2026-11-25): the links stay in the HTML, ツール and the site row stay open
    return (f'<nav class="sitenav" aria-label="サイト内リンク">{toolrow(cur)}<details class="sitemore"><summary>タイトル別・月別</summary>'
            f'<div><b>タイトル別</b>{g}</div><div><b>月別</b>{m}</div></details>{siterow(cur)}</nav>')

GA=''
if GA_ID:
    GA=f"""<script>
(function(){{
  if(!/(^|\\.)shindan-navi\\.app$/.test(location.hostname)) return;
  var s=document.createElement('script'); s.async=true; s.src='https://www.googletagmanager.com/gtag/js?id={GA_ID}'; document.head.appendChild(s);
  window.dataLayer=window.dataLayer||[]; window.gtag=function(){{dataLayer.push(arguments);}};
  gtag('js',new Date()); gtag('config','{GA_ID}');
}})();
</script>"""

HUB_TOPICS='<section class="seo hubtp" id="hubTopics" aria-labelledby="hubTopicsH" hidden><h2 id="hubTopicsH">いま話題</h2><div id="hubTopicsBody"></div></section>'
def render(pg):
    url=SITE+pg['path']
    og=f'{SITE}/og/{pg["og"]}.png'
    ld=[]
    if pg['crumbs']:
        ld.append({'@context':'https://schema.org','@type':'BreadcrumbList','itemListElement':[
            {'@type':'ListItem','position':i+1,'name':n,**({'item':SITE+h} if h else {'item':url})} for i,(n,h) in enumerate(pg['crumbs'])]})
    items=pg['ld_items']
    if items:
        ld.append({'@context':'https://schema.org','@type':'ItemList','name':pg['h1'],'numberOfItems':len(items),
            'itemListElement':[{'@type':'ListItem','position':i+1,'name':d['name'],'url':f'{SITE}/item/{d["id"]}/'} for i,d in enumerate(items)]})
    ldjs=''.join(f'<script type="application/ld+json">{json.dumps(x,ensure_ascii=False).replace("</","<\\/")}</script>' for x in ld)
    head=f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(pg['title'])}</title>
<meta name="description" content="{esc(pg['desc'])}">
{'<meta name="robots" content="noindex,follow">'+chr(10) if pg.get('noindex') else ''}<meta name="theme-color" content="#3a43d0">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<link rel="preload" href="/fonts/zen-kaku-400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/dela-gothic-one.woff2" as="font" type="font/woff2" crossorigin>
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="トレカカレンダー">
<meta property="og:locale" content="ja_JP">
<meta property="og:title" content="{esc(pg['title'])}">
<meta property="og:description" content="{esc(pg['desc'])}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{og}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(pg['h1'])}｜トレカカレンダー">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(pg['title'])}">
<meta name="twitter:description" content="{esc(pg['desc'])}">
<meta name="twitter:image" content="{og}">
<meta name="keywords" content="{esc(','.join(dict.fromkeys(pg['keywords'])))}">
{ldjs}
{GA}
<style>:root{{color-scheme:light;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}}body{{margin:0;font:14px system-ui}}img{{max-width:100%}}[hidden]{{display:none!important}}</style>
"""
    page=flags(template).replace('/*PAGE*/null',json.dumps(pg['js'],ensure_ascii=False) if pg['js'] else 'null')
    # code -> label of every registry title, for a logged-in account's マイカレンダー (LOGIN builds only)
    page=page.replace('/*REGLABELS*/{}',js({g['code']:g['label'] for g in REG}) if LOGIN_ENABLED else '{}')
    crumbs=''
    if pg['crumbs']:
        crumbs='<nav class="crumbs" aria-label="パンくず">'+' › '.join(f'<a href="{h}">{esc(n)}</a>' if h else f'<span aria-current="page">{esc(n)}</span>' for n,h in pg['crumbs'])+'</nav>'
    page=page.replace('<!--PAGEHEAD-->',f'{crumbs}<div class="ptitle"><h1>{esc(pg["h1"])}</h1><p>{esc(pg["lead"])}</p></div>')
    page=page.replace('<!--SEOLIST-->',pg['list']).replace('<!--SITENAV-->',sitenav(pg['path']))
    hub=(pg['js'] or {}).get('hub')
    # a hub spans releases, topics and events: no tool tab is the current one
    page=page.replace('<!--CORNER-->',corner(None if hub else '/releases/'))
    page=page.replace('<!--HUBTOPICS-->',HUB_TOPICS if hub and pg['js'].get('voicesApi') else '')
    page=page.replace('<!--LOCPICK-->',LOCPICK if hub and pg['js'].get('eventsApi') else '')
    page=re.sub(r'<title>.*?</title>\n?','',page,count=1)
    split=page.index('<div class="wrap">')
    return head+page[:split]+'</head>\n<body>\n'+page[split:]+'\n</body>\n</html>\n'

# Browser key for the /events/ day-view map (Maps JavaScript API only, HTTP-referrer restricted; public by design). Empty = placeholder.
MAPS_BROWSER_KEY=os.environ.get('MAPS_BROWSER_KEY','').strip()
EVENTS_PAGE=dict(path='/events/',og='events',
    desc='ポケカ・ワンピ・ヴァイス・ヴァンガード・ホロカ・ガンダム・デジモンなど13タイトルの店舗大会・交流会・体験会を、開催日・都道府県・イベント形式で探せるTCGイベントカレンダー。',
    keywords=['TCG イベント','トレカ 大会','店舗大会','ジムバトル','交流会','体験会','ワンピカード 大会','ユニアリ 大会','コナンカード 大会','ポケカ 大会','ガンダムカード 大会','フュージョンワールド 大会','バトスピ 大会','デジカ 大会','ヴァイス 大会','ヴァンガード 大会','シャドバエボルヴ 大会','ホロカ 大会','ラブカ 大会','イベントカレンダー'],
    h1='TCG イベントカレンダー',lead='店舗大会・交流会・体験会を開催日・都道府県・イベント形式で探せます。',js=None)
def render_events():
    src=flags(open(os.path.join(ROOT,'src/events.html')).read())
    site_css=re.search(r'<style>\n(.*?)</style>',template,re.S).group(1)
    brand=re.search(r'<a class="brand".*?</a>',template,re.S).group(0)
    for slot,val in (('/*SITE_CSS*/',site_css),('<!--BRAND-->',brand),("/*API_BASE*/'/api/v1'",json.dumps(EVENTS_API_BASE)),("/*MAPS_KEY*/''",json.dumps(MAPS_BROWSER_KEY)),('<!--LOCPICK-->',LOCPICK),('<!--EVROW-->',EVROW),('/*GICON*/',GICON_JS),
                     ('/*EV_GAMES*/[]',js(page_games(EV_REG,['code','name','c','cd','bit','hub']))))+(
                     (('/*LP_GAMES*/{}',js({g['code']:[g['slug'],g['short']] for g in EV_REG})),) if LANDING_ENABLED else ()):
        assert src.count(slot)==1,slot
        src=src.replace(slot,val)
    src=src.replace('<!--CORNER-->',corner('/events/')).replace('<!--SITENAV-->',f'<nav class="sitenav" aria-label="サイト内リンク">{toolrow("/events/")}{siterow("/events/")}</nav>')
    title=html.unescape(re.search(r'<title>(.*?)</title>',src).group(1))
    src=re.sub(r'<title>.*?</title>\n?','',src,count=1)
    pg=EVENTS_PAGE
    url=SITE+pg['path']
    og=f'{SITE}/og/{pg["og"]}.png'
    head=f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(pg['desc'])}">
<meta name="theme-color" content="#3a43d0">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<link rel="preload" href="/fonts/zen-kaku-400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/dela-gothic-one.woff2" as="font" type="font/woff2" crossorigin>
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="トレカカレンダー">
<meta property="og:locale" content="ja_JP">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(pg['desc'])}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{og}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(pg['h1'])}｜トレカカレンダー">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(pg['desc'])}">
<meta name="twitter:image" content="{og}">
<meta name="keywords" content="{esc(','.join(pg['keywords']))}">
{GA}
<style>:root{{color-scheme:light;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}}body{{margin:0;font:14px system-ui}}img{{max-width:100%}}[hidden]{{display:none!important}}</style>
"""
    split=src.index('<div class="wrap">')
    return head+src[:split]+'</head>\n<body>\n'+src[split:]+'\n</body>\n</html>\n'

# Privacy policy (/privacy/). Each date is the day that variant first went live, set by hand: BASE = 制定 (the policy
# without login), LOGIN = the revision that adds login, published only with LOGIN_ENABLED=1, FEEDBACK = the revision
# that adds the feedback form, published only with FEEDBACK_ENABLED=1, VOICES = the one that adds /voices/ (VOICES_ENABLED=1). Leave a date None until the day its feature
# is enabled. 最終改定日 and the sitemap lastmod are the latest date among the enabled revisions.
PRIVACY_EFFECTIVE_BASE='2026-11-19'
PRIVACY_EFFECTIVE_LOGIN='2026-11-19'
PRIVACY_EFFECTIVE_FEEDBACK='2026-11-19'
PRIVACY_EFFECTIVE_VOICES='2026-11-20'
# VOICES_D1: the revision that drops the /voices/<date>/ pages (D1 only); published with VOICES like VOICES itself
PRIVACY_EFFECTIVE_VOICES_D1='2026-11-22'
# PERSONAL: the revision that adds the home page's マイカレンダー (an account setting); published with LOGIN. Set it to the
# day that code goes live.
PRIVACY_EFFECTIVE_PERSONAL='2026-11-26'
# PERSONAL_PAGES: マイカレンダー also sets the first filters of /releases/, /events/, /voices/ and the hubs; with LOGIN
PRIVACY_EFFECTIVE_PERSONAL_PAGES='2026-11-29'
if LOGIN_ENABLED and not PRIVACY_EFFECTIVE_LOGIN:
    sys.exit('LOGIN_ENABLED=1 needs PRIVACY_EFFECTIVE_LOGIN in scripts/build.py: set it to the date login goes live (YYYY-MM-DD)')
if LOGIN_ENABLED and not (PRIVACY_EFFECTIVE_PERSONAL and PRIVACY_EFFECTIVE_PERSONAL_PAGES):
    sys.exit('LOGIN_ENABLED=1 needs PRIVACY_EFFECTIVE_PERSONAL and PRIVACY_EFFECTIVE_PERSONAL_PAGES in scripts/build.py: set them to the dates those revisions go live (YYYY-MM-DD)')
if FEEDBACK_ENABLED and not PRIVACY_EFFECTIVE_FEEDBACK:
    sys.exit('FEEDBACK_ENABLED=1 needs PRIVACY_EFFECTIVE_FEEDBACK in scripts/build.py: set it to the date the feedback form goes live (YYYY-MM-DD)')
if VOICES_ENABLED and not PRIVACY_EFFECTIVE_VOICES:
    sys.exit('VOICES_ENABLED=1 needs PRIVACY_EFFECTIVE_VOICES in scripts/build.py: set it to the date /voices/ goes live (YYYY-MM-DD)')
PRIVACY_REVISIONS=[d for d,on in ((PRIVACY_EFFECTIVE_LOGIN,LOGIN_ENABLED),(PRIVACY_EFFECTIVE_PERSONAL,LOGIN_ENABLED),(PRIVACY_EFFECTIVE_PERSONAL_PAGES,LOGIN_ENABLED),(PRIVACY_EFFECTIVE_FEEDBACK,FEEDBACK_ENABLED),(PRIVACY_EFFECTIVE_VOICES,VOICES_ENABLED),(PRIVACY_EFFECTIVE_VOICES_D1,VOICES_ENABLED)) if on]
PRIVACY_LASTMOD=max(PRIVACY_REVISIONS,default=PRIVACY_EFFECTIVE_BASE)
PRIVACY_PAGE=dict(path='/privacy/',og='home',h1='プライバシーポリシー',lead='',js=None,
    desc='トレカカレンダーのプライバシーポリシー。アクセス解析（Google アナリティクス）、ブラウザに保存する設定、Cookie、外部サービスへの送信などについて説明します。')
def render_privacy():
    src=open(os.path.join(ROOT,'src/privacy.html')).read()
    if (LOGIN_ENABLED or FEEDBACK_ENABLED) and 'data-owner-fill' in src:
        sys.exit('src/privacy.html still has owner placeholders (data-owner-fill): fill them before building with LOGIN_ENABLED=1 or FEEDBACK_ENABLED=1')
    src=re.sub(r'\A<!--.*?-->\n','',src,count=1,flags=re.S)
    src=flags(src)
    site_css=re.search(r'<style>\n(.*?)</style>',template,re.S).group(1)
    brand=re.search(r'<a class="brand".*?</a>',template,re.S).group(0)
    def day(d):
        e=jd(d); return f'<time datetime="{d}">{e.year}年{e.month}月{e.day}日</time>'
    for slot,val in (('/*SITE_CSS*/',site_css),('<!--BRAND-->',brand),('<!--CORNER-->',corner(None)),('<!--SITENAV-->',sitenav('/privacy/'))):
        assert src.count(slot)==1,slot
        src=src.replace(slot,val)
    src=src.replace('<!--EFFECTIVE-->',day(PRIVACY_EFFECTIVE_BASE))
    assert src.count('<!--REVISED-->')==1
    src=src.replace('<!--REVISED-->',f'（最終改定日：{day(PRIVACY_LASTMOD)}）' if PRIVACY_REVISIONS else '')
    if LOGIN_ENABLED: src=src.replace('<!--REVISED_LOGIN-->',day(PRIVACY_EFFECTIVE_LOGIN)).replace('<!--REVISED_PERSONAL-->',day(PRIVACY_EFFECTIVE_PERSONAL)).replace('<!--REVISED_PERSONAL_PAGES-->',day(PRIVACY_EFFECTIVE_PERSONAL_PAGES))
    if FEEDBACK_ENABLED: src=src.replace('<!--REVISED_FEEDBACK-->',day(PRIVACY_EFFECTIVE_FEEDBACK))
    if VOICES_ENABLED: src=src.replace('<!--REVISED_VOICES-->',day(PRIVACY_EFFECTIVE_VOICES)).replace('<!--REVISED_VOICES_D1-->',day(PRIVACY_EFFECTIVE_VOICES_D1))
    assert '<!--REVISED' not in src
    assert src.count('/*PAGE_FONTS*/')==1  # filled by fonts.py
    title=html.unescape(re.search(r'<title>(.*?)</title>',src).group(1))
    src=re.sub(r'<title>.*?</title>\n?','',src,count=1)
    pg=PRIVACY_PAGE
    url=SITE+pg['path']
    og=f'{SITE}/og/{pg["og"]}.png'
    head=f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(pg['desc'])}">
<meta name="theme-color" content="#3a43d0">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="トレカカレンダー">
<meta property="og:locale" content="ja_JP">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(pg['desc'])}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{og}">
<meta name="twitter:card" content="summary_large_image">
{GA}
<style>:root{{color-scheme:light;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}}body{{margin:0;font:14px system-ui}}img{{max-width:100%}}[hidden]{{display:none!important}}</style>
"""
    split=src.index('<div class="wrap">')
    return head+src[:split]+'</head>\n<body>\n'+src[split:]+'\n</body>\n</html>\n'

# / is the today page (src/home.html). "Today" is computed in the browser (Asia/Tokyo); the page carries the releases
# from HOME_BEFORE days before to HOME_AFTER days after the build day and says so when a visit falls outside them.
HOME_BEFORE,HOME_AFTER=1,14
def home_page():
    t=jd(TODAY)
    lo,hi=(t-datetime.timedelta(days=HOME_BEFORE)).isoformat(),(t+datetime.timedelta(days=HOME_AFTER)).isoformat()
    ev='・TCGイベント' if BUILD_EVENTS else ''
    # 旧・新弾ナビ in the description and the footer brand (sitenav('/')) keeps the old name findable
    return dict(path='/',og='home',lo=lo,hi=hi,
        title=f'今日発売のTCG・トレカ新弾{"とイベント" if BUILD_EVENTS else ""}｜トレカカレンダー',
        desc=('トレカカレンダー（旧・新弾ナビ）で今日発売のTCG・トレカ新弾と、選んだ都道府県で今日開催の店舗大会などTCGイベントをタイトル別にチェック。ポケカ・ワンピ・MTGほか、今週のカレンダーで7日分もひと目で。'
              if BUILD_EVENTS else
              f'トレカカレンダー（旧・新弾ナビ）で今日発売のTCG・トレカ新弾をチェック。ポケカ・ワンピカード・MTG・遊戯王ほか{len(used)}タイトル、今週のカレンダーで7日分の発売予定も確認できます。'),
        keywords=['今日発売','今日 発売 トレカ','TCG 今日','トレカ 新弾 今日','今週 発売 トレカ','新弾ナビ']+(['TCG イベント 今日','店舗大会'] if BUILD_EVENTS else [])+COMMON_KW,
        h1=f'今日発売のTCG・トレカ新弾{"とイベント" if BUILD_EVENTS else ""}',
        lead=f'{len(used)}タイトルの新弾{ev}を、日本時間の「今日」で表示しています（発売情報は{upd_label}更新）。'
             +('イベントは選んだ都道府県（またはオンライン）のものを、タイトル別に表示します。' if BUILD_EVENTS else ''))
HOME_PAGE=home_page()
def render_home():
    pg=HOME_PAGE
    src=re.sub(r'\A<!--.*?-->\n','',open(os.path.join(ROOT,'src/home.html')).read(),count=1,flags=re.S)
    src=flags(src)
    site_css=re.search(r'<style>\n(.*?)</style>',template,re.S).group(1)
    brand=re.search(r'<a class="brand".*?</a>',template,re.S).group(0)
    keep=['id','date','game','name','pack','thumb']
    home={'from':pg['lo'],'until':pg['hi'],'counts':__import__('collections').Counter(d['game'] for d in data),
          'items':[{k:d[k] for k in keep if d.get(k)} for d in data if pg['lo']<=d['date']<=pg['hi']]}
    if VOICES_ENABLED: home['voicesApi']=EVENTS_API_BASE+'/voices/latest'; home['voiceGames']=VOICE_GAME_BLOCK
    # code -> display name of the titles a saved /voices/ or /events/ game filter can hold (表示中 line, 今週のカレンダー)
    home['titles']={g['code']:g['label'] for g in HOME_REG}
    # every registry title (those first): what a logged-in account's マイカレンダー can hold (LOGIN builds)
    if LOGIN_ENABLED: home['regTitles']={g['code']:g['label'] for g in HOME_REG+[g for g in REG if g not in HOME_REG]}
    # event type names for 今日のイベント's per-type line (the API's TYPE_LABELS; /events/ gets them from /events/meta)
    if BUILD_EVENTS: home['types']=type_labels()
    for slot,val in (('/*SITE_CSS*/',site_css),('<!--BRAND-->',brand),('<!--CORNER-->',corner(None)),('<!--SITENAV-->',sitenav('/')),
                     ('<!--H1-->',esc(pg['h1'])),
                     ('/*HOME*/null',json.dumps(home,ensure_ascii=False).replace('</','<\\/')),("/*API_BASE*/'/api/v1'",json.dumps(EVENTS_API_BASE)),('/*GICON*/',GICON_JS),
                     ('/*SHORT*/{}',js({g['label']:g['chip'] for g in HOME_REG})),('/*EV_GAMES*/[]',js(page_games(EV_REG,['code','name','short','c','cd','bit','hub']))))+((('<!--LOCPICK-->',LOCPICK),('<!--EVROW-->',EVROW)) if BUILD_EVENTS else ()):
        assert src.count(slot)==1,slot
        src=src.replace(slot,val)
    src=re.sub(r'<title>.*?</title>\n?','',src,count=1)
    url=SITE+'/'
    og=f'{SITE}/og/{pg["og"]}.png'
    ld=[{'@context':'https://schema.org','@type':'WebSite','name':'トレカカレンダー','alternateName':'新弾ナビ','url':url,'inLanguage':'ja'}]
    ldjs=''.join(f'<script type="application/ld+json">{json.dumps(x,ensure_ascii=False).replace("</","<\\/")}</script>' for x in ld)
    head=f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(pg['title'])}</title>
<meta name="description" content="{esc(pg['desc'])}">
<meta name="theme-color" content="#3a43d0">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<link rel="preload" href="/fonts/zen-kaku-400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/dela-gothic-one.woff2" as="font" type="font/woff2" crossorigin>
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="トレカカレンダー">
<meta property="og:locale" content="ja_JP">
<meta property="og:title" content="{esc(pg['title'])}">
<meta property="og:description" content="{esc(pg['desc'])}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{og}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(pg['h1'])}｜トレカカレンダー">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(pg['title'])}">
<meta name="twitter:description" content="{esc(pg['desc'])}">
<meta name="twitter:image" content="{og}">
<meta name="keywords" content="{esc(','.join(dict.fromkeys(pg['keywords'])))}">
{ldjs}
{GA}
<style>:root{{color-scheme:light;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}}body{{margin:0;font:14px system-ui}}img{{max-width:100%}}[hidden]{{display:none!important}}</style>
"""
    split=src.index('<div class="wrap">')
    return head+src[:split]+'</head>\n<body>\n'+src[split:]+'\n</body>\n</html>\n'

# /feedback/: noindex and not in the sitemap (a form, nothing to find in search; it only works with the Worker setup).
FEEDBACK_PAGE=dict(path='/feedback/',desc='トレカカレンダーへのご意見・ご要望、不具合やデータの誤りのご報告はこちらから。')
def render_feedback():
    src=open(os.path.join(ROOT,'src/feedback.html')).read()
    src=re.sub(r'\A<!--.*?-->\n','',src,count=1,flags=re.S)
    src=flags(src)
    site_css=re.search(r'<style>\n(.*?)</style>',template,re.S).group(1)
    brand=re.search(r'<a class="brand".*?</a>',template,re.S).group(0)
    for slot,val in (('/*SITE_CSS*/',site_css),('<!--BRAND-->',brand),('<!--CORNER-->',corner(None)),
                     ('<!--SITENAV-->',f'<nav class="sitenav" aria-label="サイト内リンク">{toolrow("/feedback/")}{siterow("/feedback/")}</nav>'),
                     ("/*TURNSTILE_SITE_KEY*/''",json.dumps(TURNSTILE_SITE_KEY))):
        assert src.count(slot)==1,slot
        src=src.replace(slot,val)
    assert src.count('/*PAGE_FONTS*/')==1  # filled by fonts.py
    title=html.unescape(re.search(r'<title>(.*?)</title>',src).group(1))
    src=re.sub(r'<title>.*?</title>\n?','',src,count=1)
    pg=FEEDBACK_PAGE
    head=f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(pg['desc'])}">
<meta name="robots" content="noindex">
<meta name="theme-color" content="#3a43d0">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<link rel="canonical" href="{SITE}{pg['path']}">
{GA}
<style>:root{{color-scheme:light;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}}body{{margin:0;font:14px system-ui}}img{{max-width:100%}}[hidden]{{display:none!important}}</style>
"""
    split=src.index('<div class="wrap">')
    return head+src[:split]+'</head>\n<body>\n'+src[split:]+'\n</body>\n</html>\n'

def render_landing():
    src=re.sub(r'\A<!--.*?-->\n','',open(os.path.join(ROOT,'src/landing.html')).read(),count=1,flags=re.S)
    src=flags(src)
    site_css=re.search(r'<style>\n(.*?)</style>',template,re.S).group(1)
    brand=re.search(r'<a class="brand".*?</a>',template,re.S).group(0)
    for slot,val in (('/*SITE_CSS*/',site_css),('<!--BRAND-->',brand),('<!--CORNER-->',corner('/events/')),
                     ('<!--SITENAV-->',f'<nav class="sitenav" aria-label="サイト内リンク">{toolrow("/events/")}{siterow("/events/")}</nav>'),('<!--EVROW-->',EVROW)):
        assert src.count(slot)==1,slot
        src=src.replace(slot,val)
    assert src.count('/*PAGE_FONTS*/')==1  # filled by fonts.py
    assert src.count('<!--LP_MAIN-->')==1 and src.count('<!--/LP_MAIN-->')==1
    title=html.unescape(re.search(r'<title>(.*?)</title>',src).group(1))
    src=re.sub(r'<title>.*?</title>\n?','',src,count=1)
    head=f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<!--LP_HEAD--><title>{esc(title)}</title>
<meta name="robots" content="noindex"><!--/LP_HEAD-->
<meta name="theme-color" content="#3a43d0">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<link rel="preload" href="/fonts/zen-kaku-400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/dela-gothic-one.woff2" as="font" type="font/woff2" crossorigin>
<meta property="og:type" content="website">
<meta property="og:site_name" content="トレカカレンダー">
<meta property="og:locale" content="ja_JP">
<meta property="og:image" content="{SITE}/og/events.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{SITE}/og/events.png">
{GA}
<style>:root{{color-scheme:light;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}}body{{margin:0;font:14px system-ui}}img{{max-width:100%}}[hidden]{{display:none!important}}</style>
"""
    split=src.index('<div class="wrap">')
    return head+src[:split]+'</head>\n<body>\n'+src[split:]+'\n</body>\n</html>\n'
# ---- 話題カレンダー (/voices/): the page and the home block fetch the snapshots from /api/v1/voices* (contracts/voices.md)
VOICES_SRC=open(os.path.join(ROOT,'src/voices.html')).read()
# the voices games and palette of /voices/ and of the home block's topics
VOICE_GAME_BLOCK=page_games(VOICE_REG,['code','name','short','c','cd'])
VOICES_PAGE=dict(path='/voices/',og='voices',
    desc='ポケカ・ワンピ・ユニアリなどTCGのタイトルごとに、X（旧Twitter）のプレイヤーのあいだで話題になっていることをAIが要約。好意的・否定的な反応の割合や代表的な意見をカレンダーで振り返れます。')
def render_voices():
    src=re.sub(r'\A<!--.*?-->\n','',VOICES_SRC,count=1,flags=re.S)
    src=flags(src)
    site_css=re.search(r'<style>\n(.*?)</style>',template,re.S).group(1)
    brand=re.search(r'<a class="brand".*?</a>',template,re.S).group(0)
    counts=__import__('collections').Counter(d['game'] for d in data)
    v={'counts':counts,'api':EVENTS_API_BASE+'/voices'}
    for slot,val in (('/*SITE_CSS*/',site_css),('<!--BRAND-->',brand),('<!--CORNER-->',corner('/voices/')),
                     ('<!--SITENAV-->',f'<nav class="sitenav" aria-label="サイト内リンク">{toolrow("/voices/")}{siterow("/voices/")}</nav>'),
                     ('/*VOICES*/null',json.dumps(v,ensure_ascii=False).replace('</','<\\/')),('/*GICON*/',GICON_JS),('/*VOICE_GAMES*/[]',js(VOICE_GAME_BLOCK))):
        assert src.count(slot)==1,slot
        src=src.replace(slot,val)
    assert src.count('/*PAGE_FONTS*/')==1  # filled by fonts.py
    title=html.unescape(re.search(r'<title>(.*?)</title>',src).group(1))
    src=re.sub(r'<title>.*?</title>\n?','',src,count=1)
    pg=VOICES_PAGE
    url=SITE+pg['path']
    og=f'{SITE}/og/{pg["og"]}.png'
    head=f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(pg['desc'])}">
<meta name="theme-color" content="#3a43d0">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<link rel="preload" href="/fonts/zen-kaku-400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/dela-gothic-one.woff2" as="font" type="font/woff2" crossorigin>
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="トレカカレンダー">
<meta property="og:locale" content="ja_JP">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(pg['desc'])}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{og}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="TCG 話題カレンダー｜トレカカレンダー">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(pg['desc'])}">
<meta name="twitter:image" content="{og}">
{GA}
<style>:root{{color-scheme:light;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}}body{{margin:0;font:14px system-ui}}img{{max-width:100%}}[hidden]{{display:none!important}}</style>
"""
    split=src.index('<div class="wrap">')
    return head+src[:split]+'</head>\n<body>\n'+src[split:]+'\n</body>\n</html>\n'

# ---- /item/<id>/: one static page per visible release, for searches like 「OP-15 発売日」. Every visible item gets one
# (past ones are still searched); an item that leaves items.json loses its page. Only BreadcrumbList JSON-LD (see Data model).
ITEM_SRC=open(os.path.join(ROOT,'src/item.html')).read()
RAW={i['id']:i for i in ARCHIVE+it}
PLACEHOLDER=re.search(r"const PLACEHOLDER = '(.*?)';",template).group(1)
_cnt=__import__('collections').Counter(d['game'] for d in data)
# same colours as the calendar (HUE in src/template.html; ties there sort by localeCompare('ja'), here by code point)
HUE={g:round((i*137.508+230)%360) for i,g in enumerate(sorted(_cnt,key=lambda g:(-_cnt[g],g))+sorted({d['game'] for d in archived}-set(_cnt)))}
ITEM_NEAR=3
TITLE_MAX=60
def norm_kw(t): return re.sub(r'[\s・･:：]','',unicodedata.normalize('NFKC',t)).lower()
def item_code(d):
    """Official product code: the official source key when it is a code, else a code in the name."""
    src=RAW[d['id']].get('source') or {}
    k=src.get('key','')
    if src.get('site')=='official' and k and product_code(k)==k: return k
    return product_code(d['name'])
def jdate(s):
    x=jd(s); return f'{x.year}年{x.month}月{x.day}日({DOW[x.weekday()]})'
def item_page(d,by_game):
    g=d['game']; slug=SLUG.get(g)
    short=next((sh for s,k,n,sh in GAMES if k==g),g)
    code=item_code(d)
    in_name=code and code in re.sub(r'[‐‑‒–—―]','-',unicodedata.normalize('NFKC',d['name']).upper())
    price=[f'価格は{d["pack"]}'] if d['pack'] else []
    if d['box']: price.append(f'1BOX {d["box"]}')
    if d.get('archived'):
        desc=(f'{d["name"]}（{g}）は{jdate(d["date"])}発売の発売済み商品。'+('、'.join(price)+'（税込・発売時）。' if price else '')
              +(f'商品コード {code}。' if code else '')+f'{short}のこれからの新弾はトレカカレンダーでチェック。')
    else:
        desc=(f'{d["name"]}（{g}）の発売日は{jdate(d["date"])}。'+('、'.join(price)+'（税込）。' if price else '')
              +(f'商品コード {code}。' if code else '')+f'{short}の新弾の発売日・価格をトレカカレンダーでチェック。')
    crumbs=[('トップ','/'),('新弾カレンダー','/releases/')]+([(f'{short} 新弾',f'/{slug}/')] if slug else [])+[(d['name'],None)]
    lst=by_game[g]; k=lst.index(d)
    near=lst[max(0,k-ITEM_NEAR):k+ITEM_NEAR+1]
    # the title names the game unless the product name already does (「グローリー・エコー」 alone could be any TCG);
    # past ~60 characters the game, then the brand go first, so the product name and 発売日 stay visible in results
    nn=norm_kw(d['name'])
    tag='' if any(norm_kw(x) in nn for x in [g,short,*ALIAS.get(slug,[])]) else f'（{short}）'
    head=f'{d["name"]}{"" if not code or in_name else f"【{code}】"}'
    cands=[f'{head}{tag} 発売日・価格｜トレカカレンダー',f'{head} 発売日・価格｜トレカカレンダー',f'{head} 発売日・価格']
    title=next((t for t in cands if len(t)<=TITLE_MAX),cands[-1])
    return dict(path=f'/item/{d["id"]}/',d=d,code=code,short=short,slug=slug,near=near,crumbs=crumbs,
        title=title,desc=desc,
        keywords=[x for x in (code and f'{code} 発売日',f'{short} 新弾',f'{short} 発売日') if x]+['発売日','価格','トレカ','TCG'])
def item_body(pg):
    d=pg['d']; g=d['game']; ym=d['date'][:7]; sold=d.get('archived')
    img=(f'<img class="th" src="{esc(d["thumb"])}" alt="{esc(d["name"])}">' if d['thumb'] else
         f'<span class="th none" role="img" aria-label="{esc(d["name"])}（画像準備中）">{PLACEHOLDER}<small>画像準備中</small></span>')
    if d['approx']: img+='<p class="ap" title="シリーズのキービジュアル等のため、実際のパッケージと異なる場合があります">参考画像（実際の商品と異なる場合あり）</p>'
    row=lambda t,v:f'<dt>{t}</dt><dd>{v}</dd>'
    title_dd=f'<a href="/{pg["slug"]}/">{esc(g)}</a>' if pg['slug'] else esc(g)
    rows=[row('発売日',f'<time datetime="{d["date"]}">{jdate(d["date"])}</time>'+('（発売済み）' if sold else '')),
          row('発売時の価格' if sold else '価格',f'<span class="num">{esc(d["pack"])}</span>' if d['pack'] else '—')]
    if d['box']: rows.append(row('1BOX',f'<span class="num">{esc(d["box"])}</span>'+(f'（{esc(d["per_box"])}パック入り）' if d['per_box'] else '')))
    if d['per_pack']:
        n=re.search(r'\d+',d['pack'].replace(',',''))
        unit='1パック' if d['per_box'] or (int(n.group()) if n else 0)<1000 else '1セット'  # same rule as the calendar's detail dialog
        rows.append(row('内容',f'{unit}{esc(d["per_pack"])}枚入り'))
    if pg['code']: rows.append(row('商品コード',f'<span class="num">{esc(pg["code"])}</span>'))
    rows.append(row('タイトル',title_dd))
    rows.append(row('発売月',f'<a href="/{ym}/">{mlabel(ym)}のTCG新弾一覧</a>' if ym in months else mlabel(ym)))
    # an archived item is in no calendar: the call to action is the title's upcoming releases instead
    links=[(f'<a class="go" href="/{pg["slug"]}/">{esc(pg["short"])}のこれからの新弾</a>' if pg['slug'] else
            '<a class="go" href="/releases/">これからの新弾を見る</a>') if sold else
           f'<a class="go" href="/releases/#i={d["id"]}">新弾カレンダーで見る</a>']
    if d['url']: links.append(f'<a href="{esc(d["url"])}" target="_blank" rel="noopener">公式商品ページ ↗</a>')
    if g in OFFICIAL: links.append(f'<a href="{esc(OFFICIAL[g])}" target="_blank" rel="noopener">{esc(g)} 公式サイト ↗</a>')
    sold_tag='<span class="pd-sold">発売済み</span>'
    glabel=f'<a class="tag gl" href="/{pg["slug"]}/"><i></i>{esc(g)}</a>' if pg['slug'] else f'<span class="tag"><i></i>{esc(g)}</span>'
    card=(f'<article class="pd-card" style="--h:{HUE[g]}"><div class="pd-img">{img}</div><div>'
          f'<p class="pd-tag">{glabel}{sold_tag if sold else ""}</p><h1>{esc(d["name"])}</h1>'
          f'<dl>{"".join(rows)}</dl><p class="dl-links">{"".join(links)}</p></div></article>')
    lis=''.join(f'<li><time datetime="{x["date"]}">{fmt(x["date"],True)}</time>'
                +(f'<span aria-current="page">{esc(x["name"])}</span>' if x is d else f'<a href="/item/{x["id"]}/">{esc(x["name"])}</a>')+'</li>' for x in pg['near'])
    more=(f'<a class="pd-more" href="/{pg["slug"]}/">{esc(pg["short"])}の新弾をすべて見る</a>' if pg['slug'] else
          f'<a class="pd-more" href="/releases/">新弾カレンダーで{esc(g)}の発売日を見る</a>')
    near=f'<section class="pd-near" aria-labelledby="near-h"><h2 id="near-h">同じタイトルの前後の新弾</h2><ol>{lis}</ol>{more}</section>' if len(pg['near'])>1 else ''
    legend=(f'<p class="legend">発売済みの商品です（新弾カレンダーには載っていません）。価格は発売時の税込価格で、現在の販売状況・価格は公式情報や販売店でご確認ください。</p>' if sold else
            f'<p class="legend">価格は税込（{upd_label}更新）。</p>')
    if d['approx']: legend+='<p class="legend">「参考画像」はシリーズのキービジュアル等のため、実際のパッケージと異なる場合があります。</p>'
    return card+near+legend
def render_item(pg):
    d=pg['d']
    url=SITE+pg['path']
    src=re.sub(r'\A<!--.*?-->\n','',ITEM_SRC,count=1,flags=re.S)
    site_css=re.search(r'<style>\n(.*?)</style>',template,re.S).group(1)
    brand=re.search(r'<a class="brand".*?</a>',template,re.S).group(0)
    crumbs='<nav class="crumbs" aria-label="パンくず">'+' › '.join(f'<a href="{h}">{esc(n)}</a>' if h else f'<span aria-current="page">{esc(n)}</span>' for n,h in pg['crumbs'])+'</nav>'
    for slot,val in (('/*SITE_CSS*/',site_css),('<!--BRAND-->',brand),('<!--CORNER-->',corner(None)),('<!--SITENAV-->',sitenav(pg['path'])),
                     ('<!--CRUMBS-->',crumbs),('<!--ITEM-->',item_body(pg))):
        assert src.count(slot)==1,slot
        src=src.replace(slot,val)
    src=re.sub(r'<title>.*?</title>\n?','',src,count=1)
    # our own thumbnail as the share image (portrait, so a small card); a stand-in (approx) or no image: the site default
    if d['thumb'] and not d['approx']: og,ogm,card=SITE+d['thumb'],'','summary'
    else: og,ogm,card=f'{SITE}/og/home.png','<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">\n','summary_large_image'
    ld={'@context':'https://schema.org','@type':'BreadcrumbList','itemListElement':[
        {'@type':'ListItem','position':i+1,'name':n,'item':SITE+h if h else url} for i,(n,h) in enumerate(pg['crumbs'])]}
    ldjs=f'<script type="application/ld+json">{json.dumps(ld,ensure_ascii=False).replace("</","<\\/")}</script>'
    head=f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(pg['title'])}</title>
<meta name="description" content="{esc(pg['desc'])}">
<meta name="theme-color" content="#3a43d0">
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="トレカカレンダー">
<meta property="og:locale" content="ja_JP">
<meta property="og:title" content="{esc(pg['title'])}">
<meta property="og:description" content="{esc(pg['desc'])}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{og}">
{ogm}<meta property="og:image:alt" content="{esc(d['name'])}">
<meta name="twitter:card" content="{card}">
<meta name="twitter:title" content="{esc(pg['title'])}">
<meta name="twitter:description" content="{esc(pg['desc'])}">
<meta name="twitter:image" content="{og}">
<meta name="keywords" content="{esc(','.join(dict.fromkeys(pg['keywords'])))}">
{ldjs}
{GA}
<style>:root{{color-scheme:light;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}}body{{margin:0;font:14px system-ui}}img{{max-width:100%}}[hidden]{{display:none!important}}</style>
"""
    split=src.index('<div class="wrap">')
    return head+src[:split]+'</head>\n<body>\n'+src[split:]+'\n</body>\n</html>\n'
def item_pages():
    """Calendar items, then archived ones; 同じタイトルの前後の新弾 runs over both, so archived pages stay linked."""
    by_game={}
    for d in sorted(data+archived,key=lambda d:(d['date'],d['game'])): by_game.setdefault(d['game'],[]).append(d)
    return [item_page(d,by_game) for d in data+archived]

dist=os.path.join(ROOT,'dist')
if os.path.isdir(dist): shutil.rmtree(dist)
shutil.copytree(os.path.join(ROOT,'public'),dist)
nf=os.path.join(dist,'404.html')
nf_src=flags(open(nf).read())
open(nf,'w').write(nf_src)
pages=page_def()
for pg in pages:
    d=os.path.join(dist,pg['path'].strip('/'))
    os.makedirs(d,exist_ok=True)
    open(os.path.join(d,'index.html'),'w').write(render(pg))
items=item_pages()
for pg in items:
    d=os.path.join(dist,pg['path'].strip('/'))
    os.makedirs(d,exist_ok=True)
    open(os.path.join(d,'index.html'),'w').write(render_item(pg))
if BUILD_EVENTS:
    os.makedirs(os.path.join(dist,'events'),exist_ok=True)
    open(os.path.join(dist,'events/index.html'),'w').write(render_events())
open(os.path.join(dist,'index.html'),'w').write(render_home())
os.makedirs(os.path.join(dist,'privacy'),exist_ok=True)
open(os.path.join(dist,'privacy/index.html'),'w').write(render_privacy())
if VOICES_ENABLED:
    os.makedirs(os.path.join(dist,'voices'),exist_ok=True)
    open(os.path.join(dist,'voices/index.html'),'w').write(render_voices())
if LANDING_ENABLED:
    open(os.path.join(dist,'_landing.html'),'w').write(render_landing())
if FEEDBACK_ENABLED:
    os.makedirs(os.path.join(dist,'feedback'),exist_ok=True)
    open(os.path.join(dist,'feedback/index.html'),'w').write(render_feedback())
sm=['<?xml version="1.0" encoding="UTF-8"?>','<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
sm.append(f'<url><loc>{SITE}/</loc><lastmod>{UPDATED}</lastmod></url>')
# calendar pages: the newest change among their items; item pages: their own (contracts/releases.md › changed)
for pg in pages:
    if not pg.get('noindex'): sm.append(f'<url><loc>{SITE}{pg["path"]}</loc><lastmod>{pg["lastmod"]}</lastmod></url>')
for pg in items: sm.append(f'<url><loc>{SITE}{pg["path"]}</loc><lastmod>{CHANGED[pg["d"]["id"]]}</lastmod></url>')
if BUILD_EVENTS: sm.append(f'<url><loc>{SITE}{EVENTS_PAGE["path"]}</loc></url>')
if VOICES_ENABLED: sm.append(f'<url><loc>{SITE}{VOICES_PAGE["path"]}</loc></url>')  # the data is in D1: no lastmod at build time
sm.append(f'<url><loc>{SITE}{PRIVACY_PAGE["path"]}</loc><lastmod>{PRIVACY_LASTMOD}</lastmod></url>')
sm.append('</urlset>')
open(os.path.join(dist,'sitemap.xml'),'w').write('\n'.join(sm)+'\n')
# the landing pages' sitemap is the Worker's (indexable pages depend on D1 data and its age)
open(os.path.join(dist,'_redirects'),'w').write(redirects())
open(os.path.join(dist,'robots.txt'),'w').write(f'User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n'+(f'Sitemap: {SITE}/events/sitemap.xml\n' if LANDING_ENABLED else ''))
json.dump([{'path':p['path'],'og':p['og'],'h1':p['h1'],'lead':p['lead'],'js':p['js']} for p in pages+[EVENTS_PAGE]],open(os.path.join(ROOT,'scripts/.pages.json'),'w'),ensure_ascii=False)
venv_py=os.path.join(ROOT,'.venv/bin/python')
if not os.path.exists(venv_py):
    sys.exit('missing .venv: python3 -m venv .venv && .venv/bin/pip install fonttools brotli')
import subprocess
subprocess.run([venv_py,'-I',os.path.join(ROOT,'scripts/fonts.py')],check=True)
print('pages',len(pages),'| item pages',len(items),f'({len(archived)} archived)','| events page',BUILD_EVENTS,'| login',LOGIN_ENABLED,'| feedback',FEEDBACK_ENABLED,
      '| voices',VOICES_ENABLED,'| landing',LANDING_ENABLED,'| items',len(data),'| product links',sum(1 for d in data if d['url']),'| GA',GA_ID or '(none)','| today',TODAY)
