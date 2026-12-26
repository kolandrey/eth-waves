# -*- coding: utf-8 -*-
"""Chart tool for the wave monitor. PLUMBING ONLY: it draws candles and the marks it is given,
and reads highs/lows of candles. It never decides anything about waves.

  python chart.py render --tf 5m --bars 300 [--end "2026-12-19 16:00"] [--spec spec.json] --out a.png
  python chart.py hl --tf 1m --from "2026-12-19 10:00" --to "2026-12-19 11:30" [--rows]
  python chart.py last
  python chart.py scen --state state.json --id L1 --out l1.png    (picture of one saved scenario, see PLAYBOOK)

All times are CHART time = UTC+TZ hours (default TZ=1, like the owner's TradingView).
Data: OKX spot ETH-USDT candles (no key needed) - the same source the watcher checks.
"""
import argparse, json, sys, time, urllib.request, calendar, os

INST = 'ETH-USDT'
TFMS = {'1m': 60000, '3m': 180000, '5m': 300000, '15m': 900000, '30m': 1800000, '1h': 3600000, '4h': 14400000, '1d': 86400000}


def parse_t(s, tz):
    """'YYYY-MM-DD HH:MM' in chart time -> epoch ms"""
    st = time.strptime(s.strip(), '%Y-%m-%d %H:%M')
    return (calendar.timegm(st) - tz * 3600) * 1000


def fmt_t(ms, tz, f='%Y-%m-%d %H:%M'):
    return time.strftime(f, time.gmtime(ms / 1000 + tz * 3600))


OKX_BAR = {'1m': '1m', '3m': '3m', '5m': '5m', '15m': '15m', '30m': '30m', '1h': '1H', '4h': '4H'}


