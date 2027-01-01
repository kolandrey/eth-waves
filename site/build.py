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
sys.path.insert(0, HERE)
import video  # noqa: E402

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
        la = now - upd_t(st.get('updated'))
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
        la = now - upd_t(st.get('updated'))
        day = (st.get('looks_by_day') or {}).get(ts(now, '%Y-%m-%d'), '?')
        o.append(('Взгляд на график', 0 if la < 150 * 60000 else 1 if la < 300 * 60000 else 2, 'последний в %s · сегодня %s' % (ts(now - la, '%H:%M'), day)))
    except Exception:
        o.append(('Взгляд на график', 2, 'нет времени последнего взгляда'))
    o.append(('Расписание взглядов', 0, 'каждые 2 часа; побудки вне очереди пока нет'))
    o.append(('Сторож уровней', 0, 'раз в минуту сверяет цену с уровнями и шлёт сигнал в Telegram; взгляд не будит; с сайта не проверяется'))
    o.append(('Сигнал в Telegram', 0, 'приходит по уровням и по готовому плану; с сайта не проверяется'))
    return o


def upd_t(u):
    """Time of the last look -> epoch ms. The look writes 'YYYY-MM-DD HH:MM'; on 1 Jan 2027 it wrote 'DD.MM HH:MM', which
    made the status line show a breakdown that was not there — both forms are read."""
    try:
        return chart.parse_t(u, TZ)
    except Exception:
        m = re.match(r'\s*(\d\d)\.(\d\d)(?:\.(\d{4}))?\s+(\d\d):(\d\d)', u)
        y = int(m.group(3) or time.gmtime(time.time() + TZ * 3600).tm_year)
        t = chart.parse_t('%04d-%s-%s %s:%s' % (y, m.group(2), m.group(1), m.group(4), m.group(5)), TZ)
        return t if t <= now_ms() + 86400000 else chart.parse_t('%04d-%s-%s %s:%s' % (y - 1, m.group(2), m.group(1), m.group(4), m.group(5)), TZ)


def look_t(u):
    try:
        return ts(upd_t(u))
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


MIN_RISK = 0.003     # owner, 26 Dec 2026: in EVERY strategy drop trades where the way to the stop is under 0.3% of the entry price


def tight_view(r):
    """A taken trade whose stop is closer than MIN_RISK is shown and counted as NOT taken (the archive itself is not changed)."""
    p = (r.get('snap') or {}).get('plan') or {}
    if r.get('status') not in ('in_trade', 'done') or not p.get('entry') or not p.get('stop'):
        return r
    e, st = float(p['entry']), float(p['stop'])
    if abs(e - st) >= MIN_RISK * e:
        return r
    v = dict(r); sn = dict(r['snap'])
    sn['note'] = ((sn.get('note') or '') + ' Не взят: до стопа %s%% от цены входа, это меньше 0,3%%.' % num(abs(e - st) / e * 100)).strip()
    v.update(status='no_entry', snap=sn, closed_at=(r.get('sim') or {}).get('entry_t') or r.get('last_seen', 0), tight=True)
    v.pop('sim', None)
    return v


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


def add_v3(rec):
    """Variant №3 (owner, 1 Jan 2027): 25% when price passes the five's end («перехай пятёрки»), then 25% at each of the
    three targets; the stop moves as before. It is DERIVED from what the trade already recorded (breakeven flag and the
    targets reached), so old trades get it without a new pass over the candles."""
    sim = rec.get('sim')
    if not sim:
        return
    sc = rec['snap']; plan = sc.get('plan') or {}
    try:
        e, s0 = float(plan['entry']), float(plan['stop']); risk = abs(e - s0)
        be_at = float(plan.get('breakeven_at') or sc['five'].get('v', sc['five'].get('end'))[1])
        tg = targets_of(sc); hits = [h[0] for h in sim['hits']]; nt = min(sum(h.startswith('цель') for h in hits), len(tg))
        got = bool(sim['be'] or nt)
        R = (0.25 * abs(be_at - e) / risk if got else 0.0) + sum(0.25 * abs(tg[i] - e) / risk for i in range(nt))
        left = 1.0 - (0.25 if got else 0.0) - 0.25 * nt
        if hits and hits[-1] == 'стоп':
            R -= left; left = 0.0
        elif sim['closed']:
            left = 0.0
        sim['v3'] = {'left': round(max(left, 0.0), 6), 'R': R}
    except Exception:
        sim['v3'] = {'left': 0.0, 'R': 0.0}


APP_HEAD = ('<link rel="manifest" href="manifest.webmanifest"><meta name="theme-color" content="#111827">'
            '<link rel="icon" href="icon-192.png"><link rel="apple-touch-icon" href="icon-192.png">'
            '<meta name="mobile-web-app-capable" content="yes">'
            '<script>if("serviceWorker" in navigator)navigator.serviceWorker.register("sw.js").catch(function(){})</script>')


def page_dir(a):
    """Where the page itself goes. Alpha #1 keeps its archive and pictures in the root of the site (the other pages read
    them there), but its page is in c1/, because the root page is the summary table."""
    d = os.path.join(a.out, 'c1') if a.who == 'claude' else a.out
    os.makedirs(d, exist_ok=True)
    return d


