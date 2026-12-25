from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0002_outbox_receipt")]
    operations = [
        migrations.AddField("stock", "low_stock_threshold", models.PositiveIntegerField(default=5)),
    ]
