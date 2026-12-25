from django.db import models
import uuid


class Order(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    owner = models.CharField(max_length=64)
    key = models.CharField(max_length=100)
    items = models.JSONField()
    total = models.BigIntegerField()
    address = models.CharField(max_length=300)
    state = models.CharField(max_length=30, default="CREATED")
    mode = models.CharField(max_length=24)
    scenario = models.CharField(max_length=24)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)
    trace = models.JSONField(default=dict)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["owner", "key"], name="once_per_customer")]


from shared.outbox import Outbox, Receipt  # noqa: E402,F401
