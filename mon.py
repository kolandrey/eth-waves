# -*- coding: utf-8 -*-
"""Talks to the price watcher (Google Apps Script web app). Plumbing only.

  python mon.py get                      -> prints state, levels, waiting events, price
  python mon.py put plan.json            -> saves {"state":..., "levels":[...], "next_look_min":N, "ack":K}
  python mon.py send --text "..." [--photo a.png] [--silent]   -> Telegram via the watcher (always with sound; --silent is ignored); prints photo file_id
"""
import sys, json, base64, urllib.request, os, argparse

HERE = os.path.dirname(os.path.abspath(__file__))


def url():
    u = os.environ.get('WATCHER_URL')
    if not u:
        u = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8')).get('watcher_url')
    if not u:
        sys.exit('watcher_url is not set in config.json')
    return u


def call(body):
    req = urllib.request.Request(url(), data=json.dumps(body).encode('utf-8'), headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode('utf-8'))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['get', 'put', 'send'])
    ap.add_argument('file', nargs='?')
    ap.add_argument('--text', default=''); ap.add_argument('--photo'); ap.add_argument('--silent', action='store_true')
    a = ap.parse_args()
    if a.cmd == 'get':
        out = call({'a': 'get'})
    elif a.cmd == 'put':
        body = json.load(open(a.file, encoding='utf-8')); body['a'] = 'put'
        out = call(body)
    else:
        body = {'a': 'send', 'text': a.text, 'silent': False}  # owner, 20 Dec 2026: everything in the bot comes WITH sound; --silent is ignored
        if a.photo:
            body['photo_b64'] = base64.b64encode(open(a.photo, 'rb').read()).decode()
        out = call(body)
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if not out.get('ok'):
        sys.exit(1)
