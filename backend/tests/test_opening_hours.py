"""
Stage 19 block D, sub-step D5: the salon's opening hours (docs/DECISIONS.md
§ Scheduling, "Salon opening hours are content only").

- `tenants.OpeningHours`, tenant-scoped (`salon` from TenantScopedModel),
  with `weekday` (0 = Monday to 6), `opens` and `closes`. One interval per
  weekday; a missing weekday means closed. Content only: availability does
  not read it.
- DB checks, each refused .create() asserting its name:
  `openinghours_salon_weekday_uniq` (one row per salon and weekday),
  `openinghours_opens_before_closes`, `openinghours_weekday_0_to_6`,
  `openinghours_opens_whole_minutes` and `openinghours_closes_whole_minutes`
  (seconds and microseconds 0). The refused values are ones the columns can
  hold (a smallint weekday, a time with microseconds), so the named check
  fires.
- full_clean: the weekday range and whole-minutes errors land on the field;
  opens >= closes and a duplicate weekday give a readable message, not
  "Constraint ... is violated".
- The Salon admin change page has an inline for the opening hours.
- Isolation: salon A's admin page and A's queryset show only A's hours.

The model is reached through `tenants.models` inside each test, so before it
exists each test fails on its own instead of the module failing to import.

Not here: the profile key (tests/test_salon_profile_contact_keys.py), the
assistant (tests/test_ai_assistant_salon_hours_role.py), import helpers
(block F), the seed.
"""

import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from core.tenancy import tenant_context
from tenants import models as tenant_models
from tests.admin_forms import change_url, form_post_data, rendered_form

pytestmark = pytest.mark.django_db

OPENS_BEFORE_CLOSES_MESSAGE = "Closing time must be later than opening time."
DUPLICATE_WEEKDAY_MESSAGE = "This salon already has opening hours for this weekday."

NINE = dt.time(9, 0)
SIX_PM = dt.time(18, 0)


def _model():
    return tenant_models.OpeningHours


def _hours(salon, weekday: int, opens: dt.time = NINE, closes: dt.time = SIX_PM):
    return _model().unscoped_objects.create(
        salon=salon, weekday=weekday, opens=opens, closes=closes
    )


def _refused_by(constraint: str, salon, **fields) -> None:
    values = {"weekday": 0, "opens": NINE, "closes": SIX_PM, **fields}
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            _model().unscoped_objects.create(salon=salon, **values)
    assert constraint in str(exc_info.value)


# --- the database checks ----------------------------------------------------------


def test_db_stores_the_first_and_last_weekday(salon):
    # The range ends, and a day from 00:00 to 23:59: whole minutes, opens
    # before closes. Weekdays 1-5 have no row: closed.
    _hours(salon, 0, dt.time(0, 0), dt.time(23, 59))
    _hours(salon, 6, dt.time(10, 0), dt.time(15, 30))

    assert _stored(salon) == [
        (0, dt.time(0, 0), dt.time(23, 59)),
        (6, dt.time(10, 0), dt.time(15, 30)),
    ]


def test_db_check_allows_one_row_per_salon_and_weekday(salon, other_salon):
    _hours(salon, 0)

    _refused_by("openinghours_salon_weekday_uniq", salon, weekday=0)
    # Another salon's Monday is its own row.
    _hours(other_salon, 0)


@pytest.mark.parametrize(
    "closes", [NINE, dt.time(8, 59)], ids=["closes-equal-to-opens", "closes-before-opens"]
)
def test_db_check_refuses_opens_not_before_closes(salon, closes):
    _refused_by("openinghours_opens_before_closes", salon, opens=NINE, closes=closes)


@pytest.mark.parametrize("weekday", [-1, 7])
def test_db_check_refuses_a_weekday_outside_0_to_6(salon, weekday):
    _refused_by("openinghours_weekday_0_to_6", salon, weekday=weekday)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("opens", dt.time(9, 0, 30)),
        ("opens", dt.time(9, 0, 0, 1)),
        ("closes", dt.time(18, 0, 30)),
        ("closes", dt.time(18, 0, 0, 1)),
    ],
    ids=["opens-seconds", "opens-microseconds", "closes-seconds", "closes-microseconds"],
)
def test_db_check_refuses_a_time_that_is_not_whole_minutes(salon, field, value):
    _refused_by(f"openinghours_{field}_whole_minutes", salon, **{field: value})


# --- full_clean -------------------------------------------------------------------


def _violation_messages(exc_info) -> list[str]:
    return [message for messages in exc_info.value.message_dict.values() for message in messages]


