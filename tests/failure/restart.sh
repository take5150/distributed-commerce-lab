#!/bin/sh
set -eu
docker compose stop payment
trap 'docker compose start payment' EXIT
docker compose exec -T gateway python -c "$(cat tests/integration/order.py)
test_order()" &
job=$!
sleep 5
docker compose restart order
docker compose start payment
trap - EXIT
wait "$job"
