#!/bin/sh
set -eu
for s in order inventory payment; do
 docker compose exec -T "$s" python manage.py shell -c 'from shared.outbox import Outbox;print(Outbox.objects.update(sent=None))'
done
docker compose exec -T product python manage.py shell -c 'from core.repository import items;print(items.update_many({},{"$set":{"pending":True}}).matched_count)'
