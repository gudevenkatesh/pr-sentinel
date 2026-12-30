"""Focused checks of preserved source methods; not a full upstream test suite.

Uses standard-library AST extraction to avoid importing entire upstream packages.
This is label evidence only, never agent input.
"""
import ast
import json
import tarfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parent


def source(case, revision, path):
    with tarfile.open(ROOT / case / (revision + '.tar.gz')) as archive:
        member = next(m for m in archive.getmembers() if m.name.endswith('/' + path))
        return archive.extractfile(member).read().decode('utf-8')


def method(case, revision, path, name, namespace=None):
    tree = ast.parse(source(case, revision, path))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    env = dict(namespace or {})
    exec(compile(ast.Module(body=[node], type_ignores=[]), path, 'exec',
                 flags=__import__('__future__').annotations.compiler_flag), env)
    return env[name], node.lineno


def validate():
    results = {}
    case = '01-stream-error'
    content, line = method(case, 'head', 'src/requests/models.py', 'content', {'CONTENT_CHUNK_SIZE': 10240})
    calls = []
    original = OSError('original read error')
    def stream(size):
        calls.append(size)
        if len(calls) == 1:
            raise original
        return iter([b'retried'])
    response = SimpleNamespace(_content=False, _content_consumed=False, status_code=200,
                               raw=object(), iter_content=stream)
    for _ in range(2):
        try:
            content(response)
        except OSError as exc:
            assert exc is original
    assert len(calls) == 2  # Cached exception was checked only AFTER a second read.
    results[case] = {'check': 'cached stream failure still retries source before re-raising', 'read_calls': 2, 'method_line': line}

    case = '02-cookie-popitem'
    popitem, line = method(case, 'head', 'src/requests/cookies.py', 'popitem')
    # Model the documented CookieJar name-based deletion contract.
    class Jar:
        def __init__(self):
            self.entries = [('dup', 'a', 'a.example'), ('dup', 'b', 'b.example')]
        def iteritems(self):
            return iter((name, value) for name, value, domain in self.entries)
        def __delitem__(self, name):
            self.entries = [entry for entry in self.entries if entry[0] != name]
    jar = Jar()
    assert popitem(jar) == ('dup', 'a')
    assert jar.entries == []
    results[case] = {'check': 'one popitem removes both same-name cookies in modeled jar', 'method_line': line,
                     'corroboration': 'upstream corrective commit 6aa944469926f4eba9c4f535b7fe4039370ceef3'}

    case = '03-unknown-body-length'
    super_len, _ = method(case, 'head', 'src/requests/utils.py', 'super_len', {'is_urllib3_1': False})
    class UnknownLengthBody:
        def read(self, size=-1):
            return b'nonempty body'
    body = UnknownLengthBody()
    assert super_len(body) == 0
    headers_by_revision = {}
    for revision in ('base', 'head'):
        prepare, line = method(case, revision, 'src/requests/models.py', 'prepare_content_length',
                               {'super_len': super_len, 'builtin_str': str})
        request = SimpleNamespace(headers={}, method='POST')
        prepare(request, body)
        headers_by_revision[revision] = request.headers
    assert 'Content-Length' not in headers_by_revision['base']
    assert headers_by_revision['head']['Content-Length'] == '0'
    results[case] = {'check': 'unknown length converted to zero-length header at head only',
                     'headers': headers_by_revision, 'method_line': line}

    case = '05-debugger-guard'
    trust, line = method(case, 'head', 'src/werkzeug/debug/__init__.py', 'check_pin_trust')
    debugger = SimpleNamespace(pin=None, _failed_pin_auth=SimpleNamespace(value=10))
    assert trust(debugger, {}) is True
    debugger.pin = '123'
    assert trust(debugger, {}) is False
    results[case] = {'check': 'existing pin=None guard bypasses lockout; configured pin locks out', 'method_line': line}
    return results


if __name__ == '__main__':
    print(json.dumps(validate(), indent=2))
