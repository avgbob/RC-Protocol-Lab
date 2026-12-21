#!/bin/sh
# Exercise the Compose deployment in its own project. This is not a public
# deploy and it does not open a serial port. If docker is missing, it fails
# closed. A developer .env in this directory is not written or deleted.
# `down -v` applies only to this project, not to unrelated volumes.
set -eu
cd "$(dirname "$0")"
if ! command -v docker >/dev/null 2>&1; then
  echo "unsupported: docker is not available. Nothing was built and nothing was started."
  exit 2
fi
unset COMPOSE_FILE COMPOSE_PROFILES COMPOSE_PATH_SEPARATOR COMPOSE_PROJECT_NAME
PASS="${HOSTED_BOOTSTRAP_PASSWORD:-ci-compose-password}"
PORT="${HOSTED_PUBLISH_PORT:-8088}"
PROJECT="protocol-lab-smoke-$$"
ENV_FILE=$(mktemp)
ENV_HASH=""
if [ -f .env ]; then
  ENV_HASH=$(sha256sum .env | awk 'NR==1 {print $1}')
fi
umask 077
cat > "$ENV_FILE" <<EOF
HOSTED_BOOTSTRAP_USER=admin
HOSTED_BOOTSTRAP_PASSWORD=${PASS}
HOSTED_PUBLISH_PORT=${PORT}
HOSTED_MAX_STORE_BYTES=${HOSTED_MAX_STORE_BYTES:-536870912}
EOF
dc() {
  docker compose -p "$PROJECT" --env-file "$ENV_FILE" -f docker-compose.yml "$@"
}
cleanup() {
  dc down -v >/dev/null 2>&1 || true
  rm -f "$ENV_FILE"
}
trap cleanup EXIT
dc up -d --build
ready=0
i=0
while [ "$i" -lt 60 ]; do
  if curl -sf "http://127.0.0.1:${PORT}/api/ready" >/dev/null; then
    ready=1
    break
  fi
  i=$((i + 1))
  sleep 2
done
if [ "$ready" != 1 ]; then
  dc logs || true
  echo "the compose stack did not become ready. Nothing was accepted as a deployment." >&2
  exit 1
