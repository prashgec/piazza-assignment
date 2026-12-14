#!/usr/bin/env bash
# Run as root on the assignment VM after loading the versioned Docker image.
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo "Run with sudo bash scripts/deploy-vm.sh [image] [image-archive]" >&2
  exit 1
fi

image=${1:-piazza:1.0.0}
archive=${2:-}
app_dir=/opt/piazza

if ! command -v docker >/dev/null; then
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io python3
fi
systemctl enable --now docker
if [[ -n "$archive" ]]; then
  docker load --input "$archive"
fi
docker image inspect "$image" --format 'Deploying image {{.Id}}'

install -d -m 0755 "$app_dir"
install -d -o 10001 -g 10001 -m 0750 "$app_dir/data"

# Create a persistent secret once, exclusively on the VM, without printing it.
python3 - <<'PY'
import os
from pathlib import Path
import secrets

path = Path('/opt/piazza/runtime.env')
if not path.exists():
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        stream.write('JWT_SECRET=' + secrets.token_urlsafe(48) + '\n')
        stream.write('DATABASE_URL=sqlite:////data/piazza.db\n')
        stream.write('ACCESS_TOKEN_MINUTES=30\nAPP_VERSION=1.0.0\n')
os.chmod(path, 0o600)
PY

previous=''
if docker container inspect piazza >/dev/null 2>&1; then
  previous="piazza-previous-$(date +%s)"
  docker stop piazza
  docker rename piazza "$previous"
fi

rollback() {
  docker rm -f piazza >/dev/null 2>&1 || true
  if [[ -n "$previous" ]]; then
    docker rename "$previous" piazza
    docker start piazza
  fi
}

if ! docker run --detach --name piazza --restart unless-stopped \
  --publish 8000:8000 \
  --env-file "$app_dir/runtime.env" \
  --mount "type=bind,src=$app_dir/data,dst=/data" \
  "$image"; then
  rollback
  exit 1
fi

ready=false
for attempt in {1..30}; do
  if python3 -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=3)' 2>/dev/null; then
    ready=true
    break
  fi
  sleep 2
done
if [[ "$ready" != true ]]; then
  docker logs --tail 30 piazza
  rollback
  exit 1
fi

if [[ -n "$previous" ]]; then
  docker rm "$previous"
fi
docker inspect piazza --format 'Container {{.Name}}: {{.State.Status}}; image {{.Image}}'
python3 -c 'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8000/health").read().decode())'
