"""Serve the drummer review page and collect answers, on the local machine only.

Binds to 127.0.0.1 by default; exposing it (tailnet, tunnel) is a separate, explicit decision.
The page lives under a secret path /r/<token>/ ; answers are POSTed to /r/<token>/api/reponses and written
as mode-600 JSON files in --answers. The token is read from --token-file (never printed).
"""
import argparse
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.parse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MAX_BODY = 256 * 1024


LOGIN = """<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Revue batterie</title><body style="font:20px system-ui;max-width:420px;margin:12vh auto;padding:0 20px">
<h1 style="font-size:28px">Revue batterie</h1><p>Entre le mot de passe qu'on t'a donné.</p>
<form method="post" action="/login"><input type="hidden" name="next" value="{next}"><input name="password" type="password" autofocus autocomplete="current-password"
 style="font:inherit;padding:10px;width:100%;box-sizing:border-box;border:1px solid #bbb;border-radius:8px">
<p style="color:#b00020">{error}</p><button style="font:inherit;padding:10px 22px;border-radius:8px;border:0;background:#1b5e9e;color:#fff">Entrer</button></form></body></html>"""


def html_escape(value: str) -> str:
    return value.replace('&', '&amp;').replace('"', '&quot;').replace('<', '&lt;').replace('>', '&gt;')


def norm(value: str) -> str:
    return value.strip().casefold()


def make_handler(page: Path, token: str, answers: Path, password: str | None = None, extra: dict | None = None):
    """Without `password`: page only under /r/<token>/. With it: page at / behind a server-side password
    (case-insensitive), a signed cookie, and a failure rate limit. Both modes write answers as mode-600 files."""
    gated = password is not None
    base = '/' if gated else f'/r/{token}/'
    cookie_value = hmac.new(token.encode(), b'revue-batteur-ok', hashlib.sha256).hexdigest()
    failures = deque()
    extra = extra or {}

    class Handler(BaseHTTPRequestHandler):
        server_version = 'RevueBatteur'

        def log_message(self, fmt, *args):  # never log paths, cookies or passwords
            print(time.strftime('%F %T'), self.command, self.path.split('?')[0] if gated else 'request', self.log_status if hasattr(self, 'log_status') else '', flush=True)

        def _authed(self):
            if not gated:
                return True
            for part in (self.headers.get('Cookie') or '').split(';'):
                k, _, v = part.strip().partition('=')
                if k == 'rb' and hmac.compare_digest(v, cookie_value):
                    return True
            return False

        def _send(self, code, body=b'', ctype='text/plain; charset=utf-8'):
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Robots-Tag', 'noindex, nofollow')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split('?')[0]
            if gated:
                target = page if path == '/' else extra.get(path.strip('/')) if path.strip('/') in extra else None
                if target is None:
                    return self._send(404, b'Not found')
                if not self._authed():
                    return self._send(200, LOGIN.format(error='', next=html_escape(path)).encode(), 'text/html; charset=utf-8')
                return self._send(200, target.read_bytes(), 'text/html; charset=utf-8')
            if path in (base, base.rstrip('/')):
                if path == base.rstrip('/'):
                    self.send_response(301); self.send_header('Location', base); self.end_headers(); return
                self._send(200, page.read_bytes(), 'text/html; charset=utf-8')
            else:
                self._send(404, b'Not found')

        def _login(self):
            now = time.monotonic()
            while failures and now - failures[0] > 60:
                failures.popleft()
            if len(failures) >= 10:
                return self._send(429, 'Trop d\'essais. Réessaie dans une minute.'.encode())
            length = min(int(self.headers.get('Content-Length') or 0), 1024)
            form = urllib.parse.parse_qs(self.rfile.read(length).decode('utf-8', 'replace'))
            given = form.get('password', [''])[0]
            nxt = form.get('next', ['/'])[0]
            nxt = nxt if (nxt == '/' or nxt.strip('/') in extra) and nxt.startswith('/') else '/'
            if hmac.compare_digest(norm(given).encode(), norm(password).encode()):
                self.send_response(303)
                self.send_header('Location', nxt)
                self.send_header('Set-Cookie', f'rb={cookie_value}; Path=/; Max-Age=1209600; HttpOnly; Secure; SameSite=Lax')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            failures.append(now)
            time.sleep(1)
            self._send(401, LOGIN.format(error='Mot de passe incorrect.', next=html_escape(nxt)).encode(), 'text/html; charset=utf-8')

        def do_POST(self):
            path = self.path.split('?')[0]
            if gated and path == '/login':
                return self._login()
            if path != base + 'api/reponses' or not self._authed():
                return self._send(404 if not gated or path != base + 'api/reponses' else 401, b'Not found')
            length = int(self.headers.get('Content-Length') or 0)
            if length <= 0 or length > MAX_BODY:
                return self._send(413, b'Too large')
            try:
                data = json.loads(self.rfile.read(length))
                assert isinstance(data, dict) and isinstance(data.get('answers'), dict)
            except Exception:
                return self._send(400, b'Bad request')
            name = f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}.json"
            data['received_at'] = time.strftime('%FT%T%z')
            target = answers / name
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w') as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            self._send(200, b'{"ok":true}', 'application/json')

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--page', required=True)
    ap.add_argument('--answers', required=True)
    ap.add_argument('--token-file', required=True)
    ap.add_argument('--password-file', help='enable the password gate at / (file mode 600, one line)')
    ap.add_argument('--extra-page', action='append', default=[], metavar='NAME=FILE', help='more pages at /NAME behind the same password')
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=8765)
    a = ap.parse_args()
    tf = Path(a.token_file)
    if not tf.exists():
        fd = os.open(tf, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write(secrets.token_urlsafe(18))
    token = tf.read_text().strip()
    answers = Path(a.answers); answers.mkdir(parents=True, exist_ok=True)
    os.chmod(answers, 0o700)
    srv = ThreadingHTTPServer((a.host, a.port), make_handler(Path(a.page), token, answers, Path(a.password_file).read_text().strip() if a.password_file else None,
                                                  {n: Path(f) for n, f in (x.split('=', 1) for x in a.extra_page)}))
    print(f'listening on {a.host}:{a.port}; answers in {answers}', flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()
