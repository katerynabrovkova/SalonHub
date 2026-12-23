import datetime as dt
from decimal import Decimal
from typing import ClassVar

from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Cast, Concat, TruncMinute

from core import translation_completeness as completeness
from core.fields import PhotoField
from core.i18n import SUPPORTED_LANGUAGES, resolve_display_name
from core.models import DayOfWeek, TenantScopedModel, TimeStamped, max_length_per_language
from core.photo_kinds import PHOTO_SPECS, PhotoKind
from core.validators import (
    ISO_4217_PATTERN,
    SLOT_STEPS_MINUTES,
    iso_4217_validator,
    validate_slot_step,
    validate_timezone,
)
from tenants import contacts, look, phone_numbers

SALON_ABOUT_MAX_LENGTH = 2000
SALON_HOME_HEADLINE_MAX_LENGTH = 60
SALON_ADDRESS_MAX_LENGTH = 255
SALON_HOW_TO_FIND_US_MAX_LENGTH = 200

# The map location's ranges, in degrees: -90..90 and -180..180.
LATITUDE_LIMIT = Decimal("90")
LONGITUDE_LIMIT = Decimal("180")

# The Salon contact numbers, each E.164 or "" (tenants/phone_numbers.py).
CONTACT_NUMBER_FIELDS = ("phone", "whatsapp", "viber")

# The Salon contact account names and their patterns (tenants/contacts.py).
CONTACT_ACCOUNT_PATTERNS = {
    "telegram": contacts.TELEGRAM_PATTERN,
    "instagram": contacts.INSTAGRAM_PATTERN,
    "facebook": contacts.FACEBOOK_PATTERN,
}

# Limits for Salon.assistant_starters (docs/DECISIONS.md § AI assistant:
# backend, "Salon data for the assistant"). Enforced in Salon.clean(), not in
# the database.
ASSISTANT_STARTERS_MAX_ITEMS = 3
ASSISTANT_STARTER_MAX_LENGTH = 60

# Per-salon cap on active FAQItem rows (docs/DECISIONS.md § AI assistant:
# backend, "Salon data for the assistant"): get_faq sends the whole active
# list to the model.
FAQ_ITEMS_MAX_ACTIVE = 50


def _photo_hash_condition(photo_field: str) -> models.Q:
    """A source hash exactly when there is a photo, as hashlib's hexdigest()
    writes it (64 lowercase hex digits); "" without a photo."""
    hash_field = f"{photo_field}_source_sha256"
    return models.Q(**{photo_field: "", hash_field: ""}) | (
        ~models.Q(**{photo_field: ""}) & models.Q(**{f"{hash_field}__regex": r"^[0-9a-f]{64}$"})
    )


def _photo_path_condition(photo_field: str, kind: PhotoKind) -> models.Q:
    """A stored photo is exactly the pipeline's name in the salon's own
    folder for its kind: salons/<the row's own id>/<kind>/, then 32 lowercase
    hex digits and the kind's extension. Nothing else is allowed after the
    folder (no "..", no subfolder), and the slash after the id keeps salon 5
    out of salons/50/."""
    extension = PHOTO_SPECS[kind].extension
    return models.Q(**{photo_field: ""}) | models.Q(
        **{
            f"{photo_field}__regex": Concat(
                models.Value("^salons/"),
                Cast("id", models.CharField()),
                models.Value(f"/{kind}/[0-9a-f]{{32}}\\.{extension}$"),
                output_field=models.CharField(),
            )
        }
    )


# The look choice fields and their allowlists (tenants/look.py). Each field
# takes its `choices` from here, and every one gets the same DB check,
# `salon_<field>_valid`, built in Salon.Meta from this mapping. The allowlists
# are enumerated in the constraints, so adding a value changes them in a
# migration.
_LOOK_CHOICE_FIELDS: dict[str, tuple[str, ...]] = {
    "palette": look.PALETTES,
    "button_shape": look.BUTTON_SHAPES,
    "heading_font": look.HEADING_FONTS,
    "headline_placement": look.HEADLINE_PLACEMENTS,
    "empty_block_display": look.EMPTY_BLOCK_DISPLAYS,
    "specialist_wording": look.SPECIALIST_WORDINGS,
}


