from django.db import models
from shared.outbox import Outbox, Receipt  # noqa: F401


class Payment(models.Model):
    id = models.CharField(primary_key=True, max_length=64)
    amount = models.BigIntegerField()
    state = models.CharField(max_length=20)
    scenario = models.CharField(max_length=20)