def app_files(a):
    """Files that let a phone install the page as an app (icon on the home screen, opens without the browser bar)."""
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app'); a = argparse.Namespace(out=page_dir(a), who=a.who)
    for f in ('icon-192.png', 'icon-512.png', 'icon-maskable-512.png'):
        shutil.copy(os.path.join(src, f), os.path.join(a.out, f))
    name = 'Админка — ' + WHO[a.who]
    man = {'name': name, 'short_name': 'Админка' if a.who == 'home' else WHO[a.who], 'lang': 'ru', 'start_url': './', 'scope': './',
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
    o = [('Вход (по рынку)' if rec.get('mkt') else 'Вход (лимит)' if plan.get('entry_label') else 'Вход (слом)', num(e) + ((' · ' + ts(chart.parse_t(rec['entry_time'], TZ))) if rec.get('entry_time') else ''), ''),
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
        add_v3(rec)
        for v, nm in (('v1', 'Вариант №1 (25/75)'), ('v2', 'Вариант №2 (25/25/50)'), ('v3', 'Вариант №3 (25 на перехае + 25/25/25)')):
            x = sim[v]
            o.append((nm, 'взято %s, в рынке %d%% позиции' % (rr(x['R']), round(x['left'] * 100)), ''))
    return o


def block(rec, price=None, img='img/', extra=''):
    sc = rec['snap']; ttl = sc.get('title') or sc['id']
    head = esc(ttl)
    if rec['status'] == 'done' and rec.get('sim'):   # owner, 26 Dec 2026: a closed trade must say at once how it ended (the plan's
        v = rec['sim']['v1']['R']                    # title has the word «стоп» in it, so every card looked like a stop)
        hit = [h[0] for h in rec['sim']['hits']]; tg = [h.replace('цель ', '') for h in hit if h.startswith('цель')]
        res = ('ПЛЮС %s' % rr(v)) if v > 0.005 else ('СТОП %s' % rr(v)) if v < -0.005 else 'БЕЗУБЫТОК 0 R'
        how = ('взяты цели ' + ', '.join(tg) + ('' if len(tg) == 3 else ', остаток закрыт в безубытке' if 'безубыток' in hit else ', остаток закрыт по стопу')) if tg else ''
        head = '<span style="color:var(--%s)">%s</span>%s <small style="font-weight:400;color:var(--mut)">· план: %s</small>' % (
            'up' if v > 0.005 else 'dn' if v < -0.005 else 'mut', res, (' · ' + how) if how else '', esc(ttl))
    o = ['<article class="card %s">' % rec['dir'], '<h3><span class="tag">%s</span> %s</h3>' % (side(rec), head)]
    if extra:
        o.append(extra)
    if rec.get('pic'):                               # owner: the chart first, the numbers after it
        o.append('<a class="pic" href="%s%s.png?v=%d"><img loading="lazy" src="%s%s.png?v=%d" alt="%s"></a>' % (img, rec['key'], rec['last_seen'] // 60000, img, rec['key'], rec['last_seen'] // 60000, esc(ttl)))
    if rec.get('_c2txt'):
        o.append('<p class="lead">%s</p>' % esc(rec['_c2txt']))
    if rec['status'] == 'potential':
        o.append('<p class="lead">Фаза: <b>%s</b></p>' % esc(PHASE.get(sc.get('phase'), sc.get('phase'))))
    if rec['status'] == 'no_entry':
        o.append('<p class="lead">Снят без входа %s</p>' % ts(rec['closed_at']))
    if rec['status'] == 'done':
        sim = rec['sim']; add_v3(rec)
        o.append('<p class="lead">Закрыт %s. Итог: <b>Вариант №1 %s</b>, <b>Вариант №2 %s</b>, <b>Вариант №3 %s</b></p>' % (ts(sim['closed']), rr(sim['v1']['R']), rr(sim['v2']['R']), rr(sim['v3']['R'])))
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
.pic{display:block;margin:0 0 14px}
.ind{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 14px;margin:0 0 12px}.ind .cap{display:block;color:var(--mut);font-size:13px;margin:0 0 4px}
.chips{margin:0 0 10px}.lamp{display:inline-flex;align-items:center;font-weight:700;font-size:15px;margin:0 18px 4px 0;white-space:nowrap}.lamp i{width:14px;height:14px;border-radius:50%;margin-right:8px;flex:none}.lamp i.g{background:var(--up)}.lamp i.r{background:var(--dn)}.lamp.dim{opacity:.45;font-weight:500}.empty{color:var(--mut);padding:20px 0}.scroll{overflow-x:auto}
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


# Owner, 1 Jan 2027: only the ten lines of the rating he showed stay as strategies, each with its filter built in
# («оставь только эти стратегии… возьми каждую из стратегий со своими настройками»). They are numbered Alpha #1…#10 in the
# order of that screenshot (my reading); keys s1…s10. The old pages (keys claude, c2…c9) are still built, because the new
# ones are made from their archives and pictures, but they are out of the menu — «для внутреннего пользования».
VIEW = {'s1': ('c3', 1), 's2': ('c3', 3), 's3': ('c8', 1), 's4': ('c5', 1), 's5': ('c6', 1),
        's6': ('c3', 0), 's7': ('c8', 3), 's8': ('c6', 0), 's9': ('c8', 2), 's10': ('c3', 2)}      # base page, filter: 1 RSI, 2 divergence, 3 both
FNAME = {0: 'без фильтров', 1: 'фильтр RSI', 2: 'с дивергенцией', 3: 'RSI и дивергенция'}
OLD = {'claude': 'Взгляд', 'c2': 'База 2', 'c3': 'База 3', 'c4': 'База 4', 'c5': 'База 5', 'c6': 'База 6', 'c7': 'База 7', 'c8': 'База 8', 'c9': 'База 9'}
WHO = dict({'home': 'Сводка', 'top': 'Рейтинг', 'gpt': 'GPT', 'lab': 'Лаборатория'}, **OLD)
WHO.update({k: 'Alpha #' + k[1:] for k in VIEW})
# owner, 26 Dec 2026: the page header carries a short name of the strategy ("слом наклонки", "лимитка на 0,618"),
# so that he remembers which page is which
NAME = {'claude': 'Слом волны C', 'c2': 'Слом волны C + откат 5-3-5', 'c3': 'Лимитка на 0,618', 'c4': 'Пробитие наклонки и тест',
        'c5': 'Лимитка на 0,618, только импульс', 'c6': 'Пробой наклонки', 'c7': 'Тест волны 1, только импульс', 'c8': 'Лимитка на 0,5', 'c9': 'Лимитка на 0,786'}
BASE_NAME = dict(NAME)
NAME.update({k: '%s · %s' % (BASE_NAME[b], FNAME[m]) for k, (b, m) in VIEW.items()})
SUB = {'home': '', 'top': 'top/', 'claude': 'c1/', 'c2': 'c2/', 'c3': 'c3/', 'c4': 'c4/', 'c5': 'c5/', 'c6': 'c6/', 'c7': 'c7/', 'c8': 'c8/', 'c9': 'c9/', 'gpt': 'gpt/', 'lab': 'lab/'}
SUB.update({k: k + '/' for k in VIEW})
SHOWN = ('home', 'top') + tuple(sorted(VIEW, key=lambda k: int(k[1:])))   # owner, 1 Jan 2027: the lab is closed; only the ten chosen strategies are shown


def switch(who):
    """The Claude / GPT / Lab switch at the top of every page. Claude is the root, the others are in their folders."""
    up = '' if who == 'home' else '../'      # owner, 26 Dec 2026: the summary table is the site's first page; every strategy lives in its folder
    return '<p class="who">' + ''.join('<a%s href="%s">%s</a>' % (' class="on"' if k == who else '', (up + SUB[k]) or './', WHO[k])
                                       for k in SHOWN) + '</p>'


def placeholder(a):
    os.makedirs(a.out, exist_ok=True)
    page = ['<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
            '<meta name="robots" content="noindex,nofollow"><meta http-equiv="refresh" content="900">' + APP_HEAD + '<title>Админка — %s</title><style>%s</style></head><body>' % (WHO[a.who], CSS),
            '<header>%s<h1>Админка · %s</h1><p class="stamp">Проверено %s (UTC+1)</p></header>' % (switch(a.who), WHO[a.who], ts(now_ms())),
            '<main><article class="card plain"><h3>Этот монитор ещё не подключён</h3><p class="lead">Когда монитор %s заработает и его сторож будет подключён к сайту, здесь появятся его сетапы, картинки и статистика — в том же виде, что и у Claude.</p></article></main>' % WHO[a.who],
            '</body></html>']
    open(os.path.join(page_dir(a), 'index.html'), 'w', encoding='utf-8', newline='\n').write('\n'.join(page).replace('Claude \u2116 ', 'Alpha #'))
    app_files(a)
    print('placeholder page for', a.who)


def lab_state(now):
    """The lab is a full second monitor: its state lives in the lab's own storage (never in the main monitor's)."""
    lab = mon.call({'a': 'lab_get'}).get('lab') or {}
    m = lab.get('mon') or {}
    price = None
    try:
        price = chart.fetch('ETHUSDT', '1m', 2, None)[-1][4]
    except Exception:
        pass
    return {'ok': True, 'state': m.get('state'), 'price': price, 'levels': m.get('levels') or [], 'now': now, 'lab': lab, 'nextLookAt': m.get('next_look_at')}


def health_lab(d, st):
    now = d['now']; lab = d['lab']; o = []
    try:
        la = now - upd_t(st.get('updated'))
        day = (st.get('looks_by_day') or {}).get(ts(now, '%Y-%m-%d'), '?')
        o.append(('Взгляд на график', 0 if la < 150 * 60000 else 1 if la < 300 * 60000 else 2, 'последний в %s · сегодня %s' % (ts(now - la, '%H:%M'), day)))
    except Exception:
        o.append(('Взгляд на график', 2, 'нет времени последнего взгляда'))
    try:
        ga = now - chart.parse_t(lab.get('checked'), TZ)
        o.append(('Проверка уровней', 0 if ga < 50 * 60000 else 1 if ga < 120 * 60000 else 2, 'каждые 20 минут по минутным свечам · последняя в %s' % ts(now - ga, '%H:%M')))
    except Exception:
        o.append(('Проверка уровней', 2, 'ещё не запускалась'))
    o.append(('Разбор стопов', 0, 'сразу после стопа · версия условий %s' % lab.get('version', '—')))
    return o


def lab_tabs(a, lab, recs, now):
    """Extra tabs of the lab page: its stop reviews, its entry conditions, and the comparison of the two groups."""
    rv = lab.get('reviews') or {}
    R = lambda r: r['sim']['v1']['R']
    try:
        main = [tight_view(r) for r in json.load(open(os.path.join(a.base, 'setups.json'), encoding='utf-8'))]
    except Exception:
        main = []
    t0 = chart.parse_t(lab['search_started'], TZ) if lab.get('search_started') else now

    def review(x):
        if not x.get('analysis'):
            return '<p class="note">Ещё не разобран — разбор идёт сразу после стопа, появится в течение получаса.</p>'
        return '<table class="kv">' + ''.join('<tr><th>%s</th><td>%s</td></tr>' % (n, esc(x[k])) for n, k in (
            ('Что случилось', 'analysis'), ('Что было видно заранее', 'could_see'), ('Вывод', 'lesson'), ('Гипотеза', 'hyp')) if x.get(k)) + '</table>'

    def cards(lst, img):
        o = ''
        for r in sorted(lst, key=lambda r: -r['sim']['closed']):
            o += '<article class="card %s"><h3><span class="tag">%s</span> Стоп %s · %s</h3>%s%s<p class="meta">вход %s на %s · стоп %s</p></article>' % (
                r['dir'], side(r), ts(r['sim']['closed']), esc(r['key']),
                '<a class="pic" href="%s%s.png"><img loading="lazy" src="%s%s.png" alt=""></a>' % (img, r['key'], img, r['key']) if r.get('pic') else '',
                review(rv.get(r['key']) or {}), esc(r.get('entry_time') or '—'), num(float(r['snap']['plan']['entry'])), num(float(r['snap']['plan']['stop'])))
        return o
    stop = lambda lst: [r for r in lst if r['status'] == 'done' and r.get('sim') and R(r) < -0.005]
    own, old = stop(recs), [r for r in stop(main) if r['key'] in rv]
    e = '<h2>Стопы лаборатории</h2>' + (cards(own, 'img/') or '<p class="empty">Своих стопов у лаборатории пока нет.</p>')
    if old:
        e += '<h2>Стопы основного монитора, с которых лаборатория начала учиться</h2>' + cards(old, '../img/')

    c = ''
    for q in (lab.get('conditions') or [])[::-1]:
        c += '<article class="card plain"><h3>Версия %s · с %s%s</h3><p class="lead">%s</p>%s%s%s</article>' % (
            esc(q.get('v')), esc(q.get('from') or '—'), ' · снято %s' % esc(q['removed']) if q.get('removed') else '', esc(q.get('text') or ''),
            '<p class="note">Почему: %s</p>' % esc(q['why']) if q.get('why') else '', '<p class="note">Проверка на прошлых сетапах: %s</p>' % esc(q['test']) if q.get('test') else '',
            '<p class="note">Почему снято: %s</p>' % esc(q['removed_why']) if q.get('removed_why') else '')
    hy = lab.get('hypotheses') or []
    if hy:
        st_ru = {'watching': 'наблюдаю', 'adopted': 'принята', 'rejected': 'отклонена'}
        c += '<h2>Гипотезы</h2><article class="card plain scroll"><table><tr><th>№</th><th>Гипотеза</th><th>Статус</th><th>За</th><th>Против</th></tr>' + ''.join(
            '<tr><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%d</td></tr>' % (esc(h.get('id')), esc(h.get('text')), st_ru.get(h.get('status'), esc(h.get('status'))),
                                                                              len(h.get('for') or []), len(h.get('against') or [])) for h in hy) + '</table></article>'
    c = c or '<p class="empty">Условий пока нет.</p>'

    since = lambda lst, st: [r for r in lst if r['status'] == st and r.get('sim') and r['sim'].get('entry_t', 0) >= t0]
    s = '<p class="note">Две группы: основной монитор и лаборатория. Обе сами ищут сетапы на одном графике. Считаются сделки со входом после %s — с этого времени лаборатория ищет сама.</p><div class="big">' % esc(lab.get('search_started') or 'старта поиска (ещё не начался)')
    for nm, lst in (('Alpha #1', main), ('Лаборатория', recs)):
        v = [R(r) for r in since(lst, 'done')]
        s += '<div><span>%s · вариант №1</span><b class="%s">%s</b><span>%d закрыто · плюс %d, ноль %d, минус %d · в работе %d</span></div>' % (
            nm, 'pos' if sum(v) > 0 else 'neg' if sum(v) < 0 else '', rr(sum(v)), len(v), sum(q > 0.005 for q in v), sum(abs(q) <= 0.005 for q in v), sum(q < -0.005 for q in v), len(since(lst, 'in_trade')))
    s += '</div>'
    days = {}
    for i, lst in enumerate((main, recs)):
        for r in since(lst, 'done'):
            days.setdefault(ts(r['sim']['closed'], '%d.%m'), [[], []])[i].append(R(r))
    if days:
        s += '<h2>По дням</h2><article class="card plain scroll"><table><tr><th>День</th><th>Alpha #1</th><th>Лаборатория</th></tr>' + ''.join(
            '<tr><td>%s</td><td>%s · %d сделок</td><td>%s · %d сделок</td></tr>' % (dk, rr(sum(v[0])), len(v[0]), rr(sum(v[1])), len(v[1])) for dk, v in sorted(days.items(), reverse=True)) + '</table></article>'
    for nm, lst in (('Сделки лаборатории', recs), ('Сделки монитора за то же время', main)):
        rows = sorted(since(lst, 'done') + since(lst, 'in_trade'), key=lambda r: -r['sim']['entry_t'])
        s += '<h2>%s</h2><article class="card plain scroll">' % nm + ('<table><tr><th>Сетап</th><th>Вход</th><th>Что сработало</th><th>Итог</th></tr>' + ''.join(
            '<tr><td>%s %s</td><td>%s</td><td>%s</td><td>%s%s</td></tr>' % (side(r), r['key'], esc(r.get('entry_time') or '—'), esc(', '.join(h[0] for h in r['sim']['hits']) or '—'),
                                                                        rr(R(r)), '' if r['status'] == 'done' else ' (идёт)') for r in rows) + '</table>' if rows else 'Пока нет.') + '</article>'
    s += '<p class="note">Раньше, до собственного поиска, лаборатория только разбирала стопы монитора: на тех 10 закрытых сделках монитор дал −3,0 R, а с условием версии 2 было бы около 0 R. Это счёт задним числом, не доказательство.</p>'
    return [('err', 'Разбор ошибок', len(own), e), ('cond', 'Условия входа', len([q for q in lab.get('conditions') or [] if not q.get('removed')]), c), ('cmp', 'Сравнение', None, s)]


C2_LO, C2_HI = 0.6, 1.618     # owner, 26 Dec 2026: wave C from 0.6 to 1.618 of wave A


try:
    C2_HIND = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'c2_hind.json'), encoding='utf-8'))
except Exception:
    C2_HIND = {}


def c2_measure(rec):
    """Alpha #2 = the same setups as Alpha #1 plus two conditions of the owner (26 Dec 2026):
    1) C is 0.6..1.618 of A — arithmetic on the points the look chose by eye;
    2) the pullback is a clear 5-3-5: A is five waves and C is five waves. That is judged BY EYE by the look and saved
       as abc.a5 / abc.c5 (true/false); the page only reads it. (The first version of condition 2, a "sharp break"
       measured in minutes, was dropped by the owner the same day: on past trades it kept only stops.)"""
    sc = rec['snap']; abc = sc.get('abc') or {}; five = sc['five']
    pt = lambda x: isinstance(x, list) and len(x) >= 2
    A, B, C = abc.get('A'), abc.get('B'), abc.get('C'); v = five.get('v') or five.get('end')
    m = {'ratio': None, 'c1': None, 'c2': None, 'a5': abc.get('a5'), 'c5': abc.get('c5'), 'hind': False, 'why': ''}
    h = C2_HIND.get(rec['key'])
    if h and not isinstance(m['a5'], bool):     # setups older than the rule: judged by eye afterwards (26 Dec 2026), the outcome was already known
        m.update(a5=h['a5'], c5=h['c5'], hind=True, why=h.get('note') or '')
    if pt(A) and pt(B) and pt(C) and pt(v) and abs(A[1] - v[1]) > 0:
        m['ratio'] = abs(C[1] - B[1]) / abs(A[1] - v[1]); m['c1'] = C2_LO <= m['ratio'] <= C2_HI
    if isinstance(m['a5'], bool) and isinstance(m['c5'], bool):
        m['c2'] = m['a5'] and m['c5']
    return m


def c2_text(rec, m):
    o = []
    if m['ratio'] is not None:
        o.append('C = %s от A — %s' % (num(m['ratio']), 'подходит' if m['c1'] else 'не подходит (нужно от 0,6 до 1,618)'))
    else:
        o.append('A и C ещё не размечены')
    yn = lambda x: 'пять волн' if x else 'пяти волн нет'
    if m['c2'] is not None:
        o.append('A: %s, C: %s — %s' % (yn(m['a5']), yn(m['c5']), 'это 5-3-5, подходит' if m['c2'] else 'не 5-3-5, не подходит'))
    elif m['ratio'] is not None:
        o.append('состав волн A и C (5-3-5) не проверен')
    return 'Условия #2: ' + ' · '.join(o) + (' (%s)' % m['why'] if m['why'] else '') + (' · оценка задним числом' if m['hind'] else '')


def c2_load(a, now):
    """Reads Alpha #1's finished archive and keeps what passes the two conditions. Nothing is written back to it."""
    recs = json.load(open(os.path.join(a.base, 'setups.json'), encoding='utf-8'))
    keep, rej = [], []
    for r in [tight_view(x) for x in recs]:
        m = c2_measure(r); r['_c2'] = m; r['_c2txt'] = c2_text(r, m)
        if r['status'] in ('in_trade', 'done'):
            if not r.get('sim'):
                continue
            (keep if m['c1'] and m['c2'] else rej).append(r)
        elif m['c1'] is not False:
            keep.append(r)
    os.makedirs(a.out, exist_ok=True)
    json.dump([{k: v for k, v in r.items() if k != '_c2txt'} for r in keep + rej], open(os.path.join(a.out, 'setups.json'), 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)
    return keep, rej


C2_RULES = """<article class="card plain"><h3>Чем #2 отличается от #1</h3><p class="lead">Сетапы ищет тот же взгляд, что и в «Alpha #1», по тем же правилам. В «Alpha #2» попадают только те входы, которые проходят два дополнительных условия владельца (с 26.12.2026).</p>
<table class="kv"><tr><th>Условие 1</th><td>Волны A и C примерно одного размера: C от 0,6 до 1,618 длины A. Иначе это не A-B-C, сетап пропускаем.</td></tr>
<tr><th>Условие 2</th><td>Откат — чёткое 5-3-5: волна A состоит из пяти волн и волна C состоит из пяти волн. Пять волн можно читать на более мелком таймфрейме (вплоть до минутного), но они должны там быть — тогда слом пятой волны в C и есть вход. Если пять волн в A или в C не читаются чётко, сетап пропускаем.</td></tr>
<tr><th>Что не меняется</th><td>Вход, стоп, безубыток и цели — как в #1.</td></tr></table>
<p class="note">Размер волн считает арифметика по точкам, которые взгляд поставил глазами. Состав волн A и C взгляд оценивает глазами и записывает в сетап. У 19 входов до вечера 26.12 состав волн оценён глазами задним числом, когда исход уже был известен, — такие помечены «оценка задним числом», доверия к ним меньше. Первый вариант условия 2 («резкий слом») снят владельцем 26.12: на прошлых сделках он оставлял одни стопы.</p></article>"""


def c2_tabs(a, recs, rej, now):
    R = lambda r: r['sim']['v1']['R']
    try:
        main = json.load(open(os.path.join(a.base, 'setups.json'), encoding='utf-8'))
    except Exception:
        main = []
    dn = lambda lst: [r for r in lst if r['status'] == 'done' and r.get('sim')]
    s = '<div class="big">'
    both = dn(recs) + dn(rej)
    for nm, lst in (('Оба условия вместе', dn(recs)),
                    ('Только условие 1 (размер C)', [r for r in both if r['_c2']['c1']]), ('Только условие 2 (5-3-5)', [r for r in both if r['_c2']['c2']])):
        v = [R(r) for r in lst]
        s += '<div><span>%s · вариант №1</span><b class="%s">%s</b><span>%d закрыто · плюс %d, ноль %d, минус %d</span></div>' % (
            nm, 'pos' if sum(v) > 0 else 'neg' if sum(v) < 0 else '', rr(sum(v)), len(v), sum(q > 0.005 for q in v), sum(abs(q) <= 0.005 for q in v), sum(q < -0.005 for q in v))
    s += '</div><p class="note">Входы до вечера 26.12.2026 разложены задним числом: исход уже был известен, поэтому это проверка условий на прошлом, а не доказательство.</p>'
    rows = sorted(rej, key=lambda r: -r['sim']['entry_t'])
    j = '<p class="note">Входы, которые «Alpha #2» пропускает из-за своих условий, и чем они закончились.</p><article class="card plain scroll">' + (
        '<table><tr><th>Сетап</th><th>Вход</th><th>Почему пропуск</th><th>Чем закончился</th></tr>' + ''.join(
            '<tr><td>%s %s</td><td>%s</td><td>%s</td><td>%s%s</td></tr>' % (side(r), r['key'], esc(r.get('entry_time') or '—'), esc(r['_c2txt'].replace('Условия #2: ', '')),
                                                                    rr(R(r)), '' if r['status'] == 'done' else ' (идёт)') for r in rows) + '</table>' if rows else 'Пока нет.') + '</article>'
    return s, [('rej', 'Отсеяно', len(rej), j), ('rules', 'Условия', None, C2_RULES)]


C3_RULES = """<article class="card plain"><h3>Чем #3 отличается от #1</h3><p class="lead">Пятёрки находит тот же взгляд, что и в «Alpha #1». Но вход другой: не ждём A-B-C и слом, а сразу ставим лимитный ордер на откате 0,618 (владелец, 26.12.2026).</p>
<table class="kv"><tr><th>Вход</th><td>Лимитный ордер на уровне 0,618 отката найденной пятёрки. Вход засчитан, когда минутная свеча коснулась уровня.</td></tr>
<tr><th>Стоп</th><td>За началом пятёрки (за началом её первой волны).</td></tr>
<tr><th>Остальное как в #1</th><td>Безубыток — когда цена прошла конец пятёрки. Цели — 100%, 161,8% и 261,8% длины пятёрки, отложенные от точки входа.</td></tr>
<tr><th>Когда ордер снимается</th><td>Если цена до касания 0,618 ушла дальше конца пятёрки: пятёрка продолжилась, уровень уже другой.</td></tr>
<tr><th>Когда входа нет</th><td>Если пятёрка замечена поздно и цена уже прошла 0,618, но ещё не дошла до стопа — вход сразу по рынку, в карточке пометка «по рынку» (владелец, 01.01.2027). Входа нет, только если цена к этому моменту уже за стопом.</td></tr></table>
<p class="note">Ордер ставится в момент, когда взгляд впервые записал пятёрку как готовую, — не раньше. Всё остальное считает арифметика по минутным свечам, без комиссий. Цели отложены от точки входа, потому что конец отката в момент входа ещё неизвестен — это толкование, его можно поменять.</p></article>"""


C5_RULES = """<article class="card plain"><h3>Чем #5 отличается от #3</h3><p class="lead">Всё как в «Alpha #3» (лимитный ордер на 0,618 пятёрки, стоп за её началом), но берём только пятёрки-импульсы (владелец, 26.12.2026).</p>
<table class="kv"><tr><th>Импульс</th><td>Волна 4 не заходит в зону волны 1: в пятёрке вверх низ волны 4 выше верха волны 1, в пятёрке вниз — наоборот.</td></tr>
<tr><th>Остальные пятёрки</th><td>Где волна 4 перекрывает волну 1 — не берём, на этой странице их нет.</td></tr></table>
<p class="note">Концы волн 1 и 4 взяты такими, какими их записал взгляд. Касание уровня волны 1 считается заходом в зону.</p></article>"""


C7_RULES = """<article class="card plain"><h3>Чем #7 отличается от #3</h3><p class="lead">Пятёрки находит тот же взгляд, что и в «Alpha #1». Вход — лимитным ордером, как в «Alpha #3», но на другом уровне (владелец, 26.12.2026).</p>
<table class="kv"><tr><th>Только импульс</th><td>Берём только пятёрки-импульсы: волна 4 не заходит в зону волны 1 (в пятёрке вверх низ волны 4 выше верха волны 1). Остальные пятёрки пропускаем. Касание уровня волны 1 считается заходом в зону.</td></tr>
<tr><th>Вход</th><td>Когда пятёрка закончилась и пошла коррекция — лимитный ордер на экстремуме волны 1 этой пятёрки (в пятёрке вверх это вершина волны 1). Вход засчитан, когда минутная свеча коснулась уровня.</td></tr>
<tr><th>Стоп</th><td>За концом волны 2 этой пятёрки.</td></tr>
<tr><th>Остальное как раньше</th><td>Безубыток — когда цена прошла конец пятёрки. Цели — 100%, 161,8% и 261,8% длины пятёрки от точки входа.</td></tr>
<tr><th>Когда ордер снимается</th><td>Если цена до касания уровня ушла дальше конца пятёрки: пятёрка продолжилась.</td></tr>
<tr><th>Когда входа нет</th><td>Если пятёрка замечена поздно и цена уже прошла уровень, но ещё не дошла до стопа — вход сразу по рынку, в карточке пометка «по рынку». Входа нет, только если цена к этому моменту уже за стопом. Или до стопа меньше 0,3% от цены входа (общее правило всех стратегий).</td></tr></table>
<p class="note">Концы волн 1 и 2 взяты такими, какими их записал взгляд. Ордер ставится, когда взгляд впервые записал пятёрку как готовую. Остальное считает арифметика по минутным свечам, без комиссий. Цели от точки входа и безубыток за концом пятёрки — как в #3, это толкование, его можно поменять.</p></article>"""


C8_RULES = """<article class="card plain"><h3>Чем #8 отличается от #3</h3><p class="lead">Всё как в «Alpha #3», только лимитный ордер стоит на откате 0,5 пятёрки вместо 0,618 (владелец, 26.12.2026).</p>
<table class="kv"><tr><th>Вход</th><td>Лимитный ордер на уровне 0,5 отката найденной пятёрки. Вход засчитан, когда минутная свеча коснулась уровня.</td></tr>
<tr><th>Стоп</th><td>За началом пятёрки.</td></tr>
<tr><th>Остальное как в #3</th><td>Безубыток — когда цена прошла конец пятёрки. Цели — 100%, 161,8% и 261,8% длины пятёрки от точки входа.</td></tr>
<tr><th>Когда входа нет</th><td>Цена до касания 0,5 ушла дальше конца пятёрки. Если пятёрка замечена поздно и цена уже прошла 0,5, но не дошла до стопа — вход сразу по рынку (пометка «по рынку»). Или до стопа меньше 0,3% от цены входа (общее правило всех стратегий).</td></tr></table>
<p class="note">Пятёрки находит тот же взгляд, что и в «Alpha #1». Остальное считает арифметика по минутным свечам, без комиссий.</p></article>"""


C9_RULES = """<article class="card plain"><h3>Чем #9 отличается от #3</h3><p class="lead">Всё как в «Alpha #3», только лимитный ордер стоит на откате 0,786 пятёрки вместо 0,618 (владелец, 26.12.2026).</p>
<table class="kv"><tr><th>Вход</th><td>Лимитный ордер на уровне 0,786 отката найденной пятёрки. Вход засчитан, когда минутная свеча коснулась уровня.</td></tr>
<tr><th>Стоп</th><td>За началом пятёрки.</td></tr>
<tr><th>Остальное как в #3</th><td>Безубыток — когда цена прошла конец пятёрки. Цели — 100%, 161,8% и 261,8% длины пятёрки от точки входа.</td></tr>
<tr><th>Когда входа нет</th><td>Цена до касания 0,786 ушла дальше конца пятёрки. Если пятёрка замечена поздно и цена уже прошла 0,786, но не дошла до стопа — вход сразу по рынку (пометка «по рынку»). Или до стопа меньше 0,3% от цены входа (общее правило всех стратегий).</td></tr></table>
<p class="note">Пятёрки находит тот же взгляд, что и в «Alpha #1». Остальное считает арифметика по минутным свечам, без комиссий.</p></article>"""


def c3_load(a, now, impulse=False, w1=False, stop5=False, fib=0.618):
    """Alpha #3 (owner, 26 Dec 2026): a limit order at 0.618 of every finished five the look saved, stop behind the five's
    start, the rest as in Alpha #1. ARITHMETIC ONLY: the fives are the look's, chosen by eye; nothing is written back."""
    main = json.load(open(os.path.join(a.base, 'setups.json'), encoding='utf-8'))
    try:
        recs = json.load(open(os.path.join(a.prev, 'setups.json'), encoding='utf-8'))
    except Exception:
        recs = []
    FL = ('%g' % fib).replace('.', ',')
    if w1:
        recs = [r for r in recs if r.get('imp')]              # owner, 26 Dec: #7 takes impulses only; records counted before that are recounted
    else:                                                     # 27 Dec 2026: #5 had counted new fives by #7's rules (wave 1 entry); such records are recounted
        recs = [r for r in recs if r['snap'].get('lv', FL) == FL]
    # Owner, 1 Jan 2027: a five noticed late (price already beyond the level) is no longer skipped: while price has not
    # reached the stop, the entry is at once by market («Да, добавь», «во всех стратегиях нужно посмотреть и пересчитать»).
    # Records skipped by the old rule are counted again once ('lk' marks a record counted by the new rule).
    for r in recs:
        n = r['snap'].get('note') or ''
        if r['status'] == 'no_entry' and ' Пропущен:' in n and not r.get('lk'):
            r['snap']['note'] = n[:n.index(' Пропущен:')]; r.pop('closed_at', None)
            r.update(status='potential', new=True, t=r['first_seen'] - M1, last_seen=r['first_seen'])
        r['lk'] = 1
    have = {r['key'] for r in recs}
    pt = lambda x: isinstance(x, list) and len(x) >= 2
    tk = lambda t: t.replace('-', '').replace(' ', '-').replace(':', '')[4:]
    for r in sorted(main, key=lambda r: r['first_seen']):
        sc = r.get('snap') or {}; five = sc.get('five') or {}
        S = five.get('start') or five.get('i'); V = five.get('v') or five.get('end')
        if not (pt(S) and pt(V)) or sc.get('dir') not in ('long', 'short'):
            continue
        key = '%s-%s-%s' % (sc['dir'], tk(S[0]), tk(V[0]))
        if key in have:
            continue
        long = sc['dir'] == 'long'; sg = 1 if long else -1
        if impulse:                                           # Alpha #5 (owner, 26 Dec 2026): wave iv must stay out of wave i's zone
            i1, w4 = five.get('i'), five.get('iv')         # not «w1»: that is this function's own switch for #7
            if not (five.get('start') and pt(i1) and pt(w4)) or (w4[1] - i1[1]) * sg <= 0:
                continue
        have.add(key)
        if (V[1] - S[1]) * sg <= 0:
            continue
        ln = abs(V[1] - S[1]); e = round(V[1] - sg * fib * ln, 2); stop = S[1]; lv = FL
        if w1:                                                # Alpha #7 (owner, 26 Dec 2026): limit at wave i's extreme, stop behind wave ii
            w1p, w2p = five.get('i'), five.get('ii')
            if not (five.get('start') and pt(w1p) and pt(w2p)) or (w1p[1] - w2p[1]) * sg <= 0 or (V[1] - w1p[1]) * sg <= 0:
                continue
            e = w1p[1]; stop = S[1] if stop5 else w2p[1]; lv = 'вершина волны 1' if long else 'низ волны 1'
        place = max(r['first_seen'], chart.parse_t(V[0], TZ) + M1)
        snap = {'id': sc.get('id', 'X'), 'dir': sc['dir'], 'phase': 'wait_618', 'five': five, 'fib': sc.get('fib'),
                'title': '%s лимитом: %s = %s, стоп %s' % ('ЛОНГ' if long else 'ШОРТ', lv, num(e), num(stop)), 'lv': lv,
                'plan': {'entry': e, 'stop': stop, 'targets': [round(e + sg * ln * m, 2) for m in (1.0, 1.618, 2.618)], 'breakeven_at': V[1], 'entry_label': 'вход (лимит %s)' % ('на волне 1' if w1 else FL)},
                'note': 'Пятёрка %s → %s. Ордер стоит с %s.' % (num(S[1]), num(V[1]), ts(place))}
        recs.append({'key': key, 'src': r['key'], 'sid': snap['id'], 'dir': sc['dir'], 'status': 'potential', 'first_seen': place, 'last_seen': place,
                     'phases': [], 't': place - M1, 'new': True, 'lk': 1, 'imp': impulse, 'snap': snap})
    todo = [r for r in recs if r['status'] == 'potential']
    k = candles_1m(min(r['t'] for r in todo) + M1, now) if todo else []
    for r in todo:
        sc = r['snap']; e = sc['plan']['entry']; V = sc['plan']['breakeven_at']; long = r['dir'] == 'long'; lv = 'уровень входа' if w1 else FL
        for (t, o, h, l, c) in k:
            if t <= r['t']:
                continue
            r['t'] = t; r['last_seen'] = t
            if r.pop('new', False) and ((o <= e) if long else (o >= e)):
                st = float(sc['plan']['stop']); sg = 1 if long else -1; ln = abs(sc['plan']['targets'][0] - e)
                if (o - st) * sg <= 0:
                    r.update(status='no_entry', closed_at=t, fresh=True)
                    sc['note'] += ' Пропущен: когда пятёрка была замечена, цена уже прошла %s и ушла за стоп.' % lv
                    break
                sc['note'] += ' Пятёрка замечена поздно: цена уже прошла %s (%s). Вход сразу по рынку — %s.' % (lv, num(e), num(o))
                sc['title'] = '%s по рынку: %s (пятёрка замечена поздно), стоп %s' % ('ЛОНГ' if long else 'ШОРТ', num(o), num(st))
                sc['plan'].update(entry=o, targets=[round(o + sg * ln * m, 2) for m in (1.0, 1.618, 2.618)], entry_label='вход (по рынку)', limit=e)
                r['mkt'] = True; r['fresh'] = True; e = o
                r['status'] = 'in_trade'; r['entry_time'] = chart.fmt_t(t, TZ); sc['phase'] = 'in_trade'
                r['sim'] = {'entry_t': t, 't': t, 'stop': st, 'be': False, 'next': 0, 'hits': [], 'closed': None,
                            'v1': {'left': 1.0, 'R': 0.0}, 'v2': {'left': 1.0, 'R': 0.0}}
                break
            if (h > V) if long else (l < V):
                r.update(status='no_entry', closed_at=t, fresh=True)
                sc['note'] += ' Ордер снят %s: цена ушла дальше конца пятёрки, не дойдя до %s.' % (ts(t), 'уровня входа' if w1 else FL)
                break
            if (l <= e) if long else (h >= e):
                r['status'] = 'in_trade'; r['entry_time'] = chart.fmt_t(t, TZ); sc['phase'] = 'in_trade'
                r['sim'] = {'entry_t': t, 't': t, 'stop': float(sc['plan']['stop']), 'be': False, 'next': 0, 'hits': [], 'closed': None,
                            'v1': {'left': 1.0, 'R': 0.0}, 'v2': {'left': 1.0, 'R': 0.0}}
                break
        r.pop('new', None)
    for r in recs:
        if r['status'] == 'in_trade':
            try:
                simulate(r, now)
            except Exception as ex:
                print('simulate failed', r['key'], type(ex).__name__)
            r['last_seen'] = r['sim']['t']
            if r['sim']['closed']:
                r['status'] = 'done'; r['fresh'] = True
    os.makedirs(os.path.join(a.out, 'img'), exist_ok=True)
    for r in recs:
        dst = os.path.join(a.out, 'img', r['key'] + '.png'); old = os.path.join(a.prev, 'img', r['key'] + '.png')
        if r['status'] in ('potential', 'in_trade') or r.pop('fresh', False) or not os.path.exists(old):
            end = None
            if r['status'] == 'done' and r['sim']['closed'] + 3 * 3600000 < now:
                end = chart.fmt_t(r['sim']['closed'] + 3 * 3600000, TZ)
            elif r['status'] == 'no_entry' and r['closed_at'] + 600000 < now:
                end = chart.fmt_t(r['closed_at'], TZ)
            r['pic'] = draw(r, dst, end)
        else:
            shutil.copy(old, dst); r['pic'] = True
    json.dump(recs, open(os.path.join(a.out, 'setups.json'), 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)
    return recs


C4_RULES = """<article class="card plain"><h3>Чем #4 отличается от #1</h3><p class="lead">Пятёрку и откат A-B-C находит тот же взгляд, что и в «Alpha #1». Вход другой: по наклонной линии (владелец, 26.12.2026).</p>
<table class="kv"><tr><th>Наклонка</th><td>Линия через конец пятёрки и вершину волны B, продлённая дальше.</td></tr>
<tr><th>Пробитие</th><td>После конца волны C цена пробивает наклонку с закреплением: пятиминутная свеча закрылась за линией. Прокол тенью не считается.</td></tr>
<tr><th>Вход</th><td>По цене, на которой наклонка была пробита. После пробития цена отходит от этого уровня, потом возвращается к нему (тест пробития) — в этот момент вход. Не на касании самой наклонки: линия к тому времени уже ушла дальше.</td></tr>
<tr><th>Стоп</th><td>За концом волны C.</td></tr>
<tr><th>Остальное как раньше</th><td>Безубыток — когда цена прошла конец пятёрки. Цели — 100%, 161,8% и 261,8% длины пятёрки от точки входа.</td></tr>
<tr><th>Когда входа нет</th><td>Цена ушла за конец волны C (откат продолжился), или после пробития ушла дальше конца пятёрки, так и не вернувшись к уровню пробития. Или до стопа меньше 0,3% от цены входа — такие сделки не берём (общее правило всех стратегий).</td></tr></table>
<p class="note">Точки пятёрки, B и C ставит взгляд глазами; линию, пробитие и тест считает арифметика по минутным свечам, без комиссий. «Закрепление» = закрытие пятиминутной свечи за линией — это толкование, его можно поменять. У прошлых сетапов точка C взята такой, какой её записал взгляд, иногда уже после движения, — к этим результатам доверия меньше.</p></article>"""


C6_RULES = """<article class="card plain"><h3>Чем #6 отличается от #4</h3><p class="lead">Та же наклонка, что в «Alpha #4», но без ожидания: вход сразу на пробое (владелец, 26.12.2026).</p>
<table class="kv"><tr><th>Наклонка</th><td>Линия через конец пятёрки и вершину волны B, продлённая дальше.</td></tr>
<tr><th>Вход</th><td>Как только цена после конца волны C пересекла наклонку — сразу вход, по цене линии в эту минуту. Закрепления и теста не ждём.</td></tr>
<tr><th>Стоп</th><td>За концом волны C.</td></tr>
<tr><th>Остальное как раньше</th><td>Безубыток — когда цена прошла конец пятёрки. Цели — 100%, 161,8% и 261,8% длины пятёрки от точки входа.</td></tr>
<tr><th>Когда входа нет</th><td>Цена ушла за конец волны C, не пробив наклонку. Или до стопа меньше 0,3% от цены входа (общее правило всех стратегий).</td></tr></table>
<p class="note">Точки пятёрки, B и C ставит взгляд глазами; линию и пробой считает арифметика по минутным свечам, без комиссий. Если минутная свеча открылась уже за линией, вход считается по цене её открытия. У прошлых сетапов точка C взята такой, какой её записал взгляд, иногда уже после движения, — к этим результатам доверия меньше.</p></article>"""


def c4_load(a, now, instant=False):
    """Alpha #4 (owner, 26 Dec 2026, shown on his drawing): the trendline through the five's end and the top of B; a break
    WITH a close beyond it (not a wick), then a test of the broken line = entry; stop behind C; breakeven and targets as
    in #3 (targets from the entry). ARITHMETIC ONLY on the look's points; nothing is written back to its archive."""
    main = json.load(open(os.path.join(a.base, 'setups.json'), encoding='utf-8'))
    try:
        recs = json.load(open(os.path.join(a.prev, 'setups.json'), encoding='utf-8'))
    except Exception:
        recs = []
    recs = [r for r in recs if r.get('ver') == 5]             # records counted by the first entry rule (touch of the line) are recounted
    have = {r['key'] for r in recs}
    pt = lambda x: isinstance(x, list) and len(x) >= 2
    tk = lambda t: t.replace('-', '').replace(' ', '-').replace(':', '')[4:]
    for r in sorted(main, key=lambda r: r['first_seen']):
        sc = r.get('snap') or {}; five = sc.get('five') or {}; abc = sc.get('abc') or {}
        S = five.get('start') or five.get('i'); V = five.get('v') or five.get('end'); B = abc.get('B'); C = abc.get('C')
        if not (pt(S) and pt(V) and pt(B) and pt(C)) or sc.get('dir') not in ('long', 'short'):
            continue
        key = '%s-%s-%s' % (sc['dir'], tk(V[0]), tk(C[0]))
        tV, tB, tC = (chart.parse_t(x[0], TZ) for x in (V, B, C))
        long = sc['dir'] == 'long'; sg = 1 if long else -1
        if key in have or not (tV < tB < tC) or (V[1] - S[1]) * sg <= 0 or (V[1] - C[1]) * sg <= 0:
            continue
        have.add(key)
        snap = {'id': sc.get('id', 'X'), 'dir': sc['dir'], 'phase': 'plan', 'five': five, 'fib': sc.get('fib'),
                'abc': {'A': abc.get('A'), 'B': B, 'C': C}, 'line': [tV, V[1], tB, B[1]],
                'title': '%s по наклонке: %s' % ('ЛОНГ' if long else 'ШОРТ', 'жду пробой' if instant else 'жду пробитие с закреплением и тест'),
                'note': 'Наклонка через конец пятёрки %s и вершину B %s. Стоп за C %s.' % (num(V[1]), num(B[1]), num(C[1]))}
        recs.append({'key': key, 'src': r['key'], 'sid': snap['id'], 'dir': sc['dir'], 'status': 'potential', 'first_seen': tC, 'last_seen': tC,
                     'phases': [], 't': tC, 'broke': None, 'ver': 5, 'snap': snap})
    todo = [r for r in recs if r['status'] == 'potential']
    k = candles_1m(min(r['t'] for r in todo) + M1, now) if todo else []
    for r in todo:
        sc = r['snap']; long = r['dir'] == 'long'; sg = 1 if long else -1
        t0, p0, t1, p1 = sc['line']; V = (sc['five'].get('v') or sc['five'].get('end'))[1]; C = sc['abc']['C'][1]
        S = (sc['five'].get('start') or sc['five'].get('i'))[1]; ln = abs(V - S)
        line = lambda t: p0 + (p1 - p0) * (t - t0) / (t1 - t0)
        for (t, o, h, l, c) in k:
            if t <= r['t']:
                continue
            r['t'] = t; r['last_seen'] = t; y = line(t)
            if (l < C) if long else (h > C):
                r.update(status='no_entry', closed_at=t, fresh=True); sc['note'] += ' Снят %s: цена ушла за конец C.' % ts(t)
                break
            e = None
            if instant:                                           # Alpha #6 (owner, 26 Dec 2026): enter at once when the line is crossed
                if (h > y) if long else (l < y):
                    e = round(max(y, o) if long else min(y, o), 2); r['broke'] = t
                    sc['note'] += ' Пробой наклонки %s.' % ts(t)
                else:
                    continue
            elif not r['broke']:
                if (t // M1) % 5 == 4 and (c - y) * sg > 0:       # the last minute of a 5m candle: its close is the 5m close
                    r['broke'] = t; r['lvl'] = round(y, 2); sc['note'] += ' Пробитие с закреплением %s, наклонка в этот момент на %s — это уровень входа.' % (ts(t), num(y))
                    sc['title'] = '%s по наклонке: пробита, жду возврат к %s' % ('ЛОНГ' if long else 'ШОРТ', num(y))
                continue
            elif (h > V) if long else (l < V):
                r.update(status='no_entry', closed_at=t, fresh=True); sc['note'] += ' Снят %s: цена ушла дальше конца пятёрки без возврата к уровню пробития.' % ts(t)
                break
            # owner, 26 Dec: the entry is NOT where price touches the line on the way back, it is at the PRICE where the line
            # was broken. So after the break the level is fixed (horizontal), and the test is the return to that level.
            if e is None:
                d = (l - r['lvl']) if long else (r['lvl'] - h)   # how far this minute stayed beyond the level (<= 0: it came back to it)
                if not r.get('away'):
                    if d > 0:                                     # a test needs something to test: price first stands clear of the level
                        r['away'] = t
                    continue
                if d <= 0:
                    e = r['lvl']
            if e is not None:
                if abs(e - C) < MIN_RISK * e:                     # owner, 26 Dec: no trades with a stop closer than 0.3% of the entry price
                    r.update(status='no_entry', closed_at=t, fresh=True, tight=True); sc['note'] += ' Не взят %s: до стопа меньше 0,3%% от цены входа (вход %s, стоп %s).' % (ts(t), num(e), num(C))
                    break
                sc['plan'] = {'entry': e, 'stop': C, 'targets': [round(e + sg * ln * m, 2) for m in (1.0, 1.618, 2.618)], 'breakeven_at': V, 'entry_label': 'вход (пробой наклонки)' if instant else 'вход (тест пробития)'}
                sc['phase'] = 'in_trade'; sc['title'] = '%s по наклонке: вход %s на %s, стоп %s' % ('ЛОНГ' if long else 'ШОРТ', num(e), 'пробое' if instant else 'тесте', num(C))
                r['status'] = 'in_trade'; r['entry_time'] = chart.fmt_t(t, TZ)
                r['sim'] = {'entry_t': t, 't': t, 'stop': float(C), 'be': False, 'next': 0, 'hits': [], 'closed': None,
                            'v1': {'left': 1.0, 'R': 0.0}, 'v2': {'left': 1.0, 'R': 0.0}}
                break
    for r in recs:
        if r['status'] == 'in_trade':
            try:
                simulate(r, now)
            except Exception as ex:
                print('simulate failed', r['key'], type(ex).__name__)
            r['last_seen'] = r['sim']['t']
            if r['sim']['closed']:
                r['status'] = 'done'; r['fresh'] = True
    os.makedirs(os.path.join(a.out, 'img'), exist_ok=True)
    for r in recs:
        dst = os.path.join(a.out, 'img', r['key'] + '.png'); old = os.path.join(a.prev, 'img', r['key'] + '.png')
        if r['status'] in ('potential', 'in_trade') or r.pop('fresh', False) or not os.path.exists(old):
            end = None
            if r['status'] == 'done' and r['sim']['closed'] + 3 * 3600000 < now:
                end = chart.fmt_t(r['sim']['closed'] + 3 * 3600000, TZ)
            elif r['status'] == 'no_entry' and r['closed_at'] + 600000 < now:
                end = chart.fmt_t(r['closed_at'], TZ)
            t0, p0, t1, p1 = r['snap']['line']                       # the trendline, drawn as the gray extra path of the picture
            te = min(max(r['last_seen'], t1) + 30 * M1, (r.get('sim') or {}).get('entry_t', 10 ** 15) + 30 * M1)
            r['snap']['alt'] = [[chart.fmt_t(t0, TZ), p0], [chart.fmt_t(te, TZ), round(p0 + (p1 - p0) * (te - t0) / (t1 - t0), 2), 'нк']]
            r['pic'] = draw(r, dst, end)
        else:
            shutil.copy(old, dst); r['pic'] = True
    json.dump(recs, open(os.path.join(a.out, 'setups.json'), 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)
    return recs


def merge(a, st, now):
    """Alpha #1 and the lab: brings the look's saved scenarios into the archive of setups and follows the taken ones."""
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
    return recs


M5 = 5 * M1


def rsi_series(k, n=14):
    """Wilder's RSI on the closes of candles k; {open time: rsi}, the first n candles have none."""
    out, up, dn = {}, 0.0, 0.0
    for i in range(1, len(k)):
        d = k[i][4] - k[i - 1][4]; u, w = max(d, 0.0), max(-d, 0.0)
        if i <= n:
            up += u / n; dn += w / n
        else:
            up = (up * (n - 1) + u) / n; dn = (dn * (n - 1) + w) / n
        if i >= n:
            out[k[i][0]] = 100.0 if dn == 0 else 100.0 - 100.0 / (1 + up / dn)
    return out


def filters(r, k, rs, k15=(), rs15=None, k3=(), rs3=None):
    """Owner, 27 Dec 2026: «фильтр сделок по rsi» and «находить дивергенцию» — two extra columns of the summary. The exact
    rules are MY reading (told to the owner): 5m candles, RSI 14, looked at over the correction = from the five's end to the
    entry. RSI: it reached the zone against the five (<=30 for a long, >=70 for a short). Divergence: at the extreme of the
    correction RSI is better than at an earlier swing of the same correction. ARITHMETIC ONLY, nothing about the waves."""
    five = (r.get('snap') or {}).get('five') or {}; V = five.get('v') or five.get('end'); e = (r.get('sim') or {}).get('entry_t')
    if not (isinstance(V, list) and len(V) >= 2 and e):
        return None
    t0 = chart.parse_t(V[0], TZ); sg = 1 if r['dir'] == 'long' else -1
    w = [c for c in k if t0 <= c[0] and c[0] + M5 <= e and c[0] in rs]
    if not w:
        w = [c for c in k if c[0] + M5 <= e and c[0] in rs][-1:]
    if not w:
        return None
    ext = lambda c: c[3] if sg > 0 else c[2]                   # the low of a candle for a long, the high for a short
    worst = min(rs[c[0]] * sg for c in w) * sg                 # the lowest RSI of the correction for a long, the highest for a short
    # Divergence, second version (owner, 27 Dec: «попробуй еще подобрать наилучшее значение дивергенции»): of 1296 variants
    # (1m/3m/5m/15m, RSI 7/9/14/21, swing width, distance to the extreme, minimal RSI gap, oversold condition) the best set
    # WITH a divergence was 3m candles, RSI 9, the rest as before. Fragile: the same rule on 1m and 5m loses. Fitted to the past.
    kd, rd, sd = (k3, rs3, 3 * M1) if rs3 else (k, rs, M5)
    wd = [c for c in kd if t0 <= c[0] and c[0] + sd <= e and c[0] in rd]
    j = min(range(len(wd)), key=lambda i: ext(wd[i]) * sg) if wd else 0   # the candle with the extreme of the correction
    div = False; dv = [None, round(rd[wd[j][0]], 1) if wd else None]   # RSI at the earlier swing and at the extreme of the correction
    for i in range(1, j - 2):                                  # an earlier swing, at least 3 candles before the extreme
        if ext(wd[i]) * sg <= ext(wd[i - 1]) * sg and ext(wd[i]) * sg <= ext(wd[i + 1]) * sg and (rd[wd[j][0]] - rd[wd[i][0]]) * sg > 0:
            div = True; dv[0] = round(rd[wd[i][0]], 1); break
    # RSI filter, second version (owner, 27 Dec: «покрути варианты и найди лучшее значение»): of 768 variants tried on the
    # closed trades of all pages (1m/5m/15m/1h, RSI 7/9/14/21, the extreme of the correction or the moment of entry, each
    # threshold both ways) the best was: RSI 21 on 15m at the last closed candle before the entry is above 45 for a long
    # (below 55 for a short), i.e. the correction has NOT broken the momentum of the higher timeframe. Fitted to the past.
    b = [c for c in k15 if c[0] + 15 * M1 <= e and c[0] in rs15][-1:] if rs15 else []
    if not b:
        return {'rsi': (worst <= 30) if sg > 0 else (worst >= 70), 'div': div, 'rv': None, 'dv': dv}
    return {'rsi': (rs15[b[0][0]] > 45) if sg > 0 else (rs15[b[0][0]] < 55), 'div': div, 'rv': round(rs15[b[0][0]], 1), 'dv': dv}


FTEXT = {
    0: 'Фильтров нет: берутся все сделки по правилам выше.',
    1: 'Фильтр RSI: сделка берётся, только если в момент входа RSI 21 на 15-минутках выше 45 для лонга (ниже 55 для шорта) — то есть коррекция не сломала силу движения на старшем таймфрейме.',
    2: 'Фильтр «дивергенция»: сделка берётся, только если на крайней точке коррекции (от конца пятёрки до входа) RSI 9 на трёхминутках уже лучше, чем на более раннем её минимуме (для шорта — максимуме).',
    3: 'Два фильтра сразу. RSI: в момент входа RSI 21 на 15-минутках выше 45 для лонга (ниже 55 для шорта). Дивергенция: на крайней точке коррекции RSI 9 на трёхминутках уже лучше, чем на более раннем её минимуме (для шорта — максимуме).'}
FNOTE = 'Значения фильтров подобраны перебором на уже закрытых сделках, поэтому на прошлом они выглядят лучше, чем будут на новых сделках.'
OLDREF = {'1': '«слом волны C»', '2': '«слом волны C + откат 5-3-5»', '3': '«лимитка на 0,618»', '4': '«пробитие наклонки и тест»', '5': '«лимитка на 0,618, только импульс»',
          '6': '«пробой наклонки»', '7': '«тест волны 1»', '8': '«лимитка на 0,5»', '9': '«лимитка на 0,786»'}
BASE_RULES = lambda: {'c3': C3_RULES, 'c5': C5_RULES + C3_RULES, 'c6': C6_RULES + C4_RULES, 'c8': C8_RULES}


def view_parts(base, mask, cut):
    """The parts of a page of one of the ten strategies: the base page's rules and scheme (its old numbers replaced by
    names), plus the text of the built-in filter (owner: «пусть упоминание о фильтрах будет в описании на странице админки»)."""
    old = lambda h: re.sub(r'«?(?:Alpha )?#([1-9])»?(?![0-9a-fA-F])', lambda m: OLDREF[m.group(1)], h)
    fcard = '<article class="card plain"><h3>Фильтр этой стратегии</h3><p class="lead">%s</p>%s</article>' % (FTEXT[mask], '<p class="note">%s</p>' % FNOTE if mask else '')
    vid = video.video_tab(base)
    top = '<p class="note">Не взято по фильтру: %d сделок (они не показаны и в итог не входят).</p>' % cut if mask else ''
    return {'img': '../%simg/' % SUB[base], 'rules': fcard + old(BASE_RULES()[base]), 'vid': (old(vid) + fcard) if vid else fcard, 'top': top}


def home(a):
    """The first page of the site (owner, 26 Dec 2026): the summary of all strategies. 27 Dec, owner: «расположить так, чтобы
    было информативно… сколько сделок при каждом фильтре, какой винрейт… может быть с раскрывающимися подокнами»: one short
    line per strategy; a click opens the same figures for every set of trades (all / RSI filter / divergence / both).
    Reads the archives the other steps have just written into a.base; counts exactly as their own statistics tabs do."""
    now = now_ms(); rows = []
    try:
        k5 = chart.fetch('ETHUSDT', '5m', 3600, now); rs = rsi_series(k5)
        k15 = chart.fetch('ETHUSDT', '15m', 1500, now); rs15 = rsi_series(k15, 21)
    except Exception as ex:
        print('candles for the filters failed', type(ex).__name__); k5, rs, k15, rs15 = [], {}, [], {}
    try:
        k3 = chart.fetch('ETHUSDT', '3m', 3600, now); k3 = chart.fetch('ETHUSDT', '3m', 3600, k3[0][0] - 1) + k3; rs3 = rsi_series(k3, 9)
    except Exception as ex:
        print('3m candles for the divergence failed', type(ex).__name__); k3, rs3 = [], None

    # Owner, 27 Dec 2026: «в разделе сводка и рейтинг пусть будет выборка по датам… за неделю, за месяц, за весь период. в базе
    # пусть будет за весь период». The page carries every closed trade (close time, R of both variants, filter flags) and counts
    # in the browser for the chosen period, by the time the trade closed. The choice is kept while the tab is open, so «Сводка»
    # and «Рейтинг» show the same period; a fresh visit starts from the whole period.
    fc = {}                                    # filter marks of every taken trade, kept for good: candles reach only ~2 weeks back
    for pth in (os.path.join(a.prev, 'flags.json'), os.path.join(a.out, 'flags.json')):
        try:
            fc.update(json.load(open(pth, encoding='utf-8')))
        except Exception:
            pass

    def flags(base, r):
        key = '%s:%s:%s' % (base, r.get('key'), (r.get('sim') or {}).get('entry_t'))
        if not isinstance(fc.get(key), dict):
            f = filters(r, k5, rs, k15, rs15, k3, rs3) if k5 else None
            if f is not None and (key not in fc or f.get('rv') is not None):
                fc[key] = {'m': (1 if f['rsi'] else 0) + (2 if f['div'] else 0), 'r': f.get('rv'), 'd': f.get('dv')}
            elif key in fc:
                fc[key] = {'m': fc[key], 'r': None, 'd': None}
            else:
                return None
        return fc[key]

    # Owner, 1 Jan 2027: «в админке, чтобы в стратегии были окошки или индикаторы фильтров со значениями своими, чтобы я
    # визуально тоже мог на них ориентироваться»: a box with the indicators now at the top of a strategy page, and the
    # values at the entry in every trade card. A filter the strategy does not use is shown dimmed, for reference only.
    cur15 = rs15[max(rs15)] if rs15 else None; cur3 = rs3[max(rs3)] if rs3 else None
    fnum = lambda v: '—' if v is None else num(v, 1)

    # Owner, 1 Jan 2027, after ten drafts: «пусть пока будет на странице светофор»: only a coloured dot and a word;
    # the numbers stay in the hint (title) of each line.
    def lamp(col, on, txt, hint=''):
        return '<span class="lamp%s" title="%s"><i class="%s"></i>%s</span>' % ('' if on else ' dim', hint, col, txt)

    def box(mask):
        if cur15 is None:
            return ''
        h = 'RSI 21 · 15m сейчас: %s. Лонг — выше 45, шорт — ниже 55' % fnum(cur15)
        w = lambda c: 'можно' if c else 'нельзя'
        return ('<div class="ind"><span class="cap">Фильтр RSI сейчас%s</span>' % ('' if mask & 1 else ' (в этой стратегии не используется)')
                + lamp('g' if cur15 > 45 else 'r', mask & 1, 'Лонг — ' + w(cur15 > 45), h)
                + lamp('g' if cur15 < 55 else 'r', mask & 1, 'Шорт — ' + w(cur15 < 55), h) + '</div>')

    def chip(base, mask, r):
        if r['status'] == 'potential' and cur15 is not None:
            good = cur15 > 45 if r['dir'] == 'long' else cur15 < 55
            return '<p class="chips">' + lamp('g' if good else 'r', mask & 1, 'RSI сейчас — ' + ('можно входить' if good else 'нельзя входить'), 'RSI 21 · 15m сейчас: ' + fnum(cur15)) + '</p>'
        if r['status'] not in ('in_trade', 'done') or not r.get('sim'):
            return ''
        f = flags(base, r)
        if f is None:
            return ''
        d = f.get('d') or [None, None]
        o = lamp('g' if f['m'] & 1 else 'r', mask & 1, 'RSI — ' + ('пройден' if f['m'] & 1 else 'не пройден'), 'RSI 21 · 15m при входе: ' + fnum(f.get('r')))
        o += lamp('g' if f['m'] & 2 else 'r', mask & 2, 'Дивергенция — ' + ('есть' if f['m'] & 2 else 'нет'), 'RSI 9 · 3m: %s → %s' % (fnum(d[0]), fnum(d[1])) if d[0] is not None else '')
        return '<p class="chips">' + o + '</p>'
    try:
        d = mon.call({'a': 'get'})
        d = d if d.get('ok') and d.get('state') else None
    except Exception:
        d = None
    data, arch = [], {}
    for k in SHOWN[2:]:
        base, mask = VIEW[k]; cut = 0
        try:
            if base not in arch:
                arch[base] = json.load(open(os.path.join(a.base, SUB[base], 'setups.json'), encoding='utf-8'))
            recs = []
            for r in (tight_view(x) for x in arch[base]):
                if mask and r['status'] in ('in_trade', 'done') and r.get('sim'):
                    f = flags(base, r)
                    if f is None or (f['m'] & mask) != mask:
                        cut += 1; continue
                recs.append(r)
        except Exception as ex:
            print(k, 'no archive', type(ex).__name__); recs = None
        e = {'k': k, 'w': WHO[k], 'n': BASE_NAME[base], 'a': NAME[k], 'h': SUB[k], 'o': 0, 'f': False, 't': None}
        if recs is not None:
            e['o'] = sum(1 for r in recs if r['status'] == 'in_trade')
            [add_v3(r) for r in recs]
            e['t'] = [[r['sim']['closed'], round(r['sim']['v1']['R'], 4), round(r['sim']['v2']['R'], 4), 0, round(r['sim']['v3']['R'], 4)] for r in recs if r['status'] == 'done' and r.get('sim')]
            a3 = argparse.Namespace(**vars(a)); a3.who = k; a3.out = os.path.join(a.out, k)
            try:
                if d is None:
                    raise RuntimeError('no state')
                os.makedirs(a3.out, exist_ok=True)
                json.dump(recs, open(os.path.join(a3.out, 'setups.json'), 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)
                vw = view_parts(base, mask, cut); vw['box'] = box(mask); vw['chip'] = lambda r, base=base, mask=mask: chip(base, mask, r)
                render(a3, d, now, recs, [], view=vw)
            except Exception as ex:
                print(k, 'page failed', type(ex).__name__, ex)
                shutil.rmtree(a3.out, ignore_errors=True)
                if os.path.isfile(os.path.join(a.prev, k, 'index.html')):
                    shutil.copytree(os.path.join(a.prev, k), a3.out)
        data.append(e)
    json.dump(fc, open(os.path.join(a.out, 'flags.json'), 'w', encoding='utf-8', newline='\n'))
    MINN = 5      # «Рейтинг»: sets with fewer closed trades are listed apart — one lucky trade must not top the list (my reading, told to the owner)
    css = ('.sm{padding:0;overflow:hidden}.hd{display:grid;grid-template-columns:minmax(0,1fr) 88px 88px 88px 70px 88px 64px 22px;gap:0 6px;align-items:center;padding:13px 14px;text-align:right}'
           '.hd>span:first-child{text-align:left}.lg{font-size:12px;color:var(--mut);font-weight:600;padding-top:10px;padding-bottom:10px}.lg span{white-space:normal;line-height:1.2}'
           '.st{border-top:1px solid var(--line)}.st summary{list-style:none;cursor:pointer}.st summary::-webkit-details-marker{display:none}.st summary:hover{background:var(--bg)}'
           '.st summary:after{content:"▾";color:var(--mut);font-size:14px}.st[open] summary:after{content:"▴"}.st[open] summary{background:var(--bg)}'
           '.nm b{display:block}.nm small{display:block;color:var(--mut);font-size:13px;font-weight:400}.hd b{font-size:17px}.hd .nm b{font-size:16px}'
           'b.pos{color:var(--up)}b.neg{color:var(--dn)}.x{grid-column:2/-1;color:var(--mut)}'
           '.bd{padding:4px 14px 14px;background:var(--bg);overflow-x:auto}.in{width:100%;border-collapse:collapse;background:var(--card);border-radius:10px}'
           '.in th{font-size:12px;color:var(--mut);font-weight:600;text-align:right;padding:9px 10px}.in td{padding:10px;border-top:1px solid var(--line);text-align:right;white-space:nowrap}'
           '.in th:first-child,.in td:first-child{text-align:left}.in td:first-child{white-space:normal;font-weight:600}.in tr:nth-child(2) td{background:rgba(127,127,127,.07)}'
           '.more{display:flex;justify-content:space-between;align-items:center;gap:10px;margin:12px 0 0;color:var(--mut)}'
           '.more a{font-weight:600;padding:9px 16px;border-radius:999px;background:var(--ink);color:var(--card);text-decoration:none;white-space:nowrap}'
           '.tg{font:inherit;font-weight:600;padding:8px 16px;border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer;margin:0 0 12px}'
           '.per{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 8px}.per button{font:inherit;font-weight:600;padding:8px 16px;border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer}'
           '.per button.on{background:var(--ink);color:var(--card);border-color:var(--ink)}.dt{display:none;gap:6px;align-items:center;color:var(--mut);flex-wrap:wrap}.dt.on{display:inline-flex}'
           '.dt input{font:inherit;padding:6px 8px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--ink)}#pl{margin:0 0 12px}'
           '@media(max-width:640px){.hd{grid-template-columns:repeat(6,minmax(0,1fr)) 12px;gap:5px 2px;padding:12px 6px}.hd .nm{grid-column:1/-1}.lg>span:first-child{display:none}.hd b{font-size:12.5px;white-space:nowrap}.hd .nm b{font-size:14px}'
           '.nm small{font-size:11px}.lg{font-size:10px}.bd{padding:2px 6px 12px}.in th{font-size:10px;padding:7px 4px;white-space:normal}.in td{padding:9px 4px;font-size:13px}'
           '.in th:nth-child(8),.in td:nth-child(8){display:none}.per button{padding:7px 12px;font-size:14px}}')
    bar = ('<div class="per" id="per"><button data-m="all">Весь период</button><button data-m="30">Месяц</button><button data-m="7">Неделя</button><button data-m="c">Свои даты</button>'
           '<span class="dt" id="dt">с <input type="date" id="da"> по <input type="date" id="db"></span></div><p class="note" id="pl"></p>')
    core = ("var D=" + json.dumps({'min': MINN, 'S': data}, ensure_ascii=False, separators=(',', ':')) + ";"
            "var P={m:'all',a:'',b:''};try{P=JSON.parse(sessionStorage.getItem('per'))||P}catch(e){}"
            "function $(i){return document.getElementById(i)}"
            "function rng(){var n=Date.now(),d=864e5;if(P.m=='7')return[n-7*d,1/0];if(P.m=='30')return[n-30*d,1/0];"
            "if(P.m=='c'){var a=P.a?new Date(P.a+'T00:00').getTime():0,b=P.b?new Date(P.b+'T00:00').getTime()+d:1/0;return[a||0,b||1/0]}return[0,1/0]}"
            "function stat(l){l=l.slice().sort(function(x,y){return x[0]-y[0]});var q={n:l.length,v1:0,v2:0,v3:0,p:0,z:0,m:0,run:0,dd:0},r=0,pk=0;"
            "l.forEach(function(t){q.v1+=t[1];q.v2+=t[2];q.v3+=t[4]||0;if(q.v1>pk)pk=q.v1;if(pk-q.v1>q.dd)q.dd=pk-q.v1;if(t[1]>0.005){q.p++;r=0}else if(t[1]<-0.005){q.m++;r++;if(r>q.run)q.run=r}else{q.z++;r=0}});"
            "q.win=q.n?Math.round(100*q.p/q.n):null;return q}"
            "function money(q,v){if(!q.n)return'<b>—</b>';var x=q[v];return'<b class=\"'+(x>0.005?'pos':x<-0.005?'neg':'')+'\">'+(x<0?'-':'+')+Math.abs(x).toFixed(1).replace('.',',')+' R</b>'}"
            "function drop(q){return q.n?(q.dd>0.005?'<b class=\"neg\">-'+q.dd.toFixed(1).replace('.',',')+' R</b>':'<b>0 R</b>'):'<b>—</b>'}"
            "function pct(q){return q.win===null?'—':q.win+'%'}"
            "function sets(s){var g=rng(),t=s.t.filter(function(x){return x[0]>=g[0]&&x[0]<g[1]}),o=[['Все сделки',stat(t)]];"
            "if(s.f)[['С фильтром RSI',1],['С дивергенцией',2],['RSI и дивергенция вместе',3]].forEach(function(e){o.push([e[0],stat(t.filter(function(x){return(x[3]&e[1])==e[1]}))])});return o}"
            "function dd(s){return s?s.slice(8)+'.'+s.slice(5,7)+'.'+s.slice(0,4):''}"
            "function per(){[].forEach.call($('per').querySelectorAll('button'),function(b){b.className=b.getAttribute('data-m')==P.m?'on':''});"
            "$('dt').className='dt'+(P.m=='c'?' on':'');$('da').value=P.a;$('db').value=P.b;"
            "$('pl').textContent='Показаны сделки, закрытые '+(P.m=='7'?'за последние 7 дней':P.m=='30'?'за последние 30 дней':P.m=='c'?((P.a||P.b)?(P.a?'с '+dd(P.a)+' ':'')+(P.b?'по '+dd(P.b):''):'за весь период — выберите даты'):'за весь период')+'.'}"
            "function go(){try{sessionStorage.setItem('per',JSON.stringify(P))}catch(e){}per();draw()}"
            "[].forEach.call($('per').querySelectorAll('button'),function(b){b.onclick=function(){P.m=b.getAttribute('data-m');go()}});"
            "$('da').onchange=function(){P.a=this.value;go()};$('db').onchange=function(){P.b=this.value;go()};")
    js = (core +
          "function draw(){var op={};[].forEach.call(document.querySelectorAll('details.st'),function(x){if(x.open)op[x.id]=1});"
          "$('rows').innerHTML=D.S.map(function(s){var nm='<span class=\"nm\"><b>'+s.w+'</b><small>'+s.a+'</small></span>';"
          "if(!s.t)return'<div class=\"st\"><div class=\"hd\">'+nm+'<span class=\"x\">нет данных</span></div></div>';var ss=sets(s),q=ss[0][1];"
          "return'<details class=\"st\" id=\"s_'+s.k+'\"'+(op['s_'+s.k]?' open':'')+'><summary class=\"hd\">'+nm+'<span>'+money(q,'v1')+'</span><span>'+money(q,'v2')+'</span><span>'+money(q,'v3')+'</span><span>'+pct(q)+'</span><span>'+drop(q)+'</span><span>'+q.n+'</span></summary>'"
          "+'<div class=\"bd\"><table class=\"in\"><tr><th>Какие сделки</th><th>Сделок</th><th>Вар. №1</th><th>Вар. №2</th><th>Вар. №3</th><th>Win rate</th><th>Макс. просадка</th><th>Плюс / ноль / минус</th></tr>'"
          "+ss.map(function(e){var x=e[1];return'<tr><td>'+e[0]+'</td><td>'+x.n+'</td><td>'+money(x,'v1')+'</td><td>'+money(x,'v2')+'</td><td>'+money(x,'v3')+'</td><td>'+pct(x)+'</td><td>'+drop(x)+'</td><td>'+(x.n?x.p+' / '+x.z+' / '+x.m:'—')+'</td></tr>'}).join('')"
          "+'</table><p class=\"more\"><span>В работе сейчас: '+s.o+'</span><a href=\"'+s.h+'\">Открыть стратегию →</a></p></div></details>'}).join('')}"
          "var tg=$('tg');tg.onclick=function(){var d=[].slice.call(document.querySelectorAll('details.st')),o=d.some(function(x){return !x.open});d.forEach(function(x){x.open=o});tg.textContent=o?'Свернуть все':'Раскрыть все'};"
          "per();draw();")
    page = ['<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
            '<meta name="robots" content="noindex,nofollow"><meta http-equiv="refresh" content="900">' + APP_HEAD + '<title>Админка — сводка</title><style>%s%s</style></head><body>' % (CSS, css),
            '<header>%s<h1>Админка · сводка стратегий</h1><p class="stamp">Обновлено %s (UTC+1)</p></header><main>' % (switch('home'), ts(now)),
            bar, '<button id="tg" class="tg">Раскрыть все</button>',
            '<article class="card plain sm"><div class="hd lg"><span>Стратегия</span><span>Вар. №1</span><span>Вар. №2</span><span>Вар. №3</span><span>Win rate</span><span>Макс. просадка</span><span>Сделок</span><span></span></div>',
            '<div id="rows"></div></article>',
            '<p class="note">Период выбирается кнопками сверху: считаются сделки, закрывшиеся в выбранные даты. Нажмите на строку — раскроется разбивка и кнопка «Открыть стратегию». Итог — по закрытым сделкам.</p>'
            '<p class="note">Вариант №1 — 25% на первой цели и 75% дальше, вариант №2 — 25/25/50, вариант №3 — 25% на перехае пятёрки и по 25% на каждой из трёх целей. Win rate — доля закрытых сделок, закончившихся в плюс (по варианту №1); безубыток плюсом не считается. «Макс. просадка» — самое большое падение депозита от достигнутого пика до следующего дна за выбранный период, в R (по варианту №1, сделки в порядке закрытия; отсчёт начинается с начала периода). Сделки, где до стопа меньше 0,3% от цены входа, не считаются.</p>'
            '<p class="note">У части стратегий в правила вшит фильтр (RSI, дивергенция или оба) — он назван в строке стратегии и описан на её странице, во вкладках «Условия» и «Описание».</p>',
            '</main><footer>Монитор ордера не ставит. R считается по свечам 1m по заданным правилам, без комиссий. Это журнал сетапов, не совет.</footer><script>%s</script></body></html>' % js]
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, 'index.html'), 'w', encoding='utf-8', newline='\n').write('\n'.join(page))
    app_files(a)
    print('home built: %d rows' % len(data))

    # «Рейтинг» (owner, 27 Dec 2026): every strategy with every setting (all trades / RSI filter / divergence / both), from the
    # best to the worst by the total of variant №1 for the chosen period; every line opens its strategy.
    css2 = ('.rk{display:grid;grid-template-columns:34px minmax(0,1fr) 88px 88px 88px 70px 88px 64px;gap:0 6px;align-items:center;padding:12px 14px;text-align:right;border-top:1px solid var(--line);color:inherit;text-decoration:none}'
            'a.rk:hover{background:var(--bg)}.rk .nm{text-align:left}.rk .no{text-align:left;color:var(--mut);font-weight:700}.rk b{font-size:16px}.rk .nm b{font-size:15px}'
            '.rk .nm i{font-style:normal;color:var(--acc,#2962ff)}.rk.lg{border-top:0;font-size:12px;color:var(--mut);font-weight:600}.rk.lg span{line-height:1.2}'
            '@media(max-width:640px){.rk{grid-template-columns:16px repeat(6,minmax(0,1fr));gap:5px 2px;padding:11px 6px}.rk .nm{grid-column:2/-1}.rk>span:nth-child(3){grid-column:2}.rk b{font-size:12.5px;white-space:nowrap}.rk .nm b{font-size:13px}.rk.lg{font-size:10px}}')
    hdr = '<div class="rk lg"><span>№</span><span class="nm">Стратегия</span><span>Вар. №1</span><span>Вар. №2</span><span>Вар. №3</span><span>Win rate</span><span>Макс. просадка</span><span>Сделок</span></div>'
    js2 = (core +
           "function line(i,r){var s=r[0],t=r[1],x=r[2];return'<a class=\"rk\" href=\"../'+s.h+'\"><span class=\"no\">'+i+'</span><span class=\"nm\"><b>'+s.w+'</b><small>'+s.a+'</small></span>"
           "<span>'+money(x,'v1')+'</span><span>'+money(x,'v2')+'</span><span>'+money(x,'v3')+'</span><span>'+pct(x)+'</span><span>'+drop(x)+'</span><span>'+x.n+'</span></a>'}"
           "function draw(){var all=[];D.S.forEach(function(s){if(s.t)sets(s).forEach(function(e){all.push([s,e[0],e[1]])})});"
           "var by=function(a,b){return b[2].v1-a[2].v1||b[2].v2-a[2].v2},no='<p class=\"empty\" style=\"padding:14px\">За этот период таких нет.</p>';"
           "var g=all.filter(function(r){return r[2].n>=D.min}).sort(by),f=all.filter(function(r){return r[2].n>0&&r[2].n<D.min}).sort(by);"
           "$('good').innerHTML=g.map(function(r,i){return line(i+1,r)}).join('')||no;$('few').innerHTML=f.map(function(r){return line('·',r)}).join('')||no}"
           "per();draw();")
    page = ['<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
            '<meta name="robots" content="noindex,nofollow"><meta http-equiv="refresh" content="900">' + APP_HEAD + '<title>Админка — рейтинг</title><style>%s%s%s</style></head><body>' % (CSS, css, css2),
            '<header>%s<h1>Админка · рейтинг стратегий</h1><p class="stamp">Обновлено %s (UTC+1)</p></header><main>' % (switch('top'), ts(now)),
            bar, '<article class="card plain sm">' + hdr + '<div id="good"></div></article>',
            '<h2>Мало сделок за период — в рейтинг не входят</h2><article class="card plain sm">' + hdr + '<div id="few"></div></article>',
            '<p class="note">От лучшей к худшей по итогу варианта №1 на сделках, закрытых за выбранный период. Нажмите на строку, чтобы открыть стратегию. Стратегии, где закрытых сделок за период меньше %d, вынесены вниз: по ним судить рано.</p>' % MINN,
            '<p class="note">Win rate — доля сделок в плюс; «макс. просадка» — самое большое падение депозита от пика за выбранный период (по варианту №1). Сделки, где до стопа меньше 0,3% от цены входа, не считаются. Фильтры описаны на странице каждой стратегии.</p>',
            '</main><footer>Монитор ордера не ставит. R считается по свечам 1m по заданным правилам, без комиссий. Это журнал сетапов, не совет.</footer><script>%s</script></body></html>' % js2]
    a2 = argparse.Namespace(**vars(a)); a2.who = 'top'; a2.out = os.path.join(a.out, 'top')
    os.makedirs(a2.out, exist_ok=True)
    open(os.path.join(a2.out, 'index.html'), 'w', encoding='utf-8', newline='\n').write('\n'.join(page))
    app_files(a2)
    print('top built')


def smooth(P):
    """A smooth line through the points (owner, 26 Dec 2026: «плавнее»): monotone cubic, so the curve never swings
    above a high or below a low that the deposit did not really reach."""
    n = len(P)
    if n < 3:
        return 'M' + ' L'.join('%.1f,%.1f' % q for q in P)
    d = [(P[i + 1][1] - P[i][1]) / (P[i + 1][0] - P[i][0]) for i in range(n - 1)]
    m = [d[0]] + [0.0 if d[i - 1] * d[i] <= 0 else 2 * d[i - 1] * d[i] / (d[i - 1] + d[i]) for i in range(1, n - 1)] + [d[-1]]
    o = 'M%.1f,%.1f' % P[0]
    for i in range(n - 1):
        h = (P[i + 1][0] - P[i][0]) / 3
        o += ' C%.1f,%.1f %.1f,%.1f %.1f,%.1f' % (P[i][0] + h, P[i][1] + m[i] * h, P[i + 1][0] - h, P[i + 1][1] - m[i + 1] * h, P[i + 1][0], P[i + 1][1])
    return o


def equity(done):
    """Statistics tab (owner, 26 Dec 2026): how the deposit grows trade by trade, starting from 100 R; second on the tab,
    right after the totals. Closed trades in the order they closed; one line per variant."""
    tr = sorted(done, key=lambda r: r['sim']['closed']); n = len(tr)
    [add_v3(r) for r in tr]
    ser = []
    for v, nm, col in (('v1', 'Вариант №1', '#2962ff'), ('v2', 'Вариант №2', '#f59f00'), ('v3', 'Вариант №3', '#0ca678')):
        y = [100.0]
        for r in tr:
            y.append(y[-1] + r['sim'][v]['R'])
        ser.append((nm, col, y))
    lo = min(min(y) for _, _, y in ser); hi = max(max(y) for _, _, y in ser)
    pad = max(1.0, (hi - lo) * 0.12); lo -= pad; hi += pad
    W, H, L, Rt, T, B = 640, 260, 44, 14, 12, 26
    X = lambda i: L + (W - L - Rt) * i / max(n, 1); Y = lambda v: T + (H - T - B) * (hi - v) / (hi - lo)
    f1 = lambda v: ('%.1f' % v).replace('.', ',')
    step = next(q for q in (1, 2, 5, 10, 20, 50, 100, 200) if (hi - lo) / q <= 6)
    g = ''
    k = int(lo // step) + 1
    while k * step < hi:
        v = k * step; k += 1
        g += '<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="var(--line)"/><text x="%d" y="%.1f" text-anchor="end" font-size="11" fill="var(--mut)">%d</text>' % (L, W - Rt, Y(v), Y(v), L - 6, Y(v) + 4, v)
    g += '<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="var(--mut)" stroke-dasharray="5 4"/>' % (L, W - Rt, Y(100), Y(100))
    for i in sorted({0, n} | set(range(0, n + 1, max(1, (n + 5) // 6)))):
        g += '<text x="%.1f" y="%d" text-anchor="middle" font-size="11" fill="var(--mut)">%d</text>' % (X(i), H - 8, i)
    for nm, col, y in ser[::-1]:
        P = [(X(i), Y(v)) for i, v in enumerate(y)]
        g += '<path fill="none" stroke="%s" stroke-width="2.6" stroke-linecap="round" d="%s"/>' % (col, smooth(P))
        g += '<circle cx="%.1f" cy="%.1f" r="4" fill="%s"/>' % (P[-1][0], P[-1][1], col)
    leg = ' · '.join('<span style="white-space:nowrap"><i style="display:inline-block;width:14px;height:3px;background:%s;vertical-align:middle;margin-right:6px"></i>%s: 100 R → <b>%s R</b></span>' % (col, nm, f1(y[-1])) for nm, col, y in ser)
    return ('<h2>Прирост депозита</h2><article class="card plain"><svg viewBox="0 0 %d %d" style="width:100%%;max-width:920px;height:auto;display:block" role="img" aria-label="Прирост депозита по сделкам">%s</svg>'
            '<p style="margin:10px 0 0">%s</p><p class="note">Старт — 100 R. По горизонтали — закрытые сделки по порядку, по вертикали — депозит в R после каждой. Пунктир — стартовые 100 R. Риск в каждой сделке — 1 R, без комиссий.</p></article>' % (W, H, g, leg))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--prev', default='prev'); ap.add_argument('--out', default='out')
    ap.add_argument('--who', default='claude', choices=sorted(WHO)); ap.add_argument('--placeholder', action='store_true'); ap.add_argument('--state-file'); ap.add_argument('--base', default='out')
    a = ap.parse_args()
    if a.who in ('home', 'top'):
        return home(a)
    if a.placeholder:
        return placeholder(a)
    now = now_ms()
    try:
        d = lab_state(now) if a.who == 'lab' else adapt_file(a.state_file, now) if a.state_file else mon.call({'a': 'get'})
    except Exception as ex:
        sys.exit('cannot read the state: ' + type(ex).__name__)
    if a.who == 'lab' and d.get('ok') and not d.get('state'):
        d['state'] = {'scenarios': [], 'journal': ['Лаборатория ещё не сделала первый взгляд.']}
    if not d.get('ok') or not d.get('state'):
        sys.exit('no state from the watcher: site left as it was')
    st = d['state']; price = d.get('price')
    rej = []
    if a.who == 'c2':
        recs, rej = c2_load(a, now)
    elif a.who == 'c3':
        recs = c3_load(a, now)
    elif a.who == 'c4':
        recs = c4_load(a, now)
    elif a.who == 'c5':
        recs = c3_load(a, now, impulse=True)
    elif a.who == 'c6':
        recs = c4_load(a, now, instant=True)
    elif a.who == 'c8':
        recs = c3_load(a, now, fib=0.5)
    elif a.who == 'c9':
        recs = c3_load(a, now, fib=0.786)
    elif a.who == 'c7':
        recs = c3_load(a, now, impulse=True, w1=True)
    else:
        recs = merge(a, st, now)

    return render(a, d, now, recs, rej)


def render(a, d, now, recs, rej, view=None):
    """Writes one strategy page from its records. view: a strategy made from another page's archive with a filter built in."""
    st = d['state']; price = d.get('price')
    recs = [tight_view(r) for r in recs]; rej = [x for x in (tight_view(r) for r in rej) if x.get('sim')]
    by = lambda s: sorted([r for r in recs if r['status'] == s], key=lambda r: -r.get('closed_at', r.get('last_seen', 0)))
    work, pot, noe, done = by('in_trade'), by('potential'), by('no_entry'), sorted(by('done'), key=lambda r: -r['sim']['closed'])
    img = view['img'] if view else '../img/' if a.who in ('c2', 'claude') else 'img/'
    cards = lambda lst, empty: '\n'.join(block(r, price, img, view['chip'](r) if view else '') for r in lst) if lst else '<p class="empty">%s</p>' % empty

    w = cards(work, 'Сейчас сетапов в работе нет.')
    w += '<h2>Последние записи монитора</h2><article class="card plain"><ul>' + ''.join('<li>%s</li>' % esc(j) for j in (st.get('journal') or [])[-5:][::-1]) + '</ul></article>'
    lv = sorted([L for L in d.get('levels', []) if not L.get('done')], key=lambda L: -L['price'])
    w += '<h2>Уровни под наблюдением</h2><article class="card plain">%s</article>' % (
        ' · '.join('%s %s' % ('выше' if L['dir'] == 'above' else 'ниже', num(L['price'])) for L in lv) or 'уровней нет')

    s = ''
    [add_v3(r) for r in recs]
    if done:
        s += '<div class="big">'
        for v, nm in (('v1', 'Вариант №1 · 25/75'), ('v2', 'Вариант №2 · 25/25/50'), ('v3', 'Вариант №3 · 25 на перехае + 25/25/25')):
            R = [r['sim'][v]['R'] for r in done]
            s += '<div><span>%s</span><b class="%s">%s</b><span>%d сделок · в среднем %s · плюс %d, ноль %d, минус %d</span></div>' % (
                nm, 'pos' if sum(R) > 0 else 'neg', rr(sum(R)), len(R), rr(sum(R) / len(R)), sum(x > 0.005 for x in R), sum(abs(x) <= 0.005 for x in R), sum(x < -0.005 for x in R))
        s += '</div>' + equity(done)
        hits = [h[0] for r in done for h in r['sim']['hits']]
        s += '<h2>Что срабатывало</h2><article class="card plain"><table><tr><th>Событие</th><th>Сколько раз</th></tr>' + ''.join(
            '<tr><td>%s</td><td>%d</td></tr>' % (n, hits.count(n)) for n in ['цель ' + x for x in NAMES] + ['безубыток', 'стоп']) + '</table></article>'
        s += '<h2>Закрытые сделки</h2><article class="card plain scroll"><table><tr><th>Сетап</th><th>Закрыт</th><th>Что сработало</th><th>Вариант №1</th><th>Вариант №2</th><th>Вариант №3</th></tr>' + ''.join(
            '<tr><td>%s %s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (side(r), r['key'], ts(r['sim']['closed']), esc(', '.join(h[0] for h in r['sim']['hits'])),
                                                                                 rr(r['sim']['v1']['R']), rr(r['sim']['v2']['R']), rr(r['sim']['v3']['R'])) for r in done) + '</table></article>'
    else:
        s += '<p class="empty">Закрытых сделок пока нет — итог в R появится после первой.</p>'
    s += '<h2>В работе (ещё не закрыты)</h2><article class="card plain scroll">'
    ws = [r for r in work if r.get('sim')]
    if ws:
        s += '<table><tr><th>Сетап</th><th>Что сработало</th><th>Вариант №1 уже взято</th><th>Вариант №2 уже взято</th><th>Вариант №3 уже взято</th></tr>' + ''.join(
            '<tr><td>%s %s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (side(r), r['key'], esc(', '.join(h[0] for h in r['sim']['hits']) or '—'), rr(r['sim']['v1']['R']), rr(r['sim']['v2']['R']), rr(r['sim']['v3']['R'])) for r in ws) + '</table>'
    else:
        s += 'Нет.'
    s += '</article><h2>Счётчик сетапов</h2><article class="card plain"><table>' + ''.join('<tr><td>%s</td><td>%d</td></tr>' % x for x in (
        ('в работе', len(work)), ('потенциальных', len(pot)), ('снято без входа', len(noe)), ('отработало', len(done)),
        ('из них не взято: до стопа меньше 0,3% от цены входа', sum(1 for r in noe if r.get('tight'))))) + '</table><p class="note">Правило всех стратегий (владелец, 26.12.2026): сделки, где ход цены до стопа меньше 0,3% от цены входа, не берутся и в итог не входят.</p><p class="meta">Архив ведётся с 20.12.2026 (у лаборатории — с 24.12.2026).</p></article>'

    hc = health_lab(d, st) if a.who == 'lab' else health_file(d, st) if d.get('from_file') else health(d, st); worst = max(x[1] for x in hc)
    hbox = ('<details id="hl" class="hl s%d" data-t="%d" data-s="%d"><summary><span class="dot"></span><span id="hlt">%s</span><small id="hla"></small></summary><table>' % (
        worst, now, worst, 'Все системы работают' if worst == 0 else 'Есть замечание' if worst == 1 else 'Есть сбой')
            + ''.join('<tr><td><span class="dot s%d"></span>%s</td><td>%s</td></tr>' % (lv, esc(n), esc(t)) for n, lv, t in hc)
            + '<tr><td><span id="sited" class="dot"></span>Сайт</td><td id="site"></td></tr></table></details>') + (view['box'] if view else '')
    tabs = [('work', 'В работе', len(work), w), ('pot', 'Потенциальные', len(pot), cards(pot, 'Сейчас потенциальных сетапов нет.')),
            ('noe', 'Без входа', len(noe), cards(noe, 'Пока таких нет.')), ('done', 'Отработали', len(done), cards(done, 'Закрытых сделок пока нет.')),
            ('stats', 'Статистика', None, s)]
    if a.who == 'lab':
        tabs += lab_tabs(a, d['lab'], recs, now)
    if view:
        tabs[4] = ('stats', 'Статистика', None, view['top'] + s)
        tabs.append(('rules', 'Условия', None, view['rules']))
    if a.who == 'c3':
        tabs.append(('rules', 'Условия', None, C3_RULES))
    if a.who == 'c4':
        tabs.append(('rules', 'Условия', None, C4_RULES))
    if a.who == 'c5':
        tabs.append(('rules', 'Условия', None, C5_RULES + C3_RULES))
    if a.who == 'c6':
        tabs.append(('rules', 'Условия', None, C6_RULES))
    if a.who == 'c8':
        tabs.append(('rules', 'Условия', None, C8_RULES))
    if a.who == 'c9':
        tabs.append(('rules', 'Условия', None, C9_RULES))
    if a.who == 'c7':
        tabs.append(('rules', 'Условия', None, C7_RULES))
    if a.who == 'c2':
        top, more = c2_tabs(a, recs, rej, now)
        tabs[4] = ('stats', 'Статистика', None, top + s)
        tabs += more
    vid = view['vid'] if view else video.video_tab(a.who)      # owner, 26 Dec 2026: every strategy page (not the lab) has a video illustration of the strategy
    if vid:
        tabs.append(('about', 'Описание', None, vid))   # owner, 26 Dec: the tab is called «Описание»: the video and a short text under it
    page = ['<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
            '<meta name="robots" content="noindex,nofollow"><meta http-equiv="refresh" content="900">' + APP_HEAD + '<title>Админка — %s</title><style>%s</style></head><body>' % (WHO[a.who], CSS),
            '<header>%s<h1>%s</h1><p class="stamp">Обновлено %s (UTC+1) · цена ETH %s · последний взгляд: %s</p>%s</header>' % (
                switch(a.who), ('%s · %s' % (WHO[a.who], NAME[a.who])) if a.who in NAME else 'Админка · ' + WHO[a.who], ts(now), num(price) if price else '—', esc(look_t(st.get('updated'))), hbox),
            '<nav><div>' + ''.join('<button data-t="%s">%s%s</button>' % (i, t, '' if n is None else ' <b>%d</b>' % n) for i, t, n, _ in tabs) + '</div></nav><main>']
    page += ['<section id="%s">%s</section>' % (i, body) for i, _, _, body in tabs]
    page += ['</main><footer>Монитор ордера не ставит. R считается по свечам 1m по заданным правилам, без комиссий. Это журнал сетапов, не совет.</footer>',
             '<script>%s</script></body></html>' % JS]
    open(os.path.join(page_dir(a), 'index.html'), 'w', encoding='utf-8', newline='\n').write('\n'.join(page).replace('Claude \u2116 ', 'Alpha #'))
    app_files(a)
    if a.who == 'claude':
        open(os.path.join(a.out, '.nojekyll'), 'w').write('')
    print(a.who, 'built: work %d, potential %d, no_entry %d, done %d' % (len(work), len(pot), len(noe), len(done)))


if __name__ == '__main__':
    main()
