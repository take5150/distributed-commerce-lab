#!/bin/sh
set -eu

probe() {
    docker compose exec -T gateway python - "$@" < tests/failure/order_progress.py
}

if [ -z "$(docker compose ps -q --status running payment)" ]; then
    echo "起動中の payment が必要です" >&2
    exit 1
fi
trap 'docker compose start payment' EXIT
docker compose stop payment
order_id=$(probe place)
probe stalled "$order_id"
restart_time=$(date +%s)
docker compose restart order
probe stalled "$order_id" "$restart_time"
docker compose start payment
probe recovered "$order_id"
trap - EXIT
