from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0003_order_trace")]
    operations = [
        migrations.AddField("order", "recipient", models.CharField(max_length=80, blank=True, default="")),
        migrations.AddField("order", "postal_code", models.CharField(max_length=8, blank=True, default="")),
        migrations.AddField("order", "shipping_method", models.CharField(max_length=16, default="standard")),
        migrations.AddField("order", "shipping_fee", models.PositiveIntegerField(default=0)),
        migrations.AddField("order", "payment_method", models.CharField(max_length=16, default="card")),
    ]
