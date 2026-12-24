# -*- coding: utf-8 -*-
"""Builds the owner's status site (one index.html with tabs + pictures) from what the looks saved. BOOKKEEPING ONLY.

It decides nothing about waves: every wave point, entry, stop and target is taken from the monitor's state exactly
as the look wrote it. This script only (1) keeps an archive of setups, (2) follows a taken setup on 1m candles with
the owner's fixed rules (stop behind C, breakeven after the five's end, targets 100/161.8/261.8%) and adds up R,
(3) draws the saved marking with chart.py, (4) writes the pages.

  python site/build.py --prev prev_dir --out out_dir [--who claude|gpt] [--placeholder]
prev_dir = the previous build (branch gh-pages), may be missing. out_dir = the new build.
One site, two monitors (owner, 20 Dec 2026): the Claude monitor is the root page, the GPT monitor lives in gpt/.
Each has its own watcher (WATCHER_URL is set per run by the workflow), its own archive and pictures.
"""
import argparse, html, json, os, shutil, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))

import re
_u = os.environ.get('WATCHER_URL', '')
_m = re.search(r'https://script\.google\.com/macros/s/[A-Za-z0-9_-]+/exec', _u)
_i = None if _m else re.search(r'AKfycb[A-Za-z0-9_-]{50,}', _u)      # only the deployment id was pasted
if _i:
    _m = re.match('.*', 'https://script.google.com/macros/s/' + _i.group(0) + '/exec')
print('watcher address: %d chars given, %s' % (len(_u), 'recognised' if _m else 'NOT recognised (expected https://script.google.com/macros/s/.../exec)'))
if _m:
    os.environ['WATCHER_URL'] = _m.group(0)      # tolerate quotes, spaces or a whole pasted line around the address
sys.path.insert(0, os.path.dirname(HERE))
import chart, mon  # noqa: E402

TZ = 1
M1 = 60000
NAMES = ['100%', '161,8%', '261,8%']
FRACS = {'v1': [0.25, 0.75, 0.0], 'v2': [0.25, 0.25, 0.5]}


def num(x, d=2):
    return ('%.*f' % (d, x)).replace('.', ',')


def rr(x):
    return ('%+.1f' % x).replace('.', ',') + ' R'


def now_ms():
    return int(time.time() * 1000)


def ts(ms, f='%d.%m %H:%M'):
    return chart.fmt_t(ms, TZ, f)


def health(d, st):
    """Lights for the page header: 0 = fine, 1 = attention, 2 = broken. Only reads what the watcher reports."""
    try:
        with urllib.request.urlopen(mon.url(), timeout=40) as r:
            g = json.loads(r.read().decode('utf-8'))
    except Exception:
        g = {}
    now = d.get('now') or now_ms()
    mins = lambda ms: int(round(ms / 60000.0))
    o = []
    age = (now - d['lastTick']) / 1000.0 if d.get('lastTick') else 1e9
    o.append(('Сторож уровней', 0 if age < 240 else 1 if age < 900 else 2,
              'проверяет цену каждую минуту · последняя проверка в %s' % ts(d['lastTick'], '%H:%M') if age < 1e8 else 'нет данных о проверках'))
    pe = g.get('price_err')
    o.append(('Цена с биржи', 2 if pe is None or pe >= 5 else 1 if pe else 0, 'идёт без сбоев' if pe == 0 else 'нет ответа сторожа' if pe is None else 'сбой: %d минут без цены' % pe))
    try:
        la = now - chart.parse_t(st.get('updated'), TZ)
        o.append(('Взгляд на график', 0 if la < 150 * 60000 else 1 if la < 300 * 60000 else 2,
                  'последний в %s · сегодня %s из %s' % (ts(now - la, '%H:%M'), d.get('fires', '?'), d.get('maxFires', '?'))))
    except Exception:
        o.append(('Взгляд на график', 2, 'нет времени последнего взгляда'))
    late = now - d['nextLookAt'] if d.get('nextLookAt') else 0
    if d.get('fires', 0) >= d.get('maxFires', 48):
        o.append(('Побудка взгляда', 1, 'дневной потолок взглядов исчерпан, новые — завтра'))
    elif late > 12 * 60000 or g.get('fire_token_set') is False:
        o.append(('Побудка взгляда', 2, 'сторож не может разбудить взгляд уже %d мин — нужен новый ключ побудки' % mins(late)))
    else:
        o.append(('Побудка взгляда', 0, 'работает' + (' · следующий взгляд по будильнику в %s' % ts(d['nextLookAt'], '%H:%M') if late < 0 else '')))
    tg = g.get('bot_token_set') and g.get('chat_linked')
    o.append(('Telegram-бот', 0 if tg else 2, 'подключён' if tg else 'не подключён'))
    return o


def adapt_file(path, now):
    """The GPT monitor keeps its state in a file (live/plan.json of its private repository), not at a watcher.
    Bring it to the shape the rest of this script expects. Nothing about waves is decided here."""
    import datetime
    p = json.load(open(path, encoding='utf-8'))
    st = p.get('state') or {}
    ms = lambda iso: int(datetime.datetime.fromisoformat(str(iso).replace('Z', '+00:00')).timestamp() * 1000)
    try:
        st['updated'] = chart.fmt_t(ms(st.get('updated') or p.get('reviewedUTC')), TZ)
    except Exception:
        pass
    for sc in st.get('scenarios') or []:
        if isinstance(sc.get('dir'), str):
            sc['dir'] = sc['dir'].lower()
    jr = []
    for j in st.get('journal') or []:
        if isinstance(j, dict):
            try:
                jr.append('%s %s' % (ts(ms(j.get('reviewedUTC'))), j.get('text', '')))
            except Exception:
                jr.append(str(j.get('text', '')))
        else:
            jr.append(str(j))
    st['journal'] = jr
    price = p.get('price')
    try:
        price = chart.fetch('ETHUSDT', '1m', 2, None)[-1][4]
    except Exception:
        pass
    return {'ok': True, 'state': st, 'price': price, 'levels': p.get('levels') or [], 'now': now, 'from_file': True}