@pytest.mark.parametrize("weekday", [-1, 7])
def test_full_clean_puts_the_weekday_range_error_on_the_field(salon, weekday):
    hours = _model()(salon=salon, weekday=weekday, opens=NINE, closes=SIX_PM)

    with tenant_context(salon.id), pytest.raises(ValidationError) as exc_info:
        hours.full_clean()

    assert set(exc_info.value.message_dict) == {"weekday"}
    assert not any("is violated" in message for message in _violation_messages(exc_info))


@pytest.mark.parametrize(
    ("field", "value"),
    [("opens", dt.time(9, 0, 30)), ("closes", dt.time(18, 0, 0, 1))],
    ids=["opens-seconds", "closes-microseconds"],
)
def test_full_clean_puts_the_whole_minutes_error_on_the_field(salon, field, value):
    hours = _model()(salon=salon, weekday=0, **{"opens": NINE, "closes": SIX_PM, field: value})

    with tenant_context(salon.id), pytest.raises(ValidationError) as exc_info:
        hours.full_clean()

    assert set(exc_info.value.message_dict) == {field}
    assert not any("is violated" in message for message in _violation_messages(exc_info))


def test_full_clean_refuses_opens_not_before_closes_with_a_readable_message(salon):
    hours = _model()(salon=salon, weekday=0, opens=NINE, closes=NINE)

    with tenant_context(salon.id), pytest.raises(ValidationError) as exc_info:
        hours.full_clean()

    assert exc_info.value.message_dict == {"__all__": [OPENS_BEFORE_CLOSES_MESSAGE]}


def test_full_clean_refuses_a_duplicate_weekday_with_a_readable_message(salon):
    _hours(salon, 0)
    duplicate = _model()(salon=salon, weekday=0, opens=dt.time(10, 0), closes=dt.time(12, 0))

    with tenant_context(salon.id), pytest.raises(ValidationError) as exc_info:
        duplicate.full_clean()

    assert exc_info.value.message_dict == {"__all__": [DUPLICATE_WEEKDAY_MESSAGE]}


# --- the Salon admin inline -------------------------------------------------------


def _opening_hours_formset(response):
    for inline in response.context["inline_admin_formsets"]:
        if inline.formset.model is _model():
            return inline.formset
    raise AssertionError("the Salon change page has no opening hours inline")


def _post_data(client, salon, rows: list[dict[str, str]]):
    """The change form as rendered (the Salon fields, every inline's
    management form and rendered rows), then the opening hours inline's new
    rows after its existing ones."""
    response = client.get(change_url(salon))
    assert response.status_code == 200
    data = form_post_data(response.context["adminform"].form)
    for inline in response.context["inline_admin_formsets"]:
        formset = inline.formset
        management = formset.management_form
        for name in management.fields:
            data[management.add_prefix(name)] = management[name].value()
        for form in formset.initial_forms:
            for name, value in form_post_data(form).items():
                if name != "_save":
                    data[form.add_prefix(name)] = value

    formset = _opening_hours_formset(response)
    first = formset.initial_form_count()
    for index, row in enumerate(rows, start=first):
        for name, value in row.items():
            data[f"{formset.prefix}-{index}-{name}"] = value
    data[f"{formset.prefix}-TOTAL_FORMS"] = str(first + len(rows))
    return data


def _stored(salon) -> list[tuple[int, dt.time, dt.time]]:
    return list(
        _model()
        .unscoped_objects.filter(salon=salon)
        .order_by("weekday")
        .values_list("weekday", "opens", "closes")
    )


def test_salon_admin_saves_two_days(client, superuser, salon):
    client.force_login(superuser)
    rows = [
        {"weekday": "0", "opens": "09:00", "closes": "18:00"},
        {"weekday": "5", "opens": "10:00", "closes": "15:00"},
    ]

    response = client.post(change_url(salon), _post_data(client, salon, rows))

    assert response.status_code == 302
    assert _stored(salon) == [
        (0, dt.time(9, 0), dt.time(18, 0)),
        (5, dt.time(10, 0), dt.time(15, 0)),
    ]


def test_salon_admin_refuses_a_duplicate_weekday_and_saves_nothing(client, superuser, salon):
    client.force_login(superuser)
    _hours(salon, 0)
    salon.refresh_from_db()
    updated_at = salon.updated_at
    rows = [{"weekday": "0", "opens": "10:00", "closes": "12:00"}]

    response = client.post(change_url(salon), _post_data(client, salon, rows))

    assert response.status_code == 200
    assert DUPLICATE_WEEKDAY_MESSAGE in response.content.decode()
    assert _stored(salon) == [(0, NINE, SIX_PM)]
    salon.refresh_from_db()
    assert salon.updated_at == updated_at


