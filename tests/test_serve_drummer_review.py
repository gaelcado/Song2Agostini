import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lab/scripts'))
import serve_drummer_review as srv  # noqa: E402


def test_page_and_answers_only_under_secret_path(tmp_path):
    page = tmp_path / 'p.html'; page.write_text('<html>ok</html>')
    answers = tmp_path / 'a'; answers.mkdir()
    server = ThreadingHTTPServer(('127.0.0.1', 0), srv.make_handler(page, 'sekret', answers))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        assert urllib.request.urlopen(base + '/r/sekret/').read() == b'<html>ok</html>'
        for bad in ('/', '/r/other/', '/index.html'):
            try:
                urllib.request.urlopen(base + bad); raise AssertionError(bad)
            except urllib.error.HTTPError as e:
                assert e.code == 404
        req = urllib.request.Request(base + '/r/sekret/api/reponses', json.dumps({'answers': {'nom': 'x'}, 'text': 't'}).encode(), {'Content-Type': 'application/json'})
        assert json.load(urllib.request.urlopen(req)) == {'ok': True}
        files = list(answers.glob('*.json'))
        assert len(files) == 1 and oct(files[0].stat().st_mode)[-3:] == '600'
        assert json.loads(files[0].read_text())['answers']['nom'] == 'x'
        for body in (b'not json', b'{"answers": 1}'):
            try:
                urllib.request.urlopen(urllib.request.Request(base + '/r/sekret/api/reponses', body)); raise AssertionError
            except urllib.error.HTTPError as e:
                assert e.code == 400
    finally:
        server.shutdown()


def test_password_gate_is_server_side_and_case_insensitive(tmp_path):
    page = tmp_path / 'p.html'; page.write_text('<html>SECRET-PAGE</html>')
    answers = tmp_path / 'a'; answers.mkdir()
    server = ThreadingHTTPServer(('127.0.0.1', 0), srv.make_handler(page, 'key', answers, 'Exemple'))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        assert b'SECRET-PAGE' not in urllib.request.urlopen(base + '/').read()  # gate, not the page
        body = json.dumps({'answers': {'a': 1}}).encode()
        try:
            urllib.request.urlopen(urllib.request.Request(base + '/api/reponses', body)); raise AssertionError
        except urllib.error.HTTPError as e:
            assert e.code == 401
        try:
            urllib.request.urlopen(urllib.request.Request(base + '/login', b'password=nope')); raise AssertionError
        except urllib.error.HTTPError as e:
            assert e.code == 401
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k): return None
        opener = urllib.request.build_opener(NoRedirect)
        try:
            opener.open(urllib.request.Request(base + '/login', b'password=++EXEMPLE+'))
        except urllib.error.HTTPError as e:
            assert e.code == 303
            cookie = e.headers['Set-Cookie'].split(';')[0]
        assert urllib.request.urlopen(urllib.request.Request(base + '/', headers={'Cookie': cookie})).read() == b'<html>SECRET-PAGE</html>'
        ok = urllib.request.Request(base + '/api/reponses', body, {'Cookie': cookie})
        assert json.load(urllib.request.urlopen(ok)) == {'ok': True}
    finally:
        server.shutdown()


def test_extra_page_behind_same_password_with_next_redirect(tmp_path):
    page = tmp_path / 'p.html'; page.write_text('MAIN')
    other = tmp_path / 'o.html'; other.write_text('OTHER-PAGE')
    answers = tmp_path / 'a'; answers.mkdir()
    server = ThreadingHTTPServer(('127.0.0.1', 0), srv.make_handler(page, 'key', answers, 'pw', {'comparaison': other}))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        gate = urllib.request.urlopen(base + '/comparaison').read()
        assert b'OTHER-PAGE' not in gate and b'value="/comparaison"' in gate
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k): return None
        opener = urllib.request.build_opener(NoRedirect)
        try:
            opener.open(urllib.request.Request(base + '/login', b'password=PW&next=%2Fcomparaison'))
        except urllib.error.HTTPError as e:
            assert e.code == 303 and e.headers['Location'] == '/comparaison'
            cookie = e.headers['Set-Cookie'].split(';')[0]
        assert urllib.request.urlopen(urllib.request.Request(base + '/comparaison', headers={'Cookie': cookie})).read() == b'OTHER-PAGE'
        try:  # open redirect attempt falls back to /
            opener.open(urllib.request.Request(base + '/login', b'password=pw&next=https%3A%2F%2Fevil.test'))
        except urllib.error.HTTPError as e:
            assert e.headers['Location'] == '/'
        try:
            urllib.request.urlopen(base + '/nope'); raise AssertionError
        except urllib.error.HTTPError as e:
            assert e.code == 404
    finally:
        server.shutdown()
