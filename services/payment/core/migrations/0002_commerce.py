from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [
        migrations.AddField("payment", "payment_method", models.CharField(max_length=16, default="card")),
    ]
