import os
from django.contrib.auth.models import User


def start():
    if not User.objects.filter(username="labadmin").exists():
        User.objects.create_user("labadmin", password=os.environ["ADMIN_PASSWORD"], is_staff=True)