GPT_PAUSED = '22.12'   # the owner stopped the GPT monitor completely on this day; set '' when it is resumed


def health_file(d, st):
    now = d['now']; o = []
    if GPT_PAUSED:
        t = 'остановлено владельцем %s' % GPT_PAUSED
        return [('Монитор GPT', 1, t + ' — данные ниже не обновляются'), ('Взгляд на график', 1, t),
                ('Сторож уровней', 1, t), ('Сигнал в Telegram', 1, t)]
    try:
        la = now - chart.parse_t(st.get('updated'), TZ)
        day = (st.get('looks_by_day') or {}).get(ts(now, '%Y-%m-%d'), '?')
        o.append(('Взгляд на график', 0 if la < 150 * 60000 else 1 if la < 300 * 60000 else 2, 'последний в %s · сегодня %s' % (ts(now - la, '%H:%M'), day)))
    except Exception:
        o.append(('Взгляд на график', 2, 'нет времени последнего взгляда'))
    o.append(('Расписание взглядов', 0, 'каждые 2 часа; побудки вне очереди пока нет'))
    o.append(('Сторож уровней', 0, 'раз в минуту сверяет цену с уровнями и шлёт сигнал в Telegram; взгляд не будит; с сайта не проверяется'))
    o.append(('Сигнал в Telegram', 0, 'приходит по уровням и по готовому плану; с сайта не проверяется'))
    return o


def look_t(u):
    try:
        return ts(chart.parse_t(u, TZ))
    except Exception:
        return str(u or '—')


def candles_1m(start_ms, end_ms):
    """Closed 1m candles with open time in [start_ms, end_ms), oldest first."""
    out, end = [], end_ms
    for _ in range(12):
        n = min(1500, int((end - start_ms) / M1) + 3)
        if n <= 0:
            break
        k = chart.fetch('ETHUSDT', '1m', n, end)
        if not k:
            break
        out = [c for c in k if c[0] >= start_ms] + out
        if k[0][0] <= start_ms or len(k) < 2:
            break
        end = k[0][0] - 1
        time.sleep(0.3)
    seen, res = set(), []
    for c in sorted(out):
        if c[0] not in seen and c[0] + M1 <= end_ms:
            seen.add(c[0]); res.append(c)
    return res


def key_of(sc):
    st = sc['five'].get('start') or sc['five'].get('i')
    return '%s-%s' % (sc['dir'], st[0].replace('-', '').replace(' ', '-').replace(':', '')[4:])


def same(rec, sc):
    a, b = rec['snap']['five'], sc['five']
    if rec['dir'] != sc['dir']:
        return False
    return (a.get('start') or [0])[0] == (b.get('start') or [1])[0] or (a.get('v') or [0])[0] == (b.get('v') or [1])[0]


def targets_of(sc):
    plan = sc.get('plan') or {}
    t = list(plan.get('targets') or [])
    five = sc['five']
    c = (sc.get('abc') or {}).get('C')
    if len(t) < 3 and isinstance(c, list) and five.get('start') and five.get('v'):
        ln = abs(five['v'][1] - five['start'][1]); sg = 1 if sc['dir'] == 'long' else -1
        t = t + [round(c[1] + sg * ln * m, 2) for m in (1.0, 1.618, 2.618)][len(t):]
    return t[:3]


def simulate(rec, now):
    """Follows a taken setup candle by candle. Prices and rules come from the saved plan."""
    sc = rec['snap']; plan = sc['plan']; long = rec['dir'] == 'long'
    e, s0 = float(plan['entry']), float(plan['stop']); risk = abs(e - s0)
    tg = targets_of(sc)
    be_at = float(plan.get('breakeven_at') or sc['five'].get('v', sc['five'].get('end'))[1])
    sim = rec.get('sim')
    if not sim:
        c = (sc.get('abc') or {}).get('C')
        start = chart.parse_t(c[0], TZ) if isinstance(c, list) else now - 3600000
        k = candles_1m(start, now)
        hit = [x for x in k if (x[2] >= e if long else x[3] <= e)]
        if not hit:
            return
        sim = {'entry_t': hit[0][0], 't': hit[0][0], 'stop': s0, 'be': False, 'next': 0, 'hits': [], 'closed': None,
               'v1': {'left': 1.0, 'R': 0.0}, 'v2': {'left': 1.0, 'R': 0.0}}
        k = [x for x in k if x[0] > sim['t']]
        rec['entry_time'] = chart.fmt_t(sim['entry_t'], TZ)
    else:
        k = candles_1m(sim['t'] + M1, now) if not sim['closed'] else []
    pnl = lambda p: ((p - e) if long else (e - p)) / risk
    for (t, o, h, l, c) in k:
        sim['t'] = t
        if sim['closed']:
            break
        if (l <= sim['stop']) if long else (h >= sim['stop']):          # stop first: the careful reading of a candle
            for v in ('v1', 'v2'):
                sim[v]['R'] += sim[v]['left'] * pnl(sim['stop']); sim[v]['left'] = 0.0
            sim['hits'].append(['безубыток' if sim['be'] else 'стоп', t, sim['stop']])
            sim['closed'] = t
            break
        while sim['next'] < len(tg) and ((h >= tg[sim['next']]) if long else (l <= tg[sim['next']])):
            i = sim['next']
            for v in ('v1', 'v2'):
                f = min(FRACS[v][i], sim[v]['left'])
                sim[v]['R'] += f * pnl(tg[i]); sim[v]['left'] = round(sim[v]['left'] - f, 6)
            sim['hits'].append(['цель ' + NAMES[i], t, tg[i]])
            sim['next'] += 1
        if sim['v2']['left'] <= 0:
            sim['closed'] = t
            break
        if not sim['be'] and ((h >= be_at) if long else (l <= be_at)):
            sim['be'] = True; sim['stop'] = e
    rec['sim'] = sim


