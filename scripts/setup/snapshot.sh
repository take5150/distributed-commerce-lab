#!/bin/bash
set -eu
umask 077
dir=results/localstack
mkdir -p "$dir"
for name in product shipping; do
  file="$dir/$name.json"
  if [ "$1" = export ]; then
    docker compose exec -T "$name" python -c "$(cat scripts/setup/snapshot.py)" export > "$file.tmp"
    mv "$file.tmp" "$file"
  elif [ -s "$file" ]; then
    docker compose exec -T "$name" python -c "$(cat scripts/setup/snapshot.py)" import < "$file"
  fi
done