def test_salon_admin_refuses_two_new_rows_for_the_same_weekday_and_saves_nothing(
    client, superuser, salon
):
    # Caught by Django's own formset check, whose text is not ours to pin.
    client.force_login(superuser)
    updated_at = salon.updated_at
    rows = [
        {"weekday": "0", "opens": "09:00", "closes": "18:00"},
        {"weekday": "0", "opens": "10:00", "closes": "12:00"},
    ]

    response = client.post(change_url(salon), _post_data(client, salon, rows))

    assert response.status_code == 200
    errors = list(_opening_hours_formset(response).non_form_errors())
    assert errors, "the inline reports no formset error"
    assert not any("ManagementForm" in error for error in errors)
    assert _stored(salon) == []
    salon.refresh_from_db()
    assert salon.updated_at == updated_at


def test_salon_admin_saves_a_new_closing_time_for_an_existing_day(client, superuser, salon):
    # The duplicate check must not count the row being edited.
    client.force_login(superuser)
    _hours(salon, 0)
    data = _post_data(client, salon, [])
    prefix = _opening_hours_formset(client.get(change_url(salon))).prefix
    data[f"{prefix}-0-closes"] = "19:00"

    response = client.post(change_url(salon), data)

    assert response.status_code == 302
    assert _stored(salon) == [(0, NINE, dt.time(19, 0))]


def test_salon_admin_adds_a_day_another_salon_already_has(client, superuser, salon, other_salon):
    # The duplicate check must look only at this salon's rows.
    client.force_login(superuser)
    _hours(other_salon, 0)
    rows = [{"weekday": "0", "opens": "10:00", "closes": "12:00"}]

    response = client.post(change_url(salon), _post_data(client, salon, rows))

    assert response.status_code == 302
    assert _stored(salon) == [(0, dt.time(10, 0), dt.time(12, 0))]
    assert _stored(other_salon) == [(0, NINE, SIX_PM)]


def test_salon_admin_post_with_another_salons_row_id_leaves_that_row_alone(
    client, superuser, salon, other_salon
):
    # A crafted POST: salon A's existing row carries salon B's row id. The
    # id field only accepts A's rows, so the row is refused as an invalid
    # choice (200) and nothing of B's is changed, moved or deleted.
    client.force_login(superuser)
    _hours(salon, 0)
    theirs = _hours(other_salon, 3)
    data = _post_data(client, salon, [])
    prefix = _opening_hours_formset(client.get(change_url(salon))).prefix
    data[f"{prefix}-0-id"] = str(theirs.pk)
    data[f"{prefix}-0-closes"] = "19:00"

    response = client.post(change_url(salon), data)

    assert response.status_code == 200
    assert _model().unscoped_objects.filter(pk=theirs.pk, salon=other_salon).exists()
    assert _stored(other_salon) == [(3, NINE, SIX_PM)]
    assert _stored(salon) == [(0, NINE, SIX_PM)]


def test_salon_admin_refuses_another_salons_row_id_with_an_error_on_id(
    client, superuser, salon, other_salon
):
    # B's id on A's row, moved to a weekday A does not have: only the id
    # field's own queryset (A's rows) can refuse it.
    client.force_login(superuser)
    _hours(salon, 0)
    theirs = _hours(other_salon, 5)
    data = _post_data(client, salon, [])
    prefix = _opening_hours_formset(client.get(change_url(salon))).prefix
    data[f"{prefix}-0-id"] = str(theirs.pk)
    data[f"{prefix}-0-weekday"] = "3"

    response = client.post(change_url(salon), data)

    assert response.status_code == 200
    id_errors = [
        error
        for form in _opening_hours_formset(response).forms
        for error in form.errors.get("id", [])
    ]
    assert any("Select a valid choice" in error for error in id_errors)
    assert _stored(other_salon) == [(5, NINE, SIX_PM)]
    assert _stored(salon) == [(0, NINE, SIX_PM)]


def test_salon_admin_delete_with_another_salons_row_id_leaves_that_row_alone(
    client, superuser, salon, other_salon
):
    # B's id on A's row, ticked for deletion. Django drops a deleted row's
    # errors and skips a row it can't find among A's rows, so the save goes
    # through (302) and deletes nothing.
    client.force_login(superuser)
    _hours(salon, 0)
    theirs = _hours(other_salon, 5)
    data = _post_data(client, salon, [])
    prefix = _opening_hours_formset(client.get(change_url(salon))).prefix
    data[f"{prefix}-0-id"] = str(theirs.pk)
    data[f"{prefix}-0-DELETE"] = "on"

    response = client.post(change_url(salon), data)

    assert response.status_code == 302
    assert _model().unscoped_objects.filter(pk=theirs.pk, salon=other_salon).exists()
    assert _stored(other_salon) == [(5, NINE, SIX_PM)]