def _look_choices(field: str) -> list[tuple[str, str]]:
    """The field's allowlist as Django choices, in the allowlist's order (the
    admin dropdown order), each value labelled with itself."""
    return [(value, value) for value in _LOOK_CHOICE_FIELDS[field]]


def _look_constraints() -> list[models.CheckConstraint]:
    return [
        models.CheckConstraint(
            condition=models.Q(**{f"{field}__in": list(values)}),
            name=f"salon_{field}_valid",
        )
        for field, values in _LOOK_CHOICE_FIELDS.items()
    ]


def default_enabled_languages() -> list[str]:
    """Model default for Salon.enabled_languages, also referenced by migration
    0009: existing and new salons start with Ukrainian only
    (docs/DECISIONS.md § Localization (content)). Keep this function; the
    migration imports it by path."""
    return ["uk"]


def _enabled_languages_error(value: list[str]) -> str | None:
    """Return the first problem with an `enabled_languages` value, or None.
    Empty, unsupported codes and duplicates; the first two are also DB
    constraints, duplicates are checked only here."""
    if not value:
        return "At least one language must be enabled."
    for lang in value:
        if lang not in SUPPORTED_LANGUAGES:
            return f"Unsupported language code: {lang!r}"
    if len(set(value)) != len(value):
        return "Each language can be enabled only once."
    return None


def _assistant_starters_error(value: object) -> str | None:
    """Return the first problem with an `assistant_starters` value, or None.
    Shape: a list of at most ASSISTANT_STARTERS_MAX_ITEMS translation dicts,
    each key a supported language code, each value a string of at most
    ASSISTANT_STARTER_MAX_LENGTH characters."""
    if not isinstance(value, list):
        return "Starters must be a list."
    if len(value) > ASSISTANT_STARTERS_MAX_ITEMS:
        return f"At most {ASSISTANT_STARTERS_MAX_ITEMS} starters are allowed."
    for item in value:
        if not isinstance(item, dict):
            return "Each starter must be an object of language code to text."
        for lang, text in item.items():
            if lang not in SUPPORTED_LANGUAGES:
                return f"Unsupported language code: {lang!r}"
            if not isinstance(text, str):
                return "Each starter text must be a string."
            if len(text) > ASSISTANT_STARTER_MAX_LENGTH:
                return (
                    f"Each starter text must be at most {ASSISTANT_STARTER_MAX_LENGTH} characters."
                )
    return None