APP_HEAD = ('<link rel="manifest" href="manifest.webmanifest"><meta name="theme-color" content="#111827">'
            '<link rel="icon" href="icon-192.png"><link rel="apple-touch-icon" href="icon-192.png">'
            '<meta name="mobile-web-app-capable" content="yes">'
            '<script>if("serviceWorker" in navigator)navigator.serviceWorker.register("sw.js").catch(function(){})</script>')


def app_files(a):
    """Files that let a phone install the page as an app (icon on the home screen, opens without the browser bar)."""
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app')
    for f in ('icon-192.png', 'icon-512.png', 'icon-maskable-512.png'):
        shutil.copy(os.path.join(src, f), os.path.join(a.out, f))
    name = 'Волны ETH — ' + WHO[a.who]
    man = {'name': name, 'short_name': {'claude': 'Волны ETH', 'gpt': 'Волны GPT', 'lab': 'Волны Лаб'}[a.who], 'lang': 'ru', 'start_url': './', 'scope': './',
           'display': 'standalone', 'background_color': '#111827', 'theme_color': '#111827',
           'icons': [{'src': 'icon-192.png', 'sizes': '192x192', 'type': 'image/png'}, {'src': 'icon-512.png', 'sizes': '512x512', 'type': 'image/png'},
                     {'src': 'icon-maskable-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'}]}
    json.dump(man, open(os.path.join(a.out, 'manifest.webmanifest'), 'w', encoding='utf-8', newline='\n'), ensure_ascii=False)
    # network first, so the app always shows the fresh page; nothing is cached
    open(os.path.join(a.out, 'sw.js'), 'w', encoding='utf-8', newline='\n').write(
        "self.addEventListener('install',function(e){self.skipWaiting()});self.addEventListener('activate',function(e){e.waitUntil(self.clients.claim())});"
        "self.addEventListener('fetch',function(e){});\n")


def draw(rec, path, end=None):
    sc = dict(rec['snap'])
    if rec.get('entry_time'):
        sc['entry_time'] = rec['entry_time']
    if rec['status'] in ('in_trade', 'done') and sc.get('plan'):
        sc['phase'] = 'in_trade'
    tmp = path + '.json'
    json.dump({'scenarios': [sc]}, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False)
    a = argparse.Namespace(state=tmp, id=sc['id'], tz=TZ, symbol='ETHUSDT', tf='5m', bars=300, end=end, spec=None, out=path,
                           pad=0.12, width=1500, height=900)
    try:
        chart.scen(a)
        ok = True
    except BaseException as ex:  # a picture must never stop the page
        print('picture failed', rec['key'], type(ex).__name__); ok = False
    os.remove(tmp)
    return ok


PHASE = {'wait_618': 'пятёрка есть, жду откат к 0,618', 'at_618': 'цена у 0,618, читаю A-B-C', 'plan': 'план готов, жду слом',
         'in_trade': 'в сделке', 'no_five': 'пятёрки нет'}


def esc(x):
    return html.escape(str(x), quote=True)


def side(rec):
    return 'ЛОНГ' if rec['dir'] == 'long' else 'ШОРТ'


def plan_rows(rec, price=None):
    sc = rec['snap']; plan = sc.get('plan') or {}
    if not plan.get('entry'):
        return []
    e, s = float(plan['entry']), float(plan['stop']); risk = abs(e - s); long = rec['dir'] == 'long'
    tg = targets_of(sc)
    o = [('Вход (слом)', num(e) + ((' · ' + ts(chart.parse_t(rec['entry_time'], TZ))) if rec.get('entry_time') else ''), ''),
         ('Стоп', '%s (риск %s = %s%%)' % (num(s), num(risk), num(risk / e * 100)), '')]
    for i, t in enumerate(tg):
        o.append(('Цель ' + NAMES[i], '%s (%s)' % (num(t), rr(abs(t - e) / risk)), ''))
    sim = rec.get('sim')
    if sim:
        o.append(('Стоп сейчас', 'в безубытке (%s)' % num(e) if sim['be'] else num(sim['stop']), ''))
        o.append(('Что сработало', ', '.join('%s (%s)' % (h[0], ts(h[1])) for h in sim['hits']) or 'пока ничего', ''))
        if price and not sim['closed']:
            u = ((price - e) if long else (e - price)) / risk
            o.append(('Сейчас на бумаге', '%s при цене %s' % (rr(u), num(price)), 'pos' if u > 0 else 'neg'))
        for v, nm in (('v1', 'Вариант №1 (25/75)'), ('v2', 'Вариант №2 (25/25/50)')):
            x = sim[v]
            o.append((nm, 'взято %s, в рынке %d%% позиции' % (rr(x['R']), round(x['left'] * 100)), ''))
    return o


