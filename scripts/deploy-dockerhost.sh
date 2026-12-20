#!/bin/bash
# Durtle Emberglow - deploy / upgrade / lifecycle on the Dockerhost (Unraid box).
#
# Same shape as ChoreTracker's scripts/deploy-dockerhost.sh:
#   - single runtime container `durtle-emberglow`
#   - bridge network, host port 8789 -> container 8787
#     (8787 on the host is readarr; do not "fix" this back to 8787)
#   - config/data bind: /mnt/user/appdata/durtle-emberglow -> /data
#   - image pulled from the registry (newb23/durtle-emberglow), never built here
#   - restart unless-stopped, PUID/PGID/TZ per Unraid convention
#   - net.unraid.docker.managed=dockerman label so Unraid's Docker tab owns it
#
# Subcommands:
#   deploy   (default) pull the pinned tag, swap the container, health check, prune
#   stop     stop + remove the container (image and data are kept)
#   start    start the existing container (or recreate it if it is gone)
#   update   force-update: pull the tag again (by digest), then swap + health + prune
#   upgrade  update only if the registry digest differs from what is deployed;
#            a no-op (exit 0) when already current -- this is what cron runs
#   status   print container state, image digest, and health
#
# Environment (read from scripts/deploy.env, gitignored, if present):
#   EMBERGLOW_TAG     image tag to deploy (default: latest)
#   EMBERGLOW_PORT    host port (default: 8789)
#   DURTLE_WANIKANI_TOKEN, DURTLE_API_KEY, DURTLE_SUMMARY_INTERVAL, DURTLE_ASSIGNMENTS_INTERVAL
#   DEPLOY_SSH        override the ssh target (default root@23.23.23.62)
#
# Usage:
#   scripts/deploy-dockerhost.sh [deploy|stop|start|update|upgrade|status]
set -euo pipefail

HOST="${DEPLOY_SSH:-root@23.23.23.62}"
APP=durtle-emberglow
IMAGE_REPO=newb23/durtle-emberglow
APPDATA=/mnt/user/appdata/durtle-emberglow

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="${SCRIPT_DIR}/deploy.env"
[ -f "${ENV_FILE}" ] && . "${ENV_FILE}"

: "${EMBERGLOW_TAG:=latest}"
: "${EMBERGLOW_PORT:=8789}"
: "${DURTLE_DB_PATH:=/data/emberglow.db}"
: "${DURTLE_SUMMARY_INTERVAL:=300}"
: "${DURTLE_ASSIGNMENTS_INTERVAL:=600}"

IMAGE="${IMAGE_REPO}:${EMBERGLOW_TAG}"
PORT_MAP="${EMBERGLOW_PORT}:8787"
HEALTH_URL="http://${HOST#*@}:${EMBERGLOW_PORT}/healthz"

ssh_dh() { ssh -o BatchMode=yes -o ConnectTimeout=10 "$HOST" "$@"; }

# The image digest of what the registry serves for the tag right now.
remote_digest() {
  # Docker's own output includes the digest: "docker.io/newb23/durtle-emberglow:latest@sha256:..."
  ssh_dh "docker pull -q '${IMAGE}' >/dev/null 2>&1; docker inspect --format '{{index .RepoDigests 0}}' '${IMAGE}' 2>/dev/null | sed 's/.*@//'"
}

# The registry digest of the image the container currently runs (empty if absent).
# The registry digest is the RepoDigest of the image the container points at;
# the container's own .Image is a local image ID and is not comparable to it.
running_digest() {
  ssh_dh "img=\$(docker inspect --format '{{.Image}}' '${APP}' 2>/dev/null) || exit 0; [ -n \"\$img\" ] || exit 0; docker inspect --format '{{index .RepoDigests 0}}' \"\$img\" 2>/dev/null | sed 's/.*@//'" || true
}

health_ok() {
  local i
  for i in $(seq 1 12); do
    if curl -fsS -m 4 "$HEALTH_URL" >/dev/null 2>&1; then return 0; fi
    sleep 5
  done
  return 1
}

print_health() {
  echo -n "healthy: "
  curl -fsS -m 4 "$HEALTH_URL" || true
  echo
}