ADD_URL = "/admin/tenants/salon/add/"


def _add_post_data(client, rows: list[dict[str, str]]):
    """The Salon add form as rendered (with the inline's management form),
    a new salon's required fields, then the opening hours rows."""
    data = form_post_data(rendered_form(client, ADD_URL))
    data.update(
        {
            "name": '{"en": "New Salon"}',
            "slug": "new-salon",
            "timezone": "Europe/Kyiv",
            "currency": "UAH",
            "contact_email": "owner@new-salon.example",
            "main_language": "en",
            "enabled_languages": "en",
        }
    )
    prefix = "tenants_openinghours_set"
    for index, row in enumerate(rows):
        for name, value in row.items():
            data[f"{prefix}-{index}-{name}"] = value
    data[f"{prefix}-TOTAL_FORMS"] = str(len(rows))
    return data


def test_salon_admin_adds_a_new_salon_with_two_days(client, superuser):
    client.force_login(superuser)
    rows = [
        {"weekday": "0", "opens": "09:00", "closes": "18:00"},
        {"weekday": "5", "opens": "10:00", "closes": "15:00"},
    ]

    response = client.post(ADD_URL, _add_post_data(client, rows))

    assert response.status_code == 302
    new_salon = tenant_models.Salon.objects.get(slug="new-salon")
    assert _stored(new_salon) == [
        (0, dt.time(9, 0), dt.time(18, 0)),
        (5, dt.time(10, 0), dt.time(15, 0)),
    ]


def test_salon_admin_refuses_a_new_salon_with_a_duplicate_weekday(client, superuser):
    client.force_login(superuser)
    rows = [
        {"weekday": "0", "opens": "09:00", "closes": "18:00"},
        {"weekday": "0", "opens": "10:00", "closes": "15:00"},
    ]

    response = client.post(ADD_URL, _add_post_data(client, rows))

    assert response.status_code == 200
    errors = list(_opening_hours_formset(response).non_form_errors())
    assert errors, "the inline reports no formset error"
    assert not any("ManagementForm" in error for error in errors)
    assert not tenant_models.Salon.objects.filter(slug="new-salon").exists()


def test_db_check_refuses_a_salon_with_the_sentinel_id():
    # The inline binds tenant_context(-1) for an unsaved salon; a real salon
    # holding that id would hand its rows to every new salon on the add page.
    with pytest.raises(IntegrityError) as exc_info:
        with transaction.atomic():
            tenant_models.Salon.objects.create(
                id=-1,
                name={"en": "Sentinel Salon"},
                slug="sentinel-salon",
                currency="UAH",
                contact_email="owner@sentinel-salon.example",
                main_language="en",
                enabled_languages=["en"],
            )
    assert "salon_id_positive" in str(exc_info.value)


def test_salon_admin_refuses_opens_not_before_closes_and_saves_nothing(client, superuser, salon):
    client.force_login(superuser)
    updated_at = salon.updated_at
    rows = [{"weekday": "0", "opens": "18:00", "closes": "09:00"}]

    response = client.post(change_url(salon), _post_data(client, salon, rows))

    assert response.status_code == 200
    assert OPENS_BEFORE_CLOSES_MESSAGE in response.content.decode()
    assert _stored(salon) == []
    salon.refresh_from_db()
    assert salon.updated_at == updated_at


# --- tenant isolation -------------------------------------------------------------


def test_salon_admin_page_shows_only_its_own_salons_hours(client, superuser, salon, other_salon):
    client.force_login(superuser)
    own = {_hours(salon, 0).pk, _hours(salon, 1).pk}
    _hours(other_salon, 0)
    _hours(other_salon, 2)

    response = client.get(change_url(salon))

    assert response.status_code == 200
    formset = _opening_hours_formset(response)
    assert {form.instance.pk for form in formset.initial_forms} == own


def test_queryset_under_a_tenant_context_shows_only_that_salons_hours(salon, other_salon):
    own = {_hours(salon, 0).pk, _hours(salon, 1).pk}
    _hours(other_salon, 0)

    with tenant_context(salon.id):
        assert set(_model().objects.values_list("pk", flat=True)) == own


def test_direct_lookup_of_another_salons_row_finds_nothing(salon, other_salon):
    _hours(salon, 0)
    theirs = _hours(other_salon, 0)

    with tenant_context(salon.id):
        assert not _model().objects.filter(pk=theirs.pk).exists()
        with pytest.raises(_model().DoesNotExist):
            _model().objects.get(pk=theirs.pk)