fi
curl -sf "http://127.0.0.1:${PORT}/api/health" | grep -q '"commands_enabled": false'
code=$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"wrong-password"}' "http://127.0.0.1:${PORT}/api/login")
test "$code" = 401
TOKEN=$(curl -sf -H 'Content-Type: application/json' -H 'X-Return-Token: 1' \
  -d "{\"username\":\"admin\",\"password\":\"${PASS}\"}" "http://127.0.0.1:${PORT}/api/login" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
CAPTURE=$(CDPATH= cd -- ../host/tests/data && pwd)/hopdiag_one_trial.lines
EVID=$(python3 - "$PORT" "$TOKEN" "$CAPTURE" <<'PY'
import base64, json, sys, urllib.request
port, token, path = sys.argv[1], sys.argv[2], sys.argv[3]
body = {
    "filename": "hopdiag_one_trial.lines",
    "content_b64": base64.b64encode(open(path, "rb").read()).decode("ascii"),
    "confirm": "I authorize analysis of this capture",
    "transport": "replay",
    "evidence_class": "fixture",
}
req = urllib.request.Request(
    "http://127.0.0.1:%s/api/evidence" % port,
    data=json.dumps(body).encode("utf-8"),
    headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
    method="POST",
)
with urllib.request.urlopen(req, timeout=30) as res:
    print(json.load(res)["id"])
PY
)
JOB=$(python3 - "$PORT" "$TOKEN" "$EVID" <<'PY'
import json, sys, urllib.request
port, token, evidence = sys.argv[1], sys.argv[2], sys.argv[3]
body = {"evidence_id": evidence, "confirm": "I authorize analysis of this capture"}
req = urllib.request.Request(
    "http://127.0.0.1:%s/api/jobs" % port,
    data=json.dumps(body).encode("utf-8"),
    headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
    method="POST",
)
with urllib.request.urlopen(req, timeout=30) as res:
    print(json.load(res)["id"])
PY
)
python3 - "$PORT" "$TOKEN" "$JOB" <<'PY'
import json, sys, time, urllib.request
port, token, job = sys.argv[1], sys.argv[2], sys.argv[3]
deadline = time.time() + 90
while time.time() < deadline:
    req = urllib.request.Request(
        "http://127.0.0.1:%s/api/jobs/%s" % (port, job),
        headers={"Authorization": "Bearer " + token},
    )
    with urllib.request.urlopen(req, timeout=15) as res:
        item = json.load(res)
    if item["status"] in ("succeeded", "failed", "cancelled"):
        if item["status"] != "succeeded" or not (item.get("result") or {}).get("ok"):
            sys.stderr.write("queued analysis finished as %s\n" % item["status"])
            sys.exit(1)
        sys.exit(0)
    time.sleep(1)
sys.stderr.write("queued analysis did not finish\n")
sys.exit(1)
PY
dc stop worker
EVID2=$(python3 - "$PORT" "$TOKEN" "$CAPTURE" <<'PY'
import base64, json, sys, urllib.request
port, token, path = sys.argv[1], sys.argv[2], sys.argv[3]
body = {
    "filename": "second.lines",
    "content_b64": base64.b64encode(open(path, "rb").read()).decode("ascii"),
    "confirm": "I authorize analysis of this capture",
    "transport": "replay",
    "evidence_class": "fixture",
}
req = urllib.request.Request(
    "http://127.0.0.1:%s/api/evidence" % port,
    data=json.dumps(body).encode("utf-8"),
    headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
    method="POST",
)
with urllib.request.urlopen(req, timeout=30) as res:
    print(json.load(res)["id"])
PY
)
CANCEL_JOB=$(python3 - "$PORT" "$TOKEN" "$EVID2" <<'PY'
import json, sys, urllib.request
port, token, evidence = sys.argv[1], sys.argv[2], sys.argv[3]
body = {"evidence_id": evidence, "confirm": "I authorize analysis of this capture"}
req = urllib.request.Request(
    "http://127.0.0.1:%s/api/jobs" % port,
    data=json.dumps(body).encode("utf-8"),
    headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
    method="POST",
)
with urllib.request.urlopen(req, timeout=30) as res:
    print(json.load(res)["id"])
PY
)
python3 - "$PORT" "$TOKEN" "$CANCEL_JOB" <<'PY'
import json, sys, urllib.request
port, token, job = sys.argv[1], sys.argv[2], sys.argv[3]
req = urllib.request.Request(
    "http://127.0.0.1:%s/api/jobs/%s/cancel" % (port, job),
    data=b"{}",
    headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
    method="POST",
)
with urllib.request.urlopen(req, timeout=15) as res:
    item = json.load(res)
if item["status"] != "cancelled":
    sys.stderr.write("cancel did not stick: %s\n" % item["status"])
    sys.exit(1)
PY
RECOVER_JOB=$(python3 - "$PORT" "$TOKEN" "$EVID" <<'PY'
import json, sys, urllib.request
port, token, evidence = sys.argv[1], sys.argv[2], sys.argv[3]
body = {"evidence_id": evidence, "confirm": "I authorize analysis of this capture"}
req = urllib.request.Request(
    "http://127.0.0.1:%s/api/jobs" % port,
    data=json.dumps(body).encode("utf-8"),
    headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
    method="POST",
)
with urllib.request.urlopen(req, timeout=30) as res:
    print(json.load(res)["id"])
PY
)
dc exec -T api python3 -c "import sqlite3,sys; db=sqlite3.connect('/var/lib/protocol-lab/lab.sqlite', timeout=10); db.execute(\"UPDATE jobs SET status='running', stage='analyzing', lease_until='2000-01-01T00:00:00Z', attempt_id='dead', cancel_requested=0, recover_count=0 WHERE id=?\", (sys.argv[1],)); db.commit()" "$RECOVER_JOB"
dc start worker
python3 - "$PORT" "$TOKEN" "$RECOVER_JOB" <<'PY'
import json, sys, time, urllib.request
port, token, job = sys.argv[1], sys.argv[2], sys.argv[3]
deadline = time.time() + 90
while time.time() < deadline:
    req = urllib.request.Request(
        "http://127.0.0.1:%s/api/jobs/%s" % (port, job),
        headers={"Authorization": "Bearer " + token},
    )
    with urllib.request.urlopen(req, timeout=15) as res:
        item = json.load(res)
    if item["status"] in ("succeeded", "failed", "cancelled"):
        if item["status"] != "succeeded":
            sys.stderr.write("recovered job finished as %s %s\n" % (item["status"], item.get("error")))
            sys.exit(1)
        sys.exit(0)
    time.sleep(1)
sys.stderr.write("recovered job did not finish\n")
sys.exit(1)
PY
dc restart api
ready=0
i=0
while [ "$i" -lt 40 ]; do
  if curl -sf "http://127.0.0.1:${PORT}/api/ready" >/dev/null; then
    ready=1
    break
  fi
  i=$((i + 1))
  sleep 2
done
test "$ready" = 1
python3 - "$PORT" "$TOKEN" "$EVID" <<'PY'
import json, sys, urllib.request
port, token, evidence = sys.argv[1], sys.argv[2], sys.argv[3]
req = urllib.request.Request(
    "http://127.0.0.1:%s/api/evidence" % port,
    headers={"Authorization": "Bearer " + token},
)
with urllib.request.urlopen(req, timeout=15) as res:
    rows = json.load(res)["evidence"]
if not any(row["id"] == evidence for row in rows):
    sys.stderr.write("evidence did not survive the API restart\n")
    sys.exit(1)
PY
dc exec -T api /bin/sh /opt/lab/hopdiag-ng/hosted/backup.sh /var/lib/protocol-lab /tmp/lab.tar
dc exec -T api /bin/sh /opt/lab/hopdiag-ng/hosted/restore.sh /tmp/lab.tar /tmp/restored
dc exec -T api python3 -c "import sqlite3; n=sqlite3.connect('/tmp/restored/lab.sqlite').execute('select count(*) from evidence').fetchone()[0]; assert n >= 1, n; print('restored evidence', n)"
if [ -n "$ENV_HASH" ]; then
  now=$(sha256sum .env | awk 'NR==1 {print $1}')
  test "$now" = "$ENV_HASH"
fi
echo "compose smoke passed"