def block(rec, price=None):
    sc = rec['snap']; ttl = sc.get('title') or sc['id']
    o = ['<article class="card %s">' % rec['dir'], '<h3><span class="tag">%s</span> %s</h3>' % (side(rec), esc(ttl))]
    if rec.get('pic'):                               # owner: the chart first, the numbers after it
        o.append('<a class="pic" href="img/%s.png?v=%d"><img loading="lazy" src="img/%s.png?v=%d" alt="%s"></a>' % (rec['key'], rec['last_seen'] // 60000, rec['key'], rec['last_seen'] // 60000, esc(ttl)))
    if rec['status'] == 'potential':
        o.append('<p class="lead">Фаза: <b>%s</b></p>' % esc(PHASE.get(sc.get('phase'), sc.get('phase'))))
    if rec['status'] == 'no_entry':
        o.append('<p class="lead">Снят без входа %s</p>' % ts(rec['closed_at']))
    if rec['status'] == 'done':
        sim = rec['sim']
        o.append('<p class="lead">Закрыт %s. Итог: <b>Вариант №1 %s</b>, <b>Вариант №2 %s</b></p>' % (ts(sim['closed']), rr(sim['v1']['R']), rr(sim['v2']['R'])))
    if sc.get('note'):
        o.append('<p class="note">%s</p>' % esc(sc['note']))
    rows = plan_rows(rec, price)
    if rows:
        o.append('<table class="kv">' + ''.join('<tr><th>%s</th><td class="%s">%s</td></tr>' % (esc(a), c, esc(b)) for a, b, c in rows) + '</table>')
    o.append('<p class="meta">сетап %s · замечен %s · обновлён %s</p></article>' % (rec['key'], ts(rec['first_seen']), ts(rec['last_seen'])))
    return '\n'.join(o)


CSS = """
:root{--bg:#f4f5f7;--card:#fff;--ink:#1c2330;--mut:#687385;--line:#e3e6ec;--acc:#2962ff;--up:#089981;--dn:#f23645}
@media(prefers-color-scheme:dark){:root{--bg:#12151b;--card:#1b2029;--ink:#e8ebf1;--mut:#97a1b3;--line:#2b323f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{padding:18px 16px 0;max-width:1100px;margin:0 auto}h1{font-size:22px;margin:0 0 4px}.stamp{color:var(--mut);font-size:14px;margin:0 0 12px}
nav{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--line);z-index:5}
nav div{max-width:1100px;margin:0 auto;display:flex;gap:4px;overflow-x:auto;padding:8px 12px}
nav button{font:inherit;font-weight:600;white-space:nowrap;border:0;background:none;color:var(--mut);padding:8px 12px;border-radius:8px;cursor:pointer}
nav button.on{background:var(--acc);color:#fff}nav button b{font-weight:600;opacity:.75}
main{max-width:1100px;margin:0 auto;padding:16px}section{display:none}section.on{display:block}
.card{background:var(--card);border:1px solid var(--line);border-left:5px solid var(--up);border-radius:12px;padding:16px;margin:0 0 18px}
.card.short{border-left-color:var(--dn)}.card.plain{border-left-color:var(--line)}
h2{font-size:18px;margin:22px 0 10px}h3{font-size:18px;margin:0 0 8px}.tag{font-size:12px;letter-spacing:.04em;padding:2px 8px;border-radius:6px;background:var(--up);color:#fff;vertical-align:middle}
.short .tag{background:var(--dn)}.lead{margin:0 0 8px}.note{margin:0 0 12px;padding:8px 12px;border-left:3px solid var(--line);color:var(--mut)}
table{border-collapse:collapse;width:100%;margin:0 0 12px;font-size:15px}th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:top}
.kv th{font-weight:500;color:var(--mut);width:40%}td.pos,.pos{color:var(--up);font-weight:700}td.neg,.neg{color:var(--dn);font-weight:700}
img{display:block;width:100%;height:auto;border-radius:8px;border:1px solid var(--line);background:#fff}
.meta,footer{color:var(--mut);font-size:13px}.meta{margin:10px 0 0}footer{max-width:1100px;margin:0 auto;padding:0 16px 30px}
ul{padding-left:20px;margin:0}li{margin:0 0 6px}.big{display:flex;gap:12px;flex-wrap:wrap;margin:0 0 14px}
.big div{flex:1 1 200px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 16px}.big span{display:block;color:var(--mut);font-size:13px}.big b{font-size:24px}
.hl{background:var(--card);border:1px solid var(--line);border-radius:12px;margin:0 0 12px}.hl summary{list-style:none;cursor:pointer;padding:10px 14px;font-weight:600;display:flex;gap:10px;align-items:center;flex-wrap:wrap}.hl summary::-webkit-details-marker{display:none}
.dot{width:12px;height:12px;border-radius:50%;background:var(--up);flex:none;box-shadow:0 0 0 4px rgba(8,153,129,.18)}.hl.s1>summary .dot,.dot.s1{background:#f5a623;box-shadow:0 0 0 4px rgba(245,166,35,.2)}.hl.s2>summary .dot,.dot.s2{background:var(--dn);box-shadow:0 0 0 4px rgba(242,54,69,.2)}
.hl small{font-weight:400;color:var(--mut)}.hl table{margin:0;font-size:14px}.hl td{padding:6px 14px}.hl td:first-child{white-space:nowrap}.hl .dot{display:inline-block;width:9px;height:9px;box-shadow:none;margin-right:8px}
.who{display:flex;gap:6px;margin:0 0 12px}.who a{font-weight:700;text-decoration:none;color:var(--mut);padding:7px 18px;border-radius:999px;border:1px solid var(--line);background:var(--card)}.who a.on{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.pic{display:block;margin:0 0 14px}.empty{color:var(--mut);padding:20px 0}.scroll{overflow-x:auto}
"""

JS = """
var bs=document.querySelectorAll('nav button'),ss=document.querySelectorAll('main section');
function go(id){var ok=false;ss.forEach(function(s){var on=s.id==id;s.classList.toggle('on',on);ok=ok||on});
 if(!ok){id='work';ss[0].classList.add('on')}bs.forEach(function(b){b.classList.toggle('on',b.dataset.t==id)});}
bs.forEach(function(b){b.onclick=function(){history.replaceState(null,'','#'+b.dataset.t);go(b.dataset.t);window.scrollTo(0,0)}});
go((location.hash||'#work').slice(1));
var hl=document.getElementById('hl'),built=+hl.dataset.t,base=+hl.dataset.s;
function tick(){var m=Math.floor((Date.now()-built)/60000),lvl=base,site=document.getElementById('site'),sd=document.getElementById('sited');
 var t=m<1?'только что':m<60?m+' мин назад':Math.floor(m/60)+' ч '+(m%60)+' мин назад',sl=m<=50?0:m<=120?1:2;
 site.textContent=(sl==2?'не обновляется: ':sl==1?'обновление задерживается: ':'обновляется примерно каждые 15 минут · ')+'последнее обновление '+t;sd.className='dot s'+sl;if(sl>lvl)lvl=sl;
 hl.className='hl s'+lvl;document.getElementById('hlt').textContent=lvl==0?'Все системы работают':lvl==1?'Есть замечание':'Есть сбой';
 document.getElementById('hla').textContent='обновлено '+t+(sl==2?' — данные на странице старые':'');}
tick();setInterval(tick,30000);
"""


WHO = {'claude': 'Claude', 'gpt': 'GPT', 'lab': 'Лаборатория'}
SUB = {'claude': '', 'gpt': 'gpt/', 'lab': 'lab/'}


def switch(who):
    """The Claude / GPT / Lab switch at the top of every page. Claude is the root, the others are in their folders."""
    up = '' if who == 'claude' else '../'
    return '<p class="who">' + ''.join('<a%s href="%s">%s</a>' % (' class="on"' if k == who else '', (up + SUB[k]) or './', WHO[k])
                                       for k in ('claude', 'gpt', 'lab')) + '</p>'


def placeholder(a):
    os.makedirs(a.out, exist_ok=True)
    page = ['<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
            '<meta name="robots" content="noindex,nofollow"><meta http-equiv="refresh" content="900">' + APP_HEAD + '<title>Волны ETH — %s</title><style>%s</style></head><body>' % (WHO[a.who], CSS),
            '<header>%s<h1>Монитор волн ETH · %s</h1><p class="stamp">Проверено %s (UTC+1)</p></header>' % (switch(a.who), WHO[a.who], ts(now_ms())),
            '<main><article class="card plain"><h3>Этот монитор ещё не подключён</h3><p class="lead">Когда монитор %s заработает и его сторож будет подключён к сайту, здесь появятся его сетапы, картинки и статистика — в том же виде, что и у Claude.</p></article></main>' % WHO[a.who],
            '</body></html>']
    open(os.path.join(a.out, 'index.html'), 'w', encoding='utf-8', newline='\n').write('\n'.join(page))
    app_files(a)
    print('placeholder page for', a.who)


def lab_page(a):
    """The lab: the same setups as Claude's page, judged by the lab's own, changing entry conditions.
    It reads Claude's finished archive (--base) and the lab's own data from its separate storage. It writes nothing back."""
    import copy
    now = now_ms()
    recs = json.load(open(os.path.join(a.base, 'setups.json'), encoding='utf-8'))
    try:
        lab = mon.call({'a': 'lab_get'}).get('lab') or {}
    except Exception as ex:
        sys.exit('cannot read the lab data: ' + type(ex).__name__)
    os.makedirs(a.out, exist_ok=True)
    try:
        sims = json.load(open(os.path.join(a.prev, 'sims.json'), encoding='utf-8'))
    except Exception:
        sims = {}
    rv = lab.get('reviews') or {}
    t0 = chart.parse_t(lab['started'], TZ) if lab.get('started') else now
    rows = []                                       # one row per taken setup: what the monitor got, what the lab would have got
    for r in recs:
        if r['status'] not in ('done', 'in_trade') or not r.get('sim'):
            continue
        x = rv.get(r['key']) or {}
        et = r['sim'].get('entry_t', 0)
        row = {'r': r, 'x': x, 'main': r['sim'], 'counted': bool(x) and et >= t0 and x.get('judged') == 'before', 'lab': r['sim'], 'what': 'как у монитора'}
        row['live'] = 'вживую' if row['counted'] else 'до запуска лаборатории' if et < t0 else 'после исхода'
        if not x:
            row['what'] = 'ещё не разобран'; row['live'] = '—'
        elif x.get('take') is False:
            row['lab'] = None; row['what'] = 'лаборатория пропустила бы'
        elif x.get('entry') or x.get('stop'):
            r2 = copy.deepcopy(r); pl = r2['snap']['plan']
            if x.get('entry'): pl['entry'] = x['entry']
            if x.get('stop'): pl['stop'] = x['stop']
            k = '%s|%s|%s' % (r['key'], pl['entry'], pl['stop'])
            r2.pop('entry_time', None); r2['sim'] = sims.get(k); r2.pop('sim') if not r2['sim'] else None
            try:
                simulate(r2, now)
            except Exception as ex:
                print('lab simulate failed', r['key'], type(ex).__name__)
            if r2.get('sim'):
                sims[k] = r2['sim']
            row['lab'] = r2.get('sim'); row['what'] = 'свой вход %s, стоп %s' % (num(float(pl['entry'])), num(float(pl['stop'])))
        rows.append(row)
    json.dump(sims, open(os.path.join(a.out, 'sims.json'), 'w', encoding='utf-8', newline='\n'))
    R = lambda sim, v='v1': 0.0 if not sim else sim[v]['R']
    fin = lambda w: w['r']['status'] == 'done' and (w['lab'] is None or w['lab'].get('closed'))
    cnt = [w for w in rows if w['counted'] and fin(w)]
    hist = [w for w in rows if w['x'] and fin(w)]

    def score(ws, title):
        o = '<h2>%s</h2><div class="big">' % title
        for nm, f in (('Монитор, как есть', lambda w: R(w['main'])), ('Лаборатория, свои условия', lambda w: R(w['lab']))):
            v = [f(w) for w in ws]
            o += '<div><span>%s · вариант №1</span><b class="%s">%s</b><span>%d сетапов · плюс %d, ноль %d, минус %d</span></div>' % (
                nm, 'pos' if sum(v) > 0 else 'neg', rr(sum(v)), len(v), sum(q > 0.005 for q in v), sum(abs(q) <= 0.005 for q in v), sum(q < -0.005 for q in v))
        return o + '</div>'

    def pic(r):
        return '<a class="pic" href="../img/%s.png"><img loading="lazy" src="../img/%s.png" alt=""></a>' % (r['key'], r['key']) if r.get('pic') else ''

    # --- comparison
    s = ''
    if cnt:
        s += score(cnt, 'Вживую: решение принято до исхода')
    else:
        s += '<h2>Вживую: решение принято до исхода</h2><article class="card plain"><p class="lead">Таких сетапов пока нет.</p><p class="note">Сюда идут только сетапы, по которым лаборатория вынесла решение по графику, обрезанному на минуте входа. Это честный счёт: он и покажет, работают ли её условия.</p></article>'
    if hist:
        s += score(hist, 'На истории: нынешние условия на всех закрытых сетапах')
        s += '<p class="note">Осторожно: условия подобраны по этим же самым сделкам, поэтому здесь лаборатория выглядит лучше, чем есть. Это подгонка, а не доказательство. Доказательство — счёт «вживую».</p>'
    s += '<h2>Все взятые сетапы</h2><article class="card plain scroll"><table><tr><th>Сетап</th><th>Вход</th><th>Монитор</th><th>Лаборатория</th><th>Что сделала лаборатория</th><th>Счёт</th></tr>' + ''.join(
        '<tr><td>%s %s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (side(w['r']), w['r']['key'], esc(w['r'].get('entry_time') or '—'),
            rr(R(w['main'])) + ('' if w['main'].get('closed') else ' (идёт)'), '—' if not w['x'] else rr(R(w['lab'])), esc(w['what']), esc(w['live'])) for w in sorted(rows, key=lambda w: -w['main'].get('entry_t', 0))) + '</table></article>'

    # --- error reviews
    bad = [w for w in rows if w['r']['status'] == 'done' and R(w['main']) < -0.005]
    e = ''
    for w in sorted(bad, key=lambda w: -w['main']['closed']):
        r, x = w['r'], w['x']
        e += '<article class="card %s"><h3><span class="tag">%s</span> Стоп %s · %s</h3>%s' % (r['dir'], side(r), ts(w['main']['closed']), esc(r['key']), pic(r))
        if x.get('analysis'):
            e += '<table class="kv">' + ''.join('<tr><th>%s</th><td>%s</td></tr>' % (n, esc(x[k])) for n, k in (
                ('Что случилось', 'analysis'), ('Что было видно заранее', 'could_see'), ('Вывод', 'lesson'), ('Гипотеза', 'hyp')) if x.get(k)) + '</table>'
        else:
            e += '<p class="note">Ещё не разобран — разбор в течение часа после стопа.</p>'
        e += '<p class="meta">вход %s на %s · стоп %s</p></article>' % (esc(r.get('entry_time') or '—'), num(float(r['snap']['plan']['entry'])), num(float(r['snap']['plan']['stop'])))
    e = e or '<p class="empty">Стопов пока нет.</p>'

    # --- conditions journal
    c = ''
    for q in (lab.get('conditions') or [])[::-1]:
        c += '<article class="card plain"><h3>Версия %s · с %s</h3><p class="lead">%s</p>%s%s</article>' % (
            esc(q.get('v')), esc(q.get('from') or '—'), esc(q.get('text') or ''),
            '<p class="note">Почему: %s</p>' % esc(q['why']) if q.get('why') else '', '<p class="note">Проверка на прошлых сетапах: %s</p>' % esc(q['test']) if q.get('test') else '')
    hy = lab.get('hypotheses') or []
    if hy:
        st_ru = {'watching': 'наблюдаю', 'adopted': 'принята', 'rejected': 'отклонена'}
        c += '<h2>Гипотезы</h2><article class="card plain scroll"><table><tr><th>№</th><th>Гипотеза</th><th>Статус</th><th>За</th><th>Против</th></tr>' + ''.join(
            '<tr><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%d</td></tr>' % (esc(h.get('id')), esc(h.get('text')), st_ru.get(h.get('status'), esc(h.get('status'))),
                                                                              len(h.get('for') or []), len(h.get('against') or [])) for h in hy) + '</table></article>'
    c = c or '<p class="empty">Условий пока нет.</p>'

    work = [w for w in rows if w['r']['status'] == 'in_trade']
    wk = ''.join('<article class="card %s"><h3><span class="tag">%s</span> %s</h3>%s<p class="lead">Монитор: в сделке, сейчас взято %s. Лаборатория: <b>%s</b></p>%s</article>' % (
        w['r']['dir'], side(w['r']), esc(w['r']['snap'].get('title') or w['r']['key']), pic(w['r']), rr(R(w['main'])), esc(w['what']),
        '<p class="note">%s</p>' % esc(w['x']['why']) if w['x'].get('why') else '') for w in work) or '<p class="empty">Сейчас сетапов в работе нет.</p>'

    upd = lab.get('checked') or lab.get('updated'); age = (now - chart.parse_t(upd, TZ)) if upd else None
    lvl = 2 if age is None else 0 if age < 3 * 3600000 else 1 if age < 8 * 3600000 else 2
    hbox = ('<details id="hl" class="hl s%d" data-t="%d" data-s="%d"><summary><span class="dot"></span><span id="hlt"></span><small id="hla"></small></summary><table>'
            '<tr><td><span class="dot s%d"></span>Разбор ошибок</td><td>%s</td></tr><tr><td><span id="sited" class="dot"></span>Сайт</td><td id="site"></td></tr></table></details>') % (
        lvl, now, lvl, lvl, 'после каждого стопа, проверка раз в час · последняя %s' % esc(look_t(upd)) if upd else 'ещё не запускался')
    tabs = [('work', 'В работе', len(work), wk), ('err', 'Разбор ошибок', len(bad), e), ('cond', 'Условия входа', len(lab.get('conditions') or []), c), ('stats', 'Сравнение', None, s)]
    page = ['<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
            '<meta name="robots" content="noindex,nofollow"><meta http-equiv="refresh" content="900">' + APP_HEAD + '<title>Волны ETH — %s</title><style>%s</style></head><body>' % (WHO[a.who], CSS),
            '<header>%s<h1>Монитор волн ETH · Лаборатория</h1><p class="stamp">Обновлено %s (UTC+1) · версия условий %s</p>%s'
            '<p class="note">Эксперимент: те же сетапы, что у Claude, но лаборатория разбирает каждый стоп и сама меняет свои условия входа. На основной монитор и его правила она не влияет.</p></header>' % (
                switch(a.who), ts(now), esc(lab.get('version') or '—'), hbox),
            '<nav><div>' + ''.join('<button data-t="%s">%s%s</button>' % (i, t, '' if n is None else ' <b>%d</b>' % n) for i, t, n, _ in tabs) + '</div></nav><main>']
    page += ['<section id="%s">%s</section>' % (i, body) for i, _, _, body in tabs]
    page += ['</main><footer>Лаборатория ордера не ставит. R считается по свечам 1m, без комиссий. Это эксперимент, не совет.</footer>', '<script>%s</script></body></html>' % JS]
    open(os.path.join(a.out, 'index.html'), 'w', encoding='utf-8', newline='\n').write('\n'.join(page))
    app_files(a)
    print('lab built: taken %d, stops %d, counted %d' % (len(rows), len(bad), len(cnt)))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--prev', default='prev'); ap.add_argument('--out', default='out')
    ap.add_argument('--who', default='claude', choices=sorted(WHO)); ap.add_argument('--placeholder', action='store_true'); ap.add_argument('--state-file'); ap.add_argument('--base', default='out')
    a = ap.parse_args()
    if a.placeholder:
        return placeholder(a)
    if a.who == 'lab':
        return lab_page(a)
    now = now_ms()
    try:
        d = adapt_file(a.state_file, now) if a.state_file else mon.call({'a': 'get'})
    except Exception as ex:
        sys.exit('cannot read the state: ' + type(ex).__name__)
    if not d.get('ok') or not d.get('state'):
        sys.exit('no state from the watcher: site left as it was')
    st = d['state']; price = d.get('price')
    os.makedirs(os.path.join(a.out, 'img'), exist_ok=True)
    try:
        recs = json.load(open(os.path.join(a.prev, 'setups.json'), encoding='utf-8'))
    except Exception:
        recs = []
    UNFINISHED = ('five_building', 'no_five')       # a five that is not complete yet is a discussion, not a setup: never on the page
    live = [s for s in st.get('scenarios', []) if s.get('five') and s.get('dir') and s.get('phase') not in UNFINISHED]
    recs = [r for r in recs if not (r['status'] == 'potential' and (r.get('snap') or {}).get('phase') in UNFINISHED)]
    seen = set()
    for sc in live:
        plan_e = (sc.get('plan') or {}).get('entry')
        if sc.get('phase') == 'in_trade' and any(r['status'] == 'done' and same(r, sc) and (r['snap'].get('plan') or {}).get('entry') == plan_e for r in recs):
            continue                                # this trade is already closed in the archive; the look just has not dropped it yet
        rec = next((r for r in recs if r['status'] in ('potential', 'in_trade') and same(r, sc)), None)
        if rec and rec['status'] == 'in_trade' and sc.get('phase') != 'in_trade':
            try:                                    # same five, new reading: close the books on the taken trade first
                simulate(rec, now)
            except Exception as ex:
                print('simulate failed', rec['key'], type(ex).__name__)
            if rec.get('sim') and rec['sim']['closed']:
                rec['status'] = 'done'; rec['fresh'] = True; rec = None
        if not rec:
            rec = {'key': key_of(sc), 'sid': sc['id'], 'dir': sc['dir'], 'status': 'potential', 'first_seen': now, 'phases': []}
            if any(r['key'] == rec['key'] for r in recs):
                rec['key'] += '-' + ts(now, '%d%H%M')
            recs.append(rec)
        rec['snap'] = sc; rec['last_seen'] = now; seen.add(rec['key'])
        if not rec['phases'] or rec['phases'][-1][1] != sc.get('phase'):
            rec['phases'].append([now, sc.get('phase')])
        if sc.get('phase') == 'in_trade' and (sc.get('plan') or {}).get('entry'):
            rec['status'] = 'in_trade'
        elif rec['status'] == 'in_trade':          # the look took the signal back
            rec['status'] = 'potential'; rec.pop('sim', None); rec.pop('entry_time', None)
    for rec in recs:
        if rec['status'] == 'potential' and rec['key'] not in seen:
            rec['status'] = 'no_entry'; rec['closed_at'] = now; rec['fresh'] = True
        if rec['status'] == 'in_trade':
            try:
                simulate(rec, now)
            except Exception as ex:
                print('simulate failed', rec['key'], type(ex).__name__)
            if rec.get('sim') and rec['sim']['closed']:
                rec['status'] = 'done'; rec['fresh'] = True
    for rec in recs:                               # pictures: live ones are redrawn, finished ones are kept
        dst = os.path.join(a.out, 'img', rec['key'] + '.png'); old = os.path.join(a.prev, 'img', rec['key'] + '.png')
        if rec['status'] in ('potential', 'in_trade') or rec.pop('fresh', False) or not os.path.exists(old):
            end = None
            if rec['status'] == 'done':
                end = chart.fmt_t(rec['sim']['closed'] + 3 * 3600000, TZ) if rec['sim']['closed'] + 3 * 3600000 < now else None
            elif rec['status'] == 'no_entry' and rec['closed_at'] + 600000 < now:
                end = chart.fmt_t(rec['closed_at'], TZ)
            rec['pic'] = draw(rec, dst, end)
            if not rec['pic'] and os.path.exists(old):
                shutil.copy(old, dst); rec['pic'] = True
        else:
            shutil.copy(old, dst); rec['pic'] = True
    json.dump(recs, open(os.path.join(a.out, 'setups.json'), 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)

    by = lambda s: sorted([r for r in recs if r['status'] == s], key=lambda r: -r.get('closed_at', r.get('last_seen', 0)))
    work, pot, noe, done = by('in_trade'), by('potential'), by('no_entry'), sorted(by('done'), key=lambda r: -r['sim']['closed'])
    cards = lambda lst, empty: '\n'.join(block(r, price) for r in lst) if lst else '<p class="empty">%s</p>' % empty

    w = cards(work, 'Сейчас сетапов в работе нет.')
    w += '<h2>Последние записи монитора</h2><article class="card plain"><ul>' + ''.join('<li>%s</li>' % esc(j) for j in (st.get('journal') or [])[-5:][::-1]) + '</ul></article>'
    lv = sorted([L for L in d.get('levels', []) if not L.get('done')], key=lambda L: -L['price'])
    w += '<h2>Сторож следит за уровнями</h2><article class="card plain">%s</article>' % (
        ' · '.join('%s %s' % ('выше' if L['dir'] == 'above' else 'ниже', num(L['price'])) for L in lv) or 'уровней нет')

    s = ''
    if done:
        s += '<div class="big">'
        for v, nm in (('v1', 'Вариант №1 · 25/75'), ('v2', 'Вариант №2 · 25/25/50')):
            R = [r['sim'][v]['R'] for r in done]
            s += '<div><span>%s</span><b class="%s">%s</b><span>%d сделок · в среднем %s · плюс %d, ноль %d, минус %d</span></div>' % (
                nm, 'pos' if sum(R) > 0 else 'neg', rr(sum(R)), len(R), rr(sum(R) / len(R)), sum(x > 0.005 for x in R), sum(abs(x) <= 0.005 for x in R), sum(x < -0.005 for x in R))
        s += '</div>'
        hits = [h[0] for r in done for h in r['sim']['hits']]
        s += '<h2>Что срабатывало</h2><article class="card plain"><table><tr><th>Событие</th><th>Сколько раз</th></tr>' + ''.join(
            '<tr><td>%s</td><td>%d</td></tr>' % (n, hits.count(n)) for n in ['цель ' + x for x in NAMES] + ['безубыток', 'стоп']) + '</table></article>'
        s += '<h2>Закрытые сделки</h2><article class="card plain scroll"><table><tr><th>Сетап</th><th>Закрыт</th><th>Что сработало</th><th>Вариант №1</th><th>Вариант №2</th></tr>' + ''.join(
            '<tr><td>%s %s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (side(r), r['key'], ts(r['sim']['closed']), esc(', '.join(h[0] for h in r['sim']['hits'])),
                                                                                 rr(r['sim']['v1']['R']), rr(r['sim']['v2']['R'])) for r in done) + '</table></article>'
    else:
        s += '<p class="empty">Закрытых сделок пока нет — итог в R появится после первой.</p>'
    s += '<h2>В работе (ещё не закрыты)</h2><article class="card plain scroll">'
    ws = [r for r in work if r.get('sim')]
    if ws:
        s += '<table><tr><th>Сетап</th><th>Что сработало</th><th>Вариант №1 уже взято</th><th>Вариант №2 уже взято</th></tr>' + ''.join(
            '<tr><td>%s %s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (side(r), r['key'], esc(', '.join(h[0] for h in r['sim']['hits']) or '—'), rr(r['sim']['v1']['R']), rr(r['sim']['v2']['R'])) for r in ws) + '</table>'
    else:
        s += 'Нет.'
    s += '</article><h2>Счётчик сетапов</h2><article class="card plain"><table>' + ''.join('<tr><td>%s</td><td>%d</td></tr>' % x for x in (
        ('в работе', len(work)), ('потенциальных', len(pot)), ('снято без входа', len(noe)), ('отработало', len(done)))) + '</table><p class="meta">Архив ведётся с 20.12.2026.</p></article>'

    hc = health_file(d, st) if d.get('from_file') else health(d, st); worst = max(x[1] for x in hc)
    hbox = ('<details id="hl" class="hl s%d" data-t="%d" data-s="%d"><summary><span class="dot"></span><span id="hlt">%s</span><small id="hla"></small></summary><table>' % (
        worst, now, worst, 'Все системы работают' if worst == 0 else 'Есть замечание' if worst == 1 else 'Есть сбой')
            + ''.join('<tr><td><span class="dot s%d"></span>%s</td><td>%s</td></tr>' % (lv, esc(n), esc(t)) for n, lv, t in hc)
            + '<tr><td><span id="sited" class="dot"></span>Сайт</td><td id="site"></td></tr></table></details>')
    tabs = [('work', 'В работе', len(work), w), ('pot', 'Потенциальные', len(pot), cards(pot, 'Сейчас потенциальных сетапов нет.')),
            ('noe', 'Без входа', len(noe), cards(noe, 'Пока таких нет.')), ('done', 'Отработали', len(done), cards(done, 'Закрытых сделок пока нет.')),
            ('stats', 'Статистика', None, s)]
    page = ['<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
            '<meta name="robots" content="noindex,nofollow"><meta http-equiv="refresh" content="900">' + APP_HEAD + '<title>Волны ETH — %s</title><style>%s</style></head><body>' % (WHO[a.who], CSS),
            '<header>%s<h1>Монитор волн ETH · %s</h1><p class="stamp">Обновлено %s (UTC+1) · цена ETH %s · последний взгляд: %s</p>%s</header>' % (
                switch(a.who), WHO[a.who], ts(now), num(price) if price else '—', esc(look_t(st.get('updated'))), hbox),
            '<nav><div>' + ''.join('<button data-t="%s">%s%s</button>' % (i, t, '' if n is None else ' <b>%d</b>' % n) for i, t, n, _ in tabs) + '</div></nav><main>']
    page += ['<section id="%s">%s</section>' % (i, body) for i, _, _, body in tabs]
    page += ['</main><footer>Монитор ордера не ставит. R считается по свечам 1m по заданным правилам, без комиссий. Это журнал сетапов, не совет.</footer>',
             '<script>%s</script></body></html>' % JS]
    open(os.path.join(a.out, 'index.html'), 'w', encoding='utf-8', newline='\n').write('\n'.join(page))
    app_files(a)
    if a.who == 'claude':
        open(os.path.join(a.out, '.nojekyll'), 'w').write('')
    print(a.who, 'built: work %d, potential %d, no_entry %d, done %d' % (len(work), len(pot), len(noe), len(done)))


if __name__ == '__main__':
    main()