class Salon(TimeStamped):
    """
    The tenant root. Everything else in the platform scopes to one of these
    via a `salon` FK (docs/DECISIONS.md § Multi-tenancy). Not itself a
    TenantScopedModel — a Salon doesn't belong to a tenant, it is one.
    """

    # Translatable: {lang_code: string}, e.g. {"en": "Bella", "uk": "Белла"}.
    # Empty dict is the "no translations yet" state (docs/DECISIONS.md
    # § Localization (content), "Storage"). Not resolved here: readers
    # resolve it through core.i18n, with the main-language fallback
    # ("Fallback per field").
    name = models.JSONField(default=dict)
    slug = models.SlugField(unique=True)

    # Salon-profile free text, translatable: {lang_code: string}. New in
    # Stage 11.5; there was no bio/description field before. Optional — empty
    # dict when unset. Each populated language value is capped by the
    # salon_about_max_length_2000_per_language CheckConstraint below.
    about = models.JSONField(default=dict, blank=True)

    # Drives the Stage 3 tenant-resolution middleware's 404 for a deactivated
    # tenant (docs/DECISIONS.md § Multi-tenancy) — deliberately not a
    # delete, since Salon is the FK target for every tenant-owned row.
    is_active = models.BooleanField(default=True)

    # Local-time rendering input (docs/DECISIONS.md § Timezone). Default is
    # the demo tenant's own timezone, not a platform-wide assumption. The
    # validator runs on full_clean() (Django admin, the salon import); a
    # plain .create() bypasses it.
    timezone = models.CharField(
        max_length=63, default="Europe/Kyiv", validators=[validate_timezone]
    )

    # ISO 4217, e.g. "UAH". Deliberately no model-level default — a new
    # salon must specify its currency explicitly, never silently inherit
    # UAH (docs/DECISIONS.md § Currency). Stored on each appointment when it
    # is booked (Appointment.currency_at_booking), so a change here affects
    # only new bookings.
    currency = models.CharField(max_length=3, validators=[iso_4217_validator])

    # Destination for salon-directed operational alerts (first case: the
    # Stage 8 stuck-refund flag, turned into an email in Stage 9). NOT NULL
    # and no model default: a salon with no operational contact address is
    # not a usable tenant. NOT NULL alone still permits "" — non-emptiness
    # is enforced by the salon_contact_email_not_empty CheckConstraint
    # below, deliberately not a field-level validator (a validator is
    # bypassed by .create()/bulk_create/raw SQL; the DB constraint is not).
    # See docs/DECISIONS.md § Notifications ("Recipient").
    contact_email = models.EmailField(max_length=254)

    # Business rules — see docs/DECISIONS.md § Business rules for the "why"
    # behind every default below; all are salon-configurable.
    deposit_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=20)
    min_lead_time_hours = models.PositiveIntegerField(default=3)
    max_advance_days = models.PositiveIntegerField(default=60)
    slot_granularity_minutes = models.PositiveIntegerField(
        default=15, validators=[validate_slot_step]
    )

    # AI assistant switch (docs/DECISIONS.md § AI assistant: backend,
    # "Scope"). Off by default; the operator enables it per salon in admin.
    assistant_enabled = models.BooleanField(default=False)

    # Widget starter suggestions: a list of up to 3 translation dicts
    # ({lang_code: string} each). Empty list means no suggestions. Validated
    # in clean(), not by a CheckConstraint (docs/DECISIONS.md § AI assistant:
    # backend, "Salon data for the assistant").
    assistant_starters = models.JSONField(default=list, blank=True)

    # Customer-facing contacts (docs/DECISIONS.md § "Salon look", "Contact
    # fields on `Salon`"): read by the assistant (get_salon_info; all but
    # the coordinates),
    # by the email footer (phone and address) and by the public profile
    # endpoint (tenants/serializers.py; salon-info does not return them).
    # Unlike contact_email, which is alerts-only.
    # - The three numbers are E.164 or "": clean() normalises them through
    #   tenants/phone_numbers.py, the salon_<field>_format checks below
    #   enforce the shape.
    # - The three account names are stored exactly as given, never
    #   normalised: one pattern each in tenants/contacts.py, used by the field
    #   validator and the salon_<field>_format check. Their columns are wider
    #   than the limits on purpose: a varchar limit would refuse an over-long
    #   value before the named check.
    # - `address` and `how_to_find_us` are translatable {lang_code: string}
    #   dicts, {} when unset, under the completeness rule; each language's
    #   text is capped by the salon_address_max_length_255_per_language and
    #   salon_how_to_find_us_max_length_200_per_language checks below.
    # - `latitude` and `longitude` are the map location: 6 decimal places,
    #   both set or both empty, each within its range, all three as DB checks
    #   (the range also as a field validator, so the error lands on the
    #   field). The links are built by tenants/contacts.py, from the Decimal.
    phone = models.CharField(max_length=32, blank=True, default="")
    whatsapp = models.CharField(max_length=32, blank=True, default="")
    viber = models.CharField(max_length=32, blank=True, default="")
    telegram = models.CharField(
        max_length=64, blank=True, default="", validators=[contacts.telegram_validator]
    )
    instagram = models.CharField(
        max_length=64, blank=True, default="", validators=[contacts.instagram_validator]
    )
    facebook = models.CharField(
        max_length=64, blank=True, default="", validators=[contacts.facebook_validator]
    )
    address = models.JSONField(default=dict, blank=True)
    how_to_find_us = models.JSONField(default=dict, blank=True)
    latitude = models.DecimalField(
        max_digits=8,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-LATITUDE_LIMIT), MaxValueValidator(LATITUDE_LIMIT)],
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(-LONGITUDE_LIMIT), MaxValueValidator(LONGITUDE_LIMIT)],
    )

    # Site languages (docs/DECISIONS.md § Localization (content)): which of
    # the platform languages the salon's site shows, and its main language.
    # No `choices`, so adding a language doesn't alter these fields; codes are
    # checked against SUPPORTED_LANGUAGES in clean() and by the
    # salon_enabled_languages_supported constraint below.
    main_language = models.CharField(max_length=8, default="uk")
    enabled_languages = ArrayField(
        models.CharField(max_length=8), default=default_enabled_languages
    )

    # The cover and the logo (docs/DECISIONS.md § Salon onboarding, "Photo
    # storage and processing"): written only by the photo pipeline, "" when
    # there is none. The cover is required by the import but may be empty
    # here. Each keeps the SHA-256 of its source file ("" without a photo),
    # so a repeated import can skip an unchanged photo; the hash is a text
    # column with no length limit, its shape is a check constraint below.
    # Only the cover has a focus point (percent of the width and height):
    # the logo is shown whole.
    cover = PhotoField(kind=PhotoKind.COVER, blank=True, default="")
    cover_focus_x = models.SmallIntegerField(default=50)
    cover_focus_y = models.SmallIntegerField(default=50)
    cover_source_sha256 = models.TextField(blank=True, default="")
    logo = PhotoField(kind=PhotoKind.LOGO, blank=True, default="")
    logo_source_sha256 = models.TextField(blank=True, default="")

    # The salon's look (docs/DECISIONS.md § "Salon look"): choices, defaults
    # and DB checks from tenants/look.py. Palette, button shape and heading
    # font are also in the public salon-info read (the frontend proxy reads
    # them on every page view); the rest is page content.
    palette = models.CharField(
        max_length=32, choices=_look_choices("palette"), default=look.DEFAULT_PALETTE
    )
    button_shape = models.CharField(
        max_length=16, choices=_look_choices("button_shape"), default=look.DEFAULT_BUTTON_SHAPE
    )
    heading_font = models.CharField(
        max_length=32, choices=_look_choices("heading_font"), default=look.DEFAULT_HEADING_FONT
    )
    show_reviews = models.BooleanField(default=True)
    show_gallery = models.BooleanField(default=True)
    show_team = models.BooleanField(default=True)
    headline_placement = models.CharField(
        max_length=16,
        choices=_look_choices("headline_placement"),
        default=look.DEFAULT_HEADLINE_PLACEMENT,
    )
    empty_block_display = models.CharField(
        max_length=16,
        choices=_look_choices("empty_block_display"),
        default=look.DEFAULT_EMPTY_BLOCK_DISPLAY,
    )
    specialist_wording = models.CharField(
        max_length=16,
        choices=_look_choices("specialist_wording"),
        default=look.DEFAULT_SPECIALIST_WORDING,
    )

    # The home page headline, translatable: {lang_code: string}, {} when unset.
    # Salon content, so under the completeness rule like `about`; each
    # language's text is capped by the
    # salon_home_headline_max_length_60_per_language CheckConstraint below
    # (docs/DECISIONS.md § "Salon look").
    home_headline = models.JSONField(default=dict, blank=True)

    # The completeness check's field lists (core.translation_completeness).
    translatable_fields: ClassVar[tuple[str, ...]] = (
        "name",
        "about",
        "home_headline",
        "address",
        "how_to_find_us",
    )
    translatable_list_fields: ClassVar[tuple[str, ...]] = ("assistant_starters",)

    class Meta:
        # `name` is a JSON dict now, not a scalar — it can't be a meaningful
        # ORDER BY key (was `["name"]`).
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(currency__regex=ISO_4217_PATTERN),
                name="salon_currency_iso_4217",
            ),
            models.CheckConstraint(
                condition=models.Q(contact_email__gt=""),
                name="salon_contact_email_not_empty",
            ),
            models.CheckConstraint(
                condition=models.Q(slot_granularity_minutes__in=list(SLOT_STEPS_MINUTES)),
                name="salon_slot_granularity_minutes_valid",
            ),
            models.CheckConstraint(
                condition=max_length_per_language("about", SALON_ABOUT_MAX_LENGTH),
                name="salon_about_max_length_2000_per_language",
            ),
            models.CheckConstraint(
                condition=max_length_per_language("home_headline", SALON_HOME_HEADLINE_MAX_LENGTH),
                name="salon_home_headline_max_length_60_per_language",
            ),
            models.CheckConstraint(
                condition=max_length_per_language("address", SALON_ADDRESS_MAX_LENGTH),
                name="salon_address_max_length_255_per_language",
            ),
            models.CheckConstraint(
                condition=max_length_per_language(
                    "how_to_find_us", SALON_HOW_TO_FIND_US_MAX_LENGTH
                ),
                name="salon_how_to_find_us_max_length_200_per_language",
            ),
            models.CheckConstraint(
                condition=models.Q(latitude__gte=-LATITUDE_LIMIT, latitude__lte=LATITUDE_LIMIT),
                name="salon_latitude_range",
            ),
            models.CheckConstraint(
                condition=models.Q(longitude__gte=-LONGITUDE_LIMIT, longitude__lte=LONGITUDE_LIMIT),
                name="salon_longitude_range",
            ),
            models.CheckConstraint(
                condition=models.Q(latitude__isnull=True, longitude__isnull=True)
                | models.Q(latitude__isnull=False, longitude__isnull=False),
                name="salon_coordinates_both_or_neither",
                violation_error_message="Enter both latitude and longitude, or leave both empty.",
            ),
            # Language rules at the DB level; duplicates are checked only in
            # clean(). The supported list is a per-language constraint: adding
            # a language changes it in a migration.
            models.CheckConstraint(
                condition=models.Q(enabled_languages__len__gte=1),
                name="salon_enabled_languages_not_empty",
            ),
            models.CheckConstraint(
                condition=models.Q(enabled_languages__contained_by=list(SUPPORTED_LANGUAGES)),
                name="salon_enabled_languages_supported",
            ),
            models.CheckConstraint(
                condition=models.Q(enabled_languages__contains=[models.F("main_language")]),
                name="salon_main_language_enabled",
            ),
            # Photos: the cover focus point, each source hash together with
            # its photo, and each stored name in the salon's own folder
            # (the row's own id, see _photo_path_condition).
            models.CheckConstraint(
                condition=models.Q(cover_focus_x__gte=0, cover_focus_x__lte=100),
                name="salon_cover_focus_x_range",
            ),
            models.CheckConstraint(
                condition=models.Q(cover_focus_y__gte=0, cover_focus_y__lte=100),
                name="salon_cover_focus_y_range",
            ),
            models.CheckConstraint(
                condition=_photo_hash_condition("cover"),
                name="salon_cover_source_sha256_matches_cover",
            ),
            models.CheckConstraint(
                condition=_photo_hash_condition("logo"),
                name="salon_logo_source_sha256_matches_logo",
            ),
            models.CheckConstraint(
                condition=_photo_path_condition("cover", PhotoKind.COVER),
                name="salon_cover_path_own_salon",
            ),
            models.CheckConstraint(
                condition=_photo_path_condition("logo", PhotoKind.LOGO),
                name="salon_logo_path_own_salon",
            ),
            # Contact numbers: "" or the E.164 shape (validity is clean()'s).
            *(
                models.CheckConstraint(
                    condition=models.Q(**{field: ""})
                    | models.Q(**{f"{field}__regex": phone_numbers.E164_PATTERN}),
                    name=f"salon_{field}_format",
                )
                for field in CONTACT_NUMBER_FIELDS
            ),
            # Contact account names: "" or the field's pattern.
            *(
                models.CheckConstraint(
                    condition=models.Q(**{field: ""}) | models.Q(**{f"{field}__regex": pattern}),
                    name=f"salon_{field}_format",
                )
                for field, pattern in CONTACT_ACCOUNT_PATTERNS.items()
            ),
            # Look: each choice field only takes a value from its allowlist.
            *_look_constraints(),
            # The Salon admin's opening hours inline binds tenant_context(-1)
            # for a salon not saved yet (tenants/admin.py): no real salon may
            # ever hold that id, or a new salon would see its rows.
            models.CheckConstraint(
                condition=models.Q(id__gt=0),
                name="salon_id_positive",
            ),
        ]

    def __str__(self) -> str:
        # `name` is a {lang: str} dict. Operator display order: uk, ru, en,
        # then this salon's own main language, with an identifying fallback
        # so a fully-untranslated row is still findable in admin
        # (docs/DECISIONS.md § Localization (content), "Django admin
        # display").
        return resolve_display_name(
            self.name, f"Salon #{self.pk}", salon_main_language=lambda: self.main_language
        )

    def clean(self) -> None:
        # Run by full_clean() (the admin form); the only writer of
        # assistant_starters is the operator, so there is no DB check.
        super().clean()
        errors: dict[str, str] = {}
        starters_error = _assistant_starters_error(self.assistant_starters)
        if starters_error is not None:
            errors["assistant_starters"] = starters_error
        # The main language is checked only against a valid enabled list, so
        # one bad list doesn't also report the main language.
        languages_error = _enabled_languages_error(self.enabled_languages)
        if languages_error is not None:
            errors["enabled_languages"] = languages_error
        elif self.main_language not in self.enabled_languages:
            errors["main_language"] = "The main language must be one of the enabled languages."
        # Contact numbers: stored as E.164, an invalid one refused on its field.
        for field in CONTACT_NUMBER_FIELDS:
            value = getattr(self, field)
            if not value:
                continue
            try:
                setattr(self, field, phone_numbers.normalise_e164(value))
            except phone_numbers.PhoneNumberError as exc:
                errors[field] = str(exc)
        languages_valid = not ({"enabled_languages", "main_language"} & errors.keys())
        # The completeness rule (docs/DECISIONS.md § Localization (content)):
        # this salon's own fields, then every row of the salon, on every
        # validation, so enabling a language and every later save are both
        # checked. Against invalid languages only the shape is checked; a
        # malformed starter keeps only its own error above.
        own_errors = completeness.object_errors(
            self,
            main_language=self.main_language if languages_valid else None,
            enabled_languages=self.enabled_languages if languages_valid else None,
        )
        all_errors: dict[str, str | list[str]] = {**own_errors, **errors}
        if languages_valid:
            row_errors = completeness.salon_row_errors(self)
            if row_errors:
                all_errors["enabled_languages"] = row_errors
        if all_errors:
            raise ValidationError(all_errors)


