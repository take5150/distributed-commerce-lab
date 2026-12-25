from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [
        migrations.AddField("address", "recipient", models.CharField(max_length=80, blank=True, default="")),
        migrations.AddField("address", "postal_code", models.CharField(max_length=8, blank=True, default="")),
    ]