def _get(url, data=None):
    req = urllib.request.Request(url, data=data, headers={'User-Agent': 'chart-tool', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)


def fetch_direct(tf, bars, end_ms):
    out, after = [], (end_ms + 1 if end_ms is not None else None)
    for page in range(12):
        if len(out) >= bars:
            break
        path = 'candles' if (page == 0 and end_ms is None) else 'history-candles'
        url = 'https://www.okx.com/api/v5/market/%s?instId=%s&bar=%s&limit=%d' % (path, INST, OKX_BAR[tf], min(300, bars - len(out)))
        if after:
            url += '&after=%d' % after
        d = _get(url).get('data') or []
        if not d:
            break
        out += [[int(x[0]), float(x[1]), float(x[2]), float(x[3]), float(x[4])] for x in d]
        after = int(d[-1][0])
    out.reverse()
    return out


def fetch_relay(tf, bars, end_ms):
    u = os.environ.get('WATCHER_URL') or json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json'), encoding='utf-8'))['watcher_url']
    body = {'a': 'klines', 'tf': tf, 'limit': bars}
    if end_ms is not None:
        body['end'] = end_ms
    r = _get(u, json.dumps(body).encode())
    if not r.get('ok'):
        raise RuntimeError(r.get('error'))
    return r['klines']


def fetch(symbol, tf, bars, end_ms=None):
    """OKX spot ETH-USDT: straight from the exchange, or through the watcher when the exchange is not reachable."""
    try:
        k = fetch_direct(tf, bars, end_ms)
        if not k:
            raise RuntimeError('empty')
    except Exception:
        k = fetch_relay(tf, bars, end_ms)
    return [(int(c[0]), float(c[1]), float(c[2]), float(c[3]), float(c[4])) for c in k]


def nice_step(span, target):
    raw = span / target
    p = 10 ** __import__('math').floor(__import__('math').log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * p:
            return m * p
    return 10 * p


COL = {'red': (242, 54, 69), 'blue': (41, 98, 255), 'green': (8, 153, 129), 'orange': (230, 120, 20),
       'gray': (120, 123, 134), 'black': (30, 30, 30), 'purple': (140, 60, 200)}


def render(a):
    from PIL import Image, ImageDraw, ImageFont
    tz = a.tz
    spec = getattr(a, 'spec_obj', None) or (json.load(open(a.spec, encoding='utf-8')) if a.spec else {})
    end_ms = parse_t(a.end, tz) if a.end else None
    k = fetch(a.symbol, a.tf, a.bars, end_ms)
    if not k:
        sys.exit('no data')
    W, H = a.width, a.height
    L, R, T, B = 20, 110, 60, 46
    pad = int(len(k) * a.pad)             # empty bars on the right for projections
    n = len(k) + pad
    step = TFMS[a.tf]
    t0 = k[0][0]
    prices = [c[2] for c in k] + [c[3] for c in k]
    for ln in spec.get('lines', []):
        prices += [p[1] for p in ln['pts']]
    for h in spec.get('hlines', []):
        if h.get('fit', True):
            prices.append(h['price'])
    prices += spec.get('fit', [])
    bx = spec.get('box')
    if bx:
        prices += [bx['entry'], bx['stop']] + list(bx.get('targets', []))[: bx.get('fit_targets', 1)]
    lo, hi = min(prices), max(prices)
    m = (hi - lo) * 0.06 or 1
    lo -= m; hi += m
    X = lambda ms: L + ((ms - t0) / step + 0.5) * (W - L - R) / n
    Y = lambda p: T + (hi - p) / (hi - lo) * (H - T - B)
    tx = lambda s: X(parse_t(s, tz)) if isinstance(s, str) else X(s)

    def font(sz, bold=True):
        for f in (['C:/Windows/Fonts/segoeuib.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'] if bold else
                  ['C:/Windows/Fonts/segoeui.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf']):
            try:
                return ImageFont.truetype(f, sz)
            except Exception:
                pass
        try:
            return ImageFont.truetype('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf', sz)
        except Exception:
            return ImageFont.load_default()

    im = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(im, 'RGBA')
    # grid + price axis
    ps = nice_step(hi - lo, 12)
    p = __import__('math').ceil(lo / ps) * ps
    while p < hi:
        d.line([(L, Y(p)), (W - R, Y(p))], fill=(236, 238, 242))
        d.text((W - R + 8, Y(p)), ('%.2f' % p).rstrip('0').rstrip('.'), font=font(15, False), fill=(60, 60, 60), anchor='lm')
        p += ps
    # time axis
    span = n * step
    for cand in (300000, 900000, 1800000, 3600000, 7200000, 14400000, 21600000, 43200000, 86400000, 172800000, 604800000):
        if span / cand <= 14:
            break
    tt = ((t0 + tz * 3600000) // cand + 1) * cand - tz * 3600000
    while tt < t0 + n * step:
        x = X(tt)
        d.line([(x, T), (x, H - B)], fill=(240, 242, 245))
        lab = fmt_t(tt, tz, '%H:%M')
        if lab == '00:00':
            lab = fmt_t(tt, tz, '%d.%m')
        d.text((x, H - B + 8), lab, font=font(14, lab[2] == '.'), fill=(60, 60, 60), anchor='mt')
        tt += cand
    # position box (under candles)
    if bx:
        x0 = tx(bx['t0']); x1 = W - R
        e, s = bx['entry'], bx['stop']
        tg = list(bx.get('targets', []))
        far = tg[min(len(tg), bx.get('fit_targets', 1)) - 1] if tg else e
        d.rectangle([x0, min(Y(e), Y(far)), x1, max(Y(e), Y(far))], fill=(8, 153, 129, 46))
        d.rectangle([x0, min(Y(e), Y(s)), x1, max(Y(e), Y(s))], fill=(242, 54, 69, 46))
    # candles
    cw = max(1, (W - L - R) / n * 0.7)
    for (ms, o, h, l, c) in k:
        x = X(ms); col = (8, 153, 129) if c >= o else (242, 54, 69)
        d.line([(x, Y(h)), (x, Y(l))], fill=col)
        y1, y2 = sorted((Y(o), Y(c)))
        d.rectangle([x - cw / 2, y1, x + cw / 2, max(y2, y1 + 1)], fill=col)

    def dash(p1, p2, col, w=2, seg=10):
        (xa, ya), (xb, yb) = p1, p2
        Ln = ((xb - xa) ** 2 + (yb - ya) ** 2) ** .5
        kk = max(1, int(Ln / seg))
        for i in range(0, kk, 2):
            f1 = i / kk; f2 = min(1, (i + 1) / kk)
            d.line([(xa + (xb - xa) * f1, ya + (yb - ya) * f1), (xa + (xb - xa) * f2, ya + (yb - ya) * f2)], fill=col, width=w)

    def tag(y, text, col):
        d.rectangle([W - R + 2, y - 11, W - 2, y + 11], fill=col)
        d.text((W - R + 8, y), text, font=font(15), fill='white', anchor='lm')

    # horizontal levels
    for h in spec.get('hlines', []):
        col = COL.get(h.get('color', 'gray'), (120, 123, 134)); y = Y(h['price'])
        if not (T - 5 <= y <= H - B + 5):
            continue
        xs = tx(h['from']) if h.get('from') else L
        dash((xs, y), (W - R, y), col, 2 if h.get('bold') else 1)
        if h.get('label'):
            if h.get('left'):
                d.text((xs + 6, y - 3), h['label'], font=font(15), fill=col, anchor='lb')
            else:
                d.text((W - R - 6, y - 3), h['label'], font=font(15), fill=col, anchor='rb')
    # wave lines
    for ln in spec.get('lines', []):
        col = COL.get(ln.get('color', 'red'), (242, 54, 69))
        pts = [(tx(p[0]), Y(p[1])) for p in ln['pts']]
        w = ln.get('width', 2)
        for i in range(len(pts) - 1):
            if ln.get('dash'):
                dash(pts[i], pts[i + 1], col, w)
            else:
                d.line([pts[i], pts[i + 1]], fill=col, width=w)
        labels = ln.get('labels', [])
        off = len(pts) - len(labels)        # labels belong to the LAST points
        for j, lab in enumerate(labels):
            if not lab:
                continue
            i = j + off
            x, y = pts[i]
            prev = pts[i - 1][1] if i > 0 else y + 1
            up = y < prev                   # the point is a high (screen y is smaller)
            fs = ln.get('size', 16)
            yy = y - fs - 8 if up else y + fs + 8
            if ln.get('circle', True):
                r = fs * 0.5 + 6 + (3 if len(lab) > 2 else 0)
                d.ellipse([x - r, yy - fs * 0.5 - 6, x + r, yy + fs * 0.5 + 6], fill=(255, 255, 255, 235), outline=col, width=2)
            d.text((x, yy), lab, font=font(fs), fill=col, anchor='mm')
    # marks
    for mk in spec.get('marks', []):
        col = COL.get(mk.get('color', 'blue'), (41, 98, 255)); x, y = tx(mk['t']), Y(mk['price'])
        d.ellipse([x - 7, y - 7, x + 7, y + 7], outline=col, width=3)
        if mk.get('text'):
            d.text((x + 12, y - 12 if mk.get('above', True) else y + 12), mk['text'], font=font(15), fill=col, anchor='lm')
    # position box lines and labels
    if bx:
        e, s = bx['entry'], bx['stop']; risk = abs(e - s)
        x0 = tx(bx['t0'])
        d.line([(x0, Y(e)), (W - R, Y(e))], fill=(41, 98, 255), width=2); tag(Y(e), '%.2f' % e, (41, 98, 255))
        d.line([(x0, Y(s)), (W - R, Y(s))], fill=(242, 54, 69), width=2); tag(Y(s), '%.2f' % s, (242, 54, 69))
        names = bx.get('target_names', ['100%', '161,8%', '261,8%'])
        for i, t in enumerate(bx.get('targets', [])):
            if T <= Y(t) <= H - B:
                d.line([(x0, Y(t)), (W - R, Y(t))], fill=(8, 153, 129), width=2); tag(Y(t), '%.2f' % t, (8, 153, 129))
                d.text((x0 + 6, Y(t) - 3), 'цель %s  (+%.1fR)' % (names[i] if i < len(names) else '', abs(t - e) / risk), font=font(15), fill=(8, 153, 129), anchor='lb')
        d.text((x0 + 6, Y(e) - 3), bx.get('entry_label') or 'вход (слом)', font=font(15), fill=(41, 98, 255), anchor='lb')
        d.text((x0 + 6, Y(s) + 3), 'стоп  (риск %.2f = %.2f%%)' % (risk, risk / e * 100), font=font(15), fill=(242, 54, 69), anchor='lt')
    # last price tag
    lastc = k[-1][4]
    if not bx:
        tag(Y(lastc), '%.2f' % lastc, (90, 90, 90))
    # title and notes
    d.text((L + 4, 10), spec.get('title', 'ETH-USDT · %s · OKX spot' % a.tf), font=font(20), fill=(30, 30, 30))
    d.text((L + 4, 36), '%s · %s — %s (UTC%+d) · последняя цена %.2f' % (a.tf, fmt_t(k[0][0], tz, '%d.%m %H:%M'), fmt_t(k[-1][0], tz, '%d.%m %H:%M'), tz, lastc), font=font(14, False), fill=(110, 110, 110))
    note = spec.get('note', [])
    if note:
        f = font(15); wmax = max(d.textlength(s, font=f) for s in note)
        nx, ny = spec.get('note_xy', [L + 10, H - B - 14 - 22 * len(note)])
        d.rectangle([nx - 6, ny - 6, nx + wmax + 8, ny + 22 * len(note) + 2], fill=(255, 255, 255, 235), outline=(190, 190, 190))
        for i, s in enumerate(note):
            d.text((nx, ny + 22 * i), s, font=f, fill=(40, 40, 40))
    im.save(a.out)
    print('saved %s  bars=%d  %s..%s  low=%.2f high=%.2f last=%.2f' % (a.out, len(k), fmt_t(k[0][0], tz), fmt_t(k[-1][0], tz), min(c[3] for c in k), max(c[2] for c in k), lastc))


def hl(a):
    tz = a.tz
    f, t = parse_t(a.frm, tz), parse_t(a.to, tz)
    bars = int((t - f) / TFMS[a.tf]) + 1
    k = [c for c in fetch(a.symbol, a.tf, bars, t) if f <= c[0] <= t]
    if not k:
        sys.exit('no data')
    h = max(k, key=lambda c: c[2]); l = min(k, key=lambda c: c[3])
    print('bars=%d  HIGH %.2f at %s   LOW %.2f at %s' % (len(k), h[2], fmt_t(h[0], tz), l[3], fmt_t(l[0], tz)))
    if a.rows:
        for c in k:
            print('%s  H %.2f  L %.2f  C %.2f' % (fmt_t(c[0], tz, '%d.%m %H:%M'), c[2], c[3], c[4]))


def last(a):
    k = fetch(a.symbol, '1m', 1)
    print('%s  last %.2f' % (fmt_t(k[-1][0], a.tz), k[-1][4]))


def scen(a):
    """Draws one saved scenario exactly as the look wrote it: its five, fib levels and the expected path.
    Nothing is decided here: every point comes from the scenario."""
    st = json.load(open(a.state, encoding='utf-8'))
    st = st.get('state', st)
    sc = [x for x in st.get('scenarios', []) if x.get('id') == a.id]
    if not sc:
        sys.exit('no scenario ' + a.id)
    sc = sc[0]
    tz = a.tz
    now = parse_t(a.end, tz) if getattr(a, 'end', None) else int(time.time() * 1000)   # --end: picture of a finished setup
    five = sc.get('five') or {}
    exp = sc.get('expect') or []
    alt = sc.get('alt') or []
    abc = sc.get('abc') or {}
    abc_pts = [list(abc[k][:2]) + [k] for k in ('A', 'B', 'C') if isinstance(abc.get(k), list)]   # saved A-B-C points
    exp = abc_pts + [p for p in exp if not (len(p) > 2 and p[2] in [q[2] for q in abc_pts])]
    times = [parse_t(v[0], tz) for v in five.values()] + [parse_t(p[0], tz) for p in exp + alt]
    if not times:
        sys.exit('scenario %s has no points to draw' % a.id)
    first = min(min(times), now - 6 * 3600000)
    last_t = max(max(times), now)
    tf = a.tf_auto = None
    for tf in ('5m', '15m', '1h', '4h'):
        lead = (now - first) / TFMS[tf] * 1.2 + 20
        if lead <= 330:
            break
    a.tf = tf
    a.bars = int(lead)
    a.pad = max(0.08, (last_t - now) / TFMS[tf] / a.bars + 0.06)
    spec = {'title': 'ETH \u00b7 ' + sc.get('title', a.id), 'lines': [], 'hlines': []}
    order = [k for k in ('start', 'i', 'ii', 'iii', 'iv', 'v') if k in five]
    if len(order) >= 2:
        spec['lines'].append({'color': 'red', 'pts': [five[k] for k in order], 'labels': order[1:]})
    f0 = five.get('v', five.get('end'))
    for name, price in (sc.get('fib') or {}).items():
        spec['hlines'].append({'price': price, 'label': '%s (%s)' % (name.replace('.', ','), ('%.2f' % price).replace('.', ',')),
                               'color': 'red' if name == '0.618' else 'gray', 'bold': name == '0.618', 'from': f0[0] if f0 else None, 'left': True})
    def path(pts, col, start):
        prev = start
        for p in pts:
            if prev is not None:
                spec['lines'].append({'color': col, 'pts': [prev[:2], p[:2]], 'labels': [p[2] if len(p) > 2 else ''],
                                      'dash': parse_t(p[0], tz) > now, 'circle': len(p) < 3 or len(p[2]) <= 3, 'size': 16 if len(p) < 3 or len(p[2]) <= 3 else 14})
            prev = p
    path(exp, 'blue', f0)
    path(alt[1:], 'gray', alt[0] if alt else None)
    plan = sc.get('plan') or {}
    has_box = bool(plan.get('entry') and plan.get('stop') and sc.get('phase') in ('plan', 'in_trade', 'done'))
    if has_box:   # position: entry, stop, targets exactly as the look saved them
        t0 = sc.get('entry_time') or (abc['C'][0] if isinstance(abc.get('C'), list) else (f0[0] if f0 else None))
        spec['box'] = {'t0': t0, 'entry': plan['entry'], 'stop': plan['stop'], 'targets': list(plan.get('targets') or []), 'fit_targets': 1, 'entry_label': plan.get('entry_label')}
    for h in ([] if has_box else sc.get('marks_h', [])):
        spec['hlines'].append({'price': h[0], 'label': h[1], 'color': h[2] if len(h) > 2 else 'green', 'from': f0[0] if f0 else None, 'left': False})
    note = sc.get('pic_note')
    if note:
        spec['note'] = note if isinstance(note, list) else [note]
        spec['note_xy'] = [30, 70]
        allp = [v[1] for v in five.values()] + [p[1] for p in exp + alt]
        spec['fit'] = [max(allp) + (max(allp) - min(allp)) * (0.10 + 0.05 * len(spec['note']))]
    a.spec_obj = spec
    render(a)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['render', 'hl', 'last', 'scen'])
    ap.add_argument('--symbol', default='ETHUSDT'); ap.add_argument('--tf', default='5m'); ap.add_argument('--tz', type=int, default=1)
    ap.add_argument('--bars', type=int, default=300); ap.add_argument('--end'); ap.add_argument('--spec'); ap.add_argument('--out', default='chart.png')
    ap.add_argument('--pad', type=float, default=0.12); ap.add_argument('--width', type=int, default=1500); ap.add_argument('--height', type=int, default=900)
    ap.add_argument('--from', dest='frm'); ap.add_argument('--to'); ap.add_argument('--rows', action='store_true'); ap.add_argument('--state'); ap.add_argument('--id')
    a = ap.parse_args()
    {'render': render, 'hl': hl, 'last': last, 'scen': scen}[a.cmd](a)