class FAQItem(TenantScopedModel, TimeStamped):
    """
    One salon FAQ question and its answer, read by the AI assistant's get_faq
    tool (docs/DECISIONS.md § AI assistant: backend, "Salon data for the
    assistant"). One
    language, English, not translatable: the assistant translates the answer
    (docs/DECISIONS.md § Localization (content)). Inactive items stay in admin
    and are left out of get_faq. Nothing references a FAQItem, so a
    hard delete is fine.
    """

    question = models.CharField(max_length=200)
    answer = models.CharField(max_length=1000)
    ordering = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta(TenantScopedModel.Meta):
        abstract = False
        ordering = ["ordering", "id"]

    def __str__(self) -> str:
        return self.question or f"FAQItem #{self.pk}"

    def clean(self) -> None:
        # Counted through unscoped_objects with an explicit salon filter, not
        # the tenant-bound default manager. Not race-proof: the only writer
        # is the operator in admin, so a concurrent save is accepted.
        super().clean()
        if not self.is_active:
            return
        other_active = FAQItem.unscoped_objects.filter(salon_id=self.salon_id, is_active=True)
        if self.pk is not None:
            other_active = other_active.exclude(pk=self.pk)
        if other_active.count() >= FAQ_ITEMS_MAX_ACTIVE:
            raise ValidationError(
                f"A salon can have at most {FAQ_ITEMS_MAX_ACTIVE} active FAQ items. "
                "Deactivate another item first."
            )


