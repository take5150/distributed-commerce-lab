from django.db import models
from django.conf import settings


class Address(models.Model):
    recipient = models.CharField(max_length=80, blank=True, default="")
    postal_code = models.CharField(max_length=8, blank=True, default="")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    address = models.CharField(max_length=300)
