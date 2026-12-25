#!/usr/bin/env bash
# Only uses a disposable volume and a container with no external connectivity.
set -euo pipefail
app="cdwater-test-$$"
vol="$(docker volume create)"
cleanup() {
    docker container rm --force "$app" >/dev/null 2>&1 || true
    docker volume rm "$vol" >/dev/null
}
trap cleanup EXIT
docker build -t "$app" cdwater
docker run --detach --name "$app" --hostname 1234abcd-cdwater --network none \
    --mount "type=volume,source=$vol,target=/homeassistant" "$app" >/dev/null
wait_ready() {
    for _ in $(seq 1 75); do
        if docker exec "$app" python -c "import json, urllib.request as u; assert json.load(u.urlopen('http://127.0.0.1:18420/health',timeout=2))['status']=='ok'" 2>/dev/null; then
            return 0
        fi
        sleep 1
    done
    docker logs "$app"
    exit 1
}
wait_ready
docker exec -i "$app" python -B - <<'PY'
from pathlib import Path
import ast, json, urllib.request, urllib.error
p=Path("/homeassistant/custom_components/cdwater")
assert json.loads((p/'manifest.json').read_text())['domain']=='cdwater'
for f in p.glob("*.py"):
    ast.parse(f.read_text())
assert '1234abcd-cdwater' in (p/'_cdwater_link.py').read_text()
assert 'Uid:\t65534\t65534' in Path('/proc/1/status').read_text()
try:
    urllib.request.urlopen('http://127.0.0.1:18420/ocr',data=b'',timeout=2)
except urllib.error.HTTPError as err:
    assert err.code==403
else:
    raise AssertionError("Unauthenticated request accepted")
PY
snapshot() {
    docker exec "$app" stat -c '%i %Y' /homeassistant/custom_components/cdwater/_cdwater_link.py
}
before="$(snapshot)"
docker restart "$app" >/dev/null
wait_ready
test "$(snapshot)" = "$before"
echo "PASS · installed once, ran unprivileged, denied unauthenticated requests and restarted"
