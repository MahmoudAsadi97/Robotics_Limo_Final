#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd -P)
service=$1
name=$2
shift 2
case "$service" in
  camera|relay) tag=ros2-jazzy-limo:20260929; id=75078d6ed68c0018eae1059954509fb9ee7721e0c8497e16b244a1c5d7f69401 ;;
  lidar|safety-link|route-link|touch-stop|touch-check|safety-test|rehearsal|navigation-test) tag=limo-lab:jazzy-cam; id=02e330184201eb334bfb20b6838e957ff10736dbf30a24d4d21c9b5dc4e19ceb ;;
  vision) tag=dustynv/nanoowl:r35.4.1; id=b1b713d9c0dcdb03d25a6fbe79c302f31257fe4301edccc5e8251a7cfe55b305 ;;
  *) exit 2 ;;
esac
[[ $(docker image inspect -f '{{.Id}}' "$tag") == sha256:"$id" ]] || { echo "Image mismatch: $tag" >&2; exit 1; }
cli=(docker compose)
if [[ -x "$root/../compose-bin/usr/libexec/docker/cli-plugins/docker-compose" ]]; then
    cli=("$root/../compose-bin/usr/libexec/docker/cli-plugins/docker-compose")
fi
export LIMO_UID=$(id -u) LIMO_GID=$(id -g)
export LIMO_USER="$LIMO_UID:$LIMO_GID"
sensor_options=()
if [[ $service == vision && -n ${LIMO_FRAME_SLOT:-} ]]; then
    [[ $LIMO_FRAME_SLOT =~ ^/dev/shm/limo-rgb-[[:alnum:]_]+$ && -f $LIMO_FRAME_SLOT && -O $LIMO_FRAME_SLOT && ! -L $LIMO_FRAME_SLOT ]]
    [[ $(stat -c %s "$LIMO_FRAME_SLOT") == 921600 ]]
    sensor_options+=(-v "$LIMO_FRAME_SLOT:/frame.rgb:ro" -e LIMO_FRAME_SLOT=/frame.rgb)
fi
if [[ $service == route-link && ${LIMO_COMPARE_BODY:-} == 1 ]]; then
    sensor_options+=(-e LIMO_COMPARE_BODY=1)
fi
if [[ $service == route-link && ${LIMO_COMPARE_FOOTPRINT:-} == 1 ]]; then
    sensor_options+=(-e LIMO_COMPARE_FOOTPRINT=1)
fi
if [[ $service == route-link && ${LIMO_COMPARE_FRONT:-} == 1 ]]; then
    sensor_options+=(-e LIMO_COMPARE_FRONT=1)
fi
if [[ $service == relay && ${LIMO_STAND_FEED:-} == 1 ]]; then
    sensor_options+=(-e LIMO_STAND_FEED=1)
fi
if [[ $service == relay && -n ${LIMO_FRAME_CHECK:-} ]]; then
    sensor_options+=(-e "LIMO_FRAME_CHECK=$LIMO_FRAME_CHECK")
    if [[ -n ${LIMO_MOUNT_DIGEST:-} ]]; then
        sensor_options+=(-e "LIMO_MOUNT_DIGEST=$LIMO_MOUNT_DIGEST")
    fi
fi
if [[ ${LIMO_REAL_SENSORS:-} == 93 && ( $service == camera || $service == lidar || $service == relay ) ]]; then
    sensor_options+=(-e ROS_DOMAIN_ID=93)
    if [[ $service == relay ]]; then
        sensor_options+=(-e LIMO_EXPORT_MODE=live -e "LIMO_LIVE_OBSERVATIONS=${LIMO_LIVE_OBSERVATIONS:-disabled}")
    fi
fi
echo "[$service] $name image=$tag" >&2
exec "${cli[@]}" --ansi never --env-file /dev/null -p "${LIMO_PROJECT:?}" -f "$root/compose.yaml" run --rm --no-deps -T --name "$name" "${sensor_options[@]}" "$service" "$@"
