from django.db import models


class Stock(models.Model):
    low_stock_threshold = models.PositiveIntegerField(default=5)
    id = models.CharField(primary_key=True, max_length=64)
    available = models.PositiveIntegerField()
    version = models.PositiveIntegerField(default=1)


class Reservation(models.Model):
    id = models.CharField(primary_key=True, max_length=64)
    items = models.JSONField()
    state = models.CharField(max_length=24, default="NEW")


from shared.outbox import Outbox, Receipt  # noqa: E402,F401