# Also shown by the Salon admin inline's own duplicate check (tenants/admin.py).
OPENING_HOURS_DUPLICATE_WEEKDAY_MESSAGE = "This salon already has opening hours for this weekday."


def validate_whole_minutes(value: dt.time) -> None:
    """Opening hours are whole minutes: seconds and microseconds 0 (no
    5-minute rule; docs/DECISIONS.md § Scheduling)."""
    if value.second or value.microsecond:
        raise ValidationError("Enter a time in whole minutes, without seconds.")


class OpeningHours(TenantScopedModel, TimeStamped):
    """
    The salon's weekly opening hours, content only (docs/DECISIONS.md §
    Scheduling, "Salon opening hours are content only"): one interval per
    weekday, a missing weekday means closed, no overnight hours.
    Availability never reads it; it comes from specialist working hours.
    Edited as an inline on the Salon admin.

    The weekday range and whole minutes are field validators too, so
    full_clean puts their errors on the field; the order and uniqueness
    checks carry readable messages for the admin form.
    """

    weekday = models.SmallIntegerField(choices=DayOfWeek.choices)
    opens = models.TimeField(validators=[validate_whole_minutes])
    closes = models.TimeField(validators=[validate_whole_minutes])

    class Meta(TenantScopedModel.Meta):
        abstract = False
        verbose_name_plural = "opening hours"
        constraints = [
            *TenantScopedModel.Meta.constraints,
            models.UniqueConstraint(
                fields=["salon", "weekday"],
                name="openinghours_salon_weekday_uniq",
                violation_error_message=OPENING_HOURS_DUPLICATE_WEEKDAY_MESSAGE,
            ),
            models.CheckConstraint(
                condition=models.Q(opens__lt=models.F("closes")),
                name="openinghours_opens_before_closes",
                violation_error_message="Closing time must be later than opening time.",
            ),
            models.CheckConstraint(
                condition=models.Q(weekday__gte=DayOfWeek.MONDAY, weekday__lte=DayOfWeek.SUNDAY),
                name="openinghours_weekday_0_to_6",
            ),
            # Each time equals itself truncated to the minute: no seconds and
            # no microseconds. Not `__second=0`: Django's Postgres EXTRACT
            # truncates to the second first, so a microsecond would pass.
            models.CheckConstraint(
                condition=models.Q(opens=TruncMinute("opens")),
                name="openinghours_opens_whole_minutes",
            ),
            models.CheckConstraint(
                condition=models.Q(closes=TruncMinute("closes")),
                name="openinghours_closes_whole_minutes",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_weekday_display()} {self.opens:%H:%M}-{self.closes:%H:%M}"
