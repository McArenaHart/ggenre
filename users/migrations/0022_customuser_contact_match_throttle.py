from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0021_customuser_phone_discoverable_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="customuser",
            name="contact_match_window_started_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="customuser",
            name="contact_match_attempts",
            field=models.PositiveSmallIntegerField(default=0),
        ),
    ]
