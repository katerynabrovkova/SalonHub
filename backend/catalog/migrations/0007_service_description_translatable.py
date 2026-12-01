# Hand-written (Stage 18 sub-step 5, approved 01.12.2026; docs/DECISIONS.md §
# Localization (content), "Translatable"). Service.description goes from
# CharField(600, null) to a translatable JSONField: existing text moves to
# {"uk": text}, NULL and "" become {}.
#
# Not an AlterField: Postgres would run `USING description::jsonb`, which
# fails on plain text. Instead the old column is renamed, the JSON column
# added, the text copied in Python (psycopg encodes each dict as JSON, so
# quotes, backslashes, newlines and any Unicode survive as they are), and the
# old column dropped. Postgres runs the whole migration in one transaction.
#
# Reversible only while nothing would be lost: the reverse copies the `uk`
# text back and refuses if any row has text in another language, since a
# CharField holds one language.
#
# Service.objects in the historical model is Django's plain manager
# (TenantScopedManager does not set use_in_migrations), so this runs over
# every salon with no tenant context, like notifications/0005.

import django.db.models.fields.json
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value != "" else None


def move_text_to_uk(apps, schema_editor):
    Service = apps.get_model("catalog", "Service")
    services = list(Service.objects.only("pk", "description_text").order_by("pk"))
    for service in services:
        text = _text(service.description_text)
        service.description = {} if text is None else {"uk": text}
    Service.objects.bulk_update(services, ["description"])


def restore_uk_text(apps, schema_editor):
    Service = apps.get_model("catalog", "Service")
    services = list(Service.objects.only("pk", "description").order_by("pk"))
    blocking = [
        service.pk
        for service in services
        if not isinstance(service.description, dict)
        or any(
            _text(text) is not None for lang, text in service.description.items() if lang != "uk"
        )
    ]
    if blocking:
        raise RuntimeError(
            "Cannot reverse catalog 0007: these services have a description in a "
            f"language other than uk, which a single-language column would lose: {blocking}"
        )
    for service in services:
        service.description_text = _text(service.description.get("uk"))
    Service.objects.bulk_update(services, ["description_text"])


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0006_name_uniq_ka_ru"),
        ("tenants", "0010_salon_ka_ru_constraints"),
    ]

    operations = [
        migrations.RenameField(
            model_name="service",
            old_name="description",
            new_name="description_text",
        ),
        migrations.AddField(
            model_name="service",
            name="description",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.RunPython(move_text_to_uk, reverse_code=restore_uk_text),
        migrations.RemoveField(
            model_name="service",
            name="description_text",
        ),
        migrations.AddConstraint(
            model_name="service",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    django.db.models.lookups.LessThanOrEqual(
                        django.db.models.functions.text.Length(
                            django.db.models.fields.json.KeyTextTransform("en", "description")
                        ),
                        models.Value(600),
                    ),
                    django.db.models.lookups.LessThanOrEqual(
                        django.db.models.functions.text.Length(
                            django.db.models.fields.json.KeyTextTransform("uk", "description")
                        ),
                        models.Value(600),
                    ),
                    django.db.models.lookups.LessThanOrEqual(
                        django.db.models.functions.text.Length(
                            django.db.models.fields.json.KeyTextTransform("ka", "description")
                        ),
                        models.Value(600),
                    ),
                    django.db.models.lookups.LessThanOrEqual(
                        django.db.models.functions.text.Length(
                            django.db.models.fields.json.KeyTextTransform("ru", "description")
                        ),
                        models.Value(600),
                    ),
                ),
                name="service_description_max_length_600_per_language",
            ),
        ),
    ]
