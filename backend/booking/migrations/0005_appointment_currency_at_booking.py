import django.core.validators
from django.db import migrations, models


def refuse_while_appointments_exist(apps, schema_editor):
    """No backfill (docs/DECISIONS.md § Currency): the currency an existing
    appointment was booked in is not known, so this migration refuses to run
    instead of guessing it. The AddField below has no one-off default for the
    same reason: the database then rejects an appointment created after this
    check as well."""
    Appointment = apps.get_model("booking", "Appointment")
    count = Appointment.objects.count()
    if count:
        salon_ids = (
            Appointment.objects.order_by("salon_id").values_list("salon_id", flat=True).distinct()
        )
        raise RuntimeError(
            f"Appointment.currency_at_booking cannot be added: {count} appointment(s) still exist, "
            f"in the salons with these ids: {', '.join(str(pk) for pk in salon_ids)}. This "
            "migration never guesses a currency. Delete these appointments with the previous "
            "version of the code (for the demo salon: reset_bella_demo --yes), because this "
            "version cannot read them before the migration has run. Then run the migration again."
        )


class Migration(migrations.Migration):
    dependencies = [
        ("booking", "0004_appointment_source"),
    ]

    operations = [
        migrations.RunPython(
            refuse_while_appointments_exist, reverse_code=migrations.RunPython.noop
        ),
        migrations.AddField(
            model_name="appointment",
            name="currency_at_booking",
            field=models.CharField(
                max_length=3,
                validators=[django.core.validators.RegexValidator("^[A-Z]{3}$")],
            ),
        ),
        migrations.AddConstraint(
            model_name="appointment",
            constraint=models.CheckConstraint(
                condition=models.Q(("currency_at_booking__regex", "^[A-Z]{3}$")),
                name="appointment_currency_iso_4217",
            ),
        ),
    ]
