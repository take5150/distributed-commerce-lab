from django.db import models
from shared.outbox import Outbox, Receipt  # noqa: F401


class Payment(models.Model):
    payment_method = models.CharField(max_length=16, default="card")
    id = models.CharField(primary_key=True, max_length=64)
    amount = models.BigIntegerField()
    state = models.CharField(max_length=20)
    scenario = models.CharField(max_length=20)