container_cmd() {
  # The full run vector. Kept in one place so deploy/start/update cannot drift.
  cat <<CMD
docker run -d --name ${APP} \
  -p ${PORT_MAP} \
  -v ${APPDATA}:/data \
  -e PUID=99 -e PGID=100 -e TZ=Asia/Tokyo \
  -e DURTLE_DB_PATH='${DURTLE_DB_PATH}' \
  -e DURTLE_WANIKANI_TOKEN='${DURTLE_WANIKANI_TOKEN:-}' \
  -e DURTLE_API_KEY='${DURTLE_API_KEY:-}' \
  -e DURTLE_SUMMARY_INTERVAL='${DURTLE_SUMMARY_INTERVAL}' \
  -e DURTLE_ASSIGNMENTS_INTERVAL='${DURTLE_ASSIGNMENTS_INTERVAL}' \
  --restart unless-stopped \
  --label net.unraid.docker.managed=dockerman \
  ${IMAGE}
CMD
}

swap() {
  # build -> rm old container -> run new -> health -> prune.
  # Prune comes after the swap: the running old container pins the old image.
  local image_digest="$1"
  echo "== stop + remove old container (releases its image) =="
  ssh_dh "docker rm -f ${APP} >/dev/null 2>&1 || true"
  echo "== start new container (${IMAGE}) =="
  ssh_dh "mkdir -p ${APPDATA}; chown 1000:1000 ${APPDATA} 2>/dev/null || true; $(container_cmd)"
  echo "== wait for health =="
  if health_ok; then
    print_health
  else
    echo "WARNING: /health not green within 60s -- check: ssh ${HOST} docker logs ${APP}"
  fi
  echo "== prune dangling images (old build now unreferenced) =="
  ssh_dh "docker image prune -f >/dev/null 2>&1 || true"
  echo "deployed ${IMAGE} (container image ${image_digest:-unknown})"
}

CMD="${1:-deploy}"

case "$CMD" in
  deploy|update)
    if [ -z "${DURTLE_WANIKANI_TOKEN:-}" ]; then
      echo "ERROR: DURTLE_WANIKANI_TOKEN is not set (scripts/deploy.env); refusing to deploy a tokenless container" >&2
      exit 2
    fi
    echo "== pull ${IMAGE} =="
    ssh_dh "docker pull '${IMAGE}'"
    swap "$(running_digest)"
    ;;

  upgrade)
    # Cron-friendly: only swap when the registry digest differs from what runs.
    want="$(remote_digest || true)"
    have="$(running_digest || true)"
    if [ -z "$want" ]; then
      echo "upgrade: could not resolve registry digest for ${IMAGE}; leaving container alone" >&2
      exit 1
    fi
    if [ "$want" = "$have" ] && ssh_dh "docker inspect --format '{{.State.Running}}' ${APP}" 2>/dev/null | grep -qx true; then
      echo "upgrade: ${IMAGE} already deployed (${have#sha256:}) -- no-op"
      exit 0
    fi
    echo "upgrade: ${IMAGE} digest changed (${have#sha256:} -> ${want#sha256:})"
    if [ -z "${DURTLE_WANIKANI_TOKEN:-}" ]; then
      echo "ERROR: DURTLE_WANIKANI_TOKEN is not set (scripts/deploy.env); refusing to deploy a tokenless container" >&2
      exit 2
    fi
    swap "$want"
    ;;

  stop)
    echo "== stop + remove ${APP} (image and data kept) =="
    ssh_dh "docker rm -f ${APP} >/dev/null 2>&1 || true"
    echo "stopped"
    ;;

  start)
    echo "== start ${APP} =="
    if ssh_dh "docker inspect ${APP} >/dev/null 2>&1"; then
      ssh_dh "docker start ${APP}" >/dev/null
    else
      ssh_dh "docker pull '${IMAGE}' >/dev/null && mkdir -p ${APPDATA}; $(container_cmd)"
    fi
    if health_ok; then print_health; else echo "WARNING: /health not green within 60s"; fi
    ;;

  status)
    echo "tag:        ${IMAGE}"
    echo "registry:   $(remote_digest || echo unknown)"
    echo "container:  $(running_digest || echo absent)"
    ssh_dh "docker ps -a --filter name=^/${APP}\$ --format '{{.Names}} | {{.Status}} | {{.Image}} | {{.Ports}}'" || true
    ;;

  *)
    echo "usage: $0 [deploy|stop|start|update|upgrade|status]" >&2
    exit 2
    ;;
esac
