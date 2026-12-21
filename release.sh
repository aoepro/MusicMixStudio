#!/bin/bash
# Đẩy tag + đăng release. Cần: GITHUB_TOKEN (repo scope) và remote origin đã trỏ đúng repo.
set -euo pipefail
REPO=aoepro/MusicMixStudio
VERSION=1.4.12
TAG=v$VERSION
: "${GITHUB_TOKEN:?can GITHUB_TOKEN}"
cd "$(dirname "$0")"
git push origin HEAD:main
git tag -f "$TAG" >/dev/null 2>&1 || true
git push -f origin "$TAG"
python3 - "$REPO" "$TAG" <<'PY'
import json, os, sys, urllib.request
repo, tag = sys.argv[1], sys.argv[2]
tok = os.environ['GITHUB_TOKEN']
notes = open('RELEASE_NOTES.md', encoding='utf-8').read()
def api(method, url, data=None, raw=None, ctype='application/json'):
    req = urllib.request.Request(url, method=method, data=raw if raw is not None else (json.dumps(data).encode() if data is not None else None))
    req.add_header('Authorization', 'Bearer ' + tok)
    req.add_header('Accept', 'application/vnd.github+json')
    if raw is not None: req.add_header('Content-Type', ctype)
    with urllib.request.urlopen(req) as r:
        body = r.read()
        return json.loads(body) if body else {}
rel = api('POST', f'https://api.github.com/repos/{repo}/releases', {'tag_name': tag, 'name': f'MusicMix Studio {tag[1:]}', 'body': notes})
for name in ('MusicMix-Studio-Setup.exe', 'MusicMix-Studio-Setup.exe.sha256'):
    path = 'dist/' + name
    raw = open(path, 'rb').read()
    up = api('POST', rel['upload_url'].split('{')[0] + f'?name={name}', raw=raw, ctype='application/octet-stream')
    print('uploaded', up.get('name'), up.get('size'))
print('release', rel['html_url'])
PY
