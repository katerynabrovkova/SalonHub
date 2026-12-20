# Hand-written (Stage 19 block D, sub-step D3, approved 20.12.2026;
# docs/DECISIONS.md § "Salon look", "Contacts and specialists on the site";
# § Localization (content), "Translatable"). Salon.address goes from
# CharField(255) to a translatable JSONField: existing text moves to
# {<the salon's main_language>: text}, "" becomes {}. Salon.how_to_find_us is
# added, translatable too.
#
# Not an AlterField: Postgres would run `USING address::jsonb`, which fails
# on plain text. As in catalog 0007, the old column is renamed, the JSON
# column added, the text copied in Python (psycopg encodes each dict as JSON,
# so quotes, backslashes, newlines and any Unicode survive as they are), and
# the old column dropped. Unlike catalog 0007, the text goes into each
# salon's own main language, not always uk. Postgres runs the whole migration
# in one transaction.
#
# Reversible only while no address would be lost: the reverse copies the
# main-language text back and refuses, listing the salon ids, if any salon
# has address text in another language (a CharField holds one language), an
# address that is not a dict, or a main-language value that is not text.

import django.db.models.fields.json
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value != "" else None


def move_address_to_main_language(apps, schema_editor):
    Salon = apps.get_model("tenants", "Salon")
    salons = list(Salon.objects.only("pk", "main_language", "address_text").order_by("pk"))
    for salon in salons:
        text = _text(salon.address_text)
        salon.address = {} if text is None else {salon.main_language: text}
    Salon.objects.bulk_update(salons, ["address"])


def _reversible(salon) -> bool:
    """True when the address is a dict whose only content is main-language
    text: every other language empty, and the main-language value text or
    empty (a non-text value would otherwise become "" without notice)."""
    if not isinstance(salon.address, dict):
        return False
    for lang, value in salon.address.items():
        if lang == salon.main_language:
            if value not in (None, "") and not isinstance(value, str):
                return False
        elif _text(value) is not None:
            return False
    return True


def restore_main_language_address(apps, schema_editor):
    Salon = apps.get_model("tenants", "Salon")
    salons = list(Salon.objects.only("pk", "main_language", "address").order_by("pk"))
    blocking = [salon.pk for salon in salons if not _reversible(salon)]
    if blocking:
        raise RuntimeError(
            "Cannot reverse tenants 0017: these salons have an address that a "
            "single-language text column would lose (text in a language other than "
            f"their main language, or a value that is not text): {blocking}"
        )
    for salon in salons:
        salon.address_text = _text(salon.address.get(salon.main_language)) or ""
    Salon.objects.bulk_update(salons, ["address_text"])


def _max_length_per_language(field: str, max_length: int) -> models.Q:
    return models.Q(
        *(
            django.db.models.lookups.LessThanOrEqual(
                django.db.models.functions.text.Length(
                    django.db.models.fields.json.KeyTextTransform(lang, field)
                ),
                models.Value(max_length),
            )
            for lang in ("en", "uk", "ka", "ru")
        )
    )


class Migration(migrations.Migration):
    dependencies = [
        ("tenants", "0016_salon_contact_accounts"),
    ]

    operations = [
        migrations.RenameField(
            model_name="salon",
            old_name="address",
            new_name="address_text",
        ),
        migrations.AddField(
            model_name="salon",
            name="address",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name="salon",
            name="how_to_find_us",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.RunPython(
            move_address_to_main_language, reverse_code=restore_main_language_address
        ),
        migrations.RemoveField(
            model_name="salon",
            name="address_text",
        ),
        migrations.AddConstraint(
            model_name="salon",
            constraint=models.CheckConstraint(
                condition=_max_length_per_language("address", 255),
                name="salon_address_max_length_255_per_language",
            ),
        ),
        migrations.AddConstraint(
            model_name="salon",
            constraint=models.CheckConstraint(
                condition=_max_length_per_language("how_to_find_us", 200),
                name="salon_how_to_find_us_max_length_200_per_language",
            ),
        ),
    ]
