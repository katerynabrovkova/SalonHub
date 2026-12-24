"""
Block F, sub-step F10b: reactivating a specialist in Django admin
(docs/DECISIONS.md § Scheduling, "Salon opening hours are content only").

The rule "working hours lie inside the salon's opening hours" ignores inactive
specialists, so the salon's day can be shortened around their hours. It
therefore applies when a specialist becomes active again, and only then: other
changes are not blocked by hours that were already outside.

The rule itself, the import and the two admins of hours:
tests/test_hours_inside_opening_hours.py.
"""

import datetime as dt
import json
from typing import Any

import pytest

from core.tenancy import tenant_context
from specialists.models import Specialist
from tenants.models import OpeningHours, Salon
from tests.admin_forms import change_url, form_post_data, rendered_form
from tests.conftest import make_working_hours

pytestmark = pytest.mark.django_db

MONDAY, TUESDAY, WEDNESDAY = 0, 1, 2
# In every message of the rule, and in no other text of the admin.
RULE_TEXT = "but the salon is"


@pytest.fixture
def operator(client, superuser):
    client.force_login(superuser)
    return client


def _specialist(salon: Salon, name: str, *, is_active: bool) -> Specialist:
    with tenant_context(salon.id):
        return Specialist.objects.create(salon=salon, name={"en": name}, is_active=is_active)


def _work(specialist: Specialist, weekday: int, start: str, end: str) -> None:
    make_working_hours(
        salon=specialist.salon,
        specialist=specialist,
        day_of_week=weekday,
        start_time=dt.time.fromisoformat(start),
        end_time=dt.time.fromisoformat(end),
    )


def _open(salon: Salon, weekday: int, opens: str, closes: str) -> None:
    OpeningHours.unscoped_objects.create(
        salon=salon,
        weekday=weekday,
        opens=dt.time.fromisoformat(opens),
        closes=dt.time.fromisoformat(closes),
    )


def _save(client: Any, specialist: Specialist, *, active: bool, name: str = "Jane") -> Any:
    """The specialist's page, with the box "is active" ticked or not."""
    data = form_post_data(rendered_form(client, change_url(specialist)))
    data.pop("is_active", None)
    data["name"] = json.dumps({"en": name}) if name else "{"
    if active:
        data["is_active"] = "on"
    return client.post(change_url(specialist), data)


def _form_errors(response: Any) -> dict[str, list[str]]:
    """{} when the page was saved."""
    if response.status_code == 302:
        return {}
    assert response.status_code == 200
    errors = response.context["adminform"].form.errors
    return {field: list(messages) for field, messages in errors.items()}


def _stored(specialist: Specialist) -> tuple[str, bool]:
    row = Specialist.unscoped_objects.get(pk=specialist.pk)
    return row.name["en"], row.is_active


def test_reactivation_is_refused_while_hours_are_outside(operator, salon, other_salon):
    """Names only this specialist's days, with this salon's hours; saves nothing."""
    _open(salon, MONDAY, "10:00", "18:00")
    _open(salon, WEDNESDAY, "10:00", "18:00")
    for weekday in (MONDAY, TUESDAY, WEDNESDAY):
        _open(other_salon, weekday, "00:00", "23:59")
    colleague = _specialist(salon, "Mary", is_active=True)
    _work(colleague, MONDAY, "08:00", "18:00")
    jane = _specialist(salon, "Jane", is_active=False)
    _work(jane, TUESDAY, "10:00", "18:00")
    _work(jane, MONDAY, "14:00", "18:00")
    _work(jane, MONDAY, "09:00", "13:00")
    _work(jane, WEDNESDAY, "10:00", "18:00")

    response = _save(operator, jane, active=True)

    assert _form_errors(response) == {
        "is_active": [
            "Jane works 09:00-13:00, 14:00-18:00 on Monday, but the salon is open 10:00-18:00.",
            "Jane works 10:00-18:00 on Tuesday, but the salon is closed.",
        ]
    }
    assert _stored(jane) == ("Jane", False)


def test_reactivation_works_when_the_hours_fit(operator, salon, other_salon):
    """A colleague's hours and another salon's opening hours do not matter."""
    _open(salon, MONDAY, "10:00", "18:00")
    _open(other_salon, MONDAY, "12:00", "13:00")
    _work(_specialist(salon, "Mary", is_active=True), MONDAY, "08:00", "18:00")
    jane = _specialist(salon, "Jane", is_active=False)
    _work(jane, MONDAY, "10:00", "18:00")

    assert _form_errors(_save(operator, jane, active=True)) == {}
    assert _stored(jane) == ("Jane", True)


def test_reactivation_works_when_the_salon_has_no_opening_hours(operator, salon, other_salon):
    _open(other_salon, MONDAY, "12:00", "13:00")
    jane = _specialist(salon, "Jane", is_active=False)
    _work(jane, MONDAY, "08:00", "20:00")

    assert _form_errors(_save(operator, jane, active=True)) == {}
    assert _stored(jane) == ("Jane", True)


@pytest.mark.parametrize(
    ("before", "after"),
    [(True, True), (True, False), (False, False)],
    ids=["stays_active", "deactivated", "stays_inactive"],
)
def test_other_changes_are_not_blocked_by_hours_outside(operator, salon, before, after):
    _open(salon, MONDAY, "10:00", "18:00")
    jane = _specialist(salon, "Jane", is_active=before)
    _work(jane, MONDAY, "08:00", "20:00")

    assert _form_errors(_save(operator, jane, active=after, name="Jane Smith")) == {}
    assert _stored(jane) == ("Jane Smith", after)


def test_a_new_specialist_can_be_added_as_active(operator, salon):
    """Nobody has hours before the first save."""
    _open(salon, MONDAY, "10:00", "18:00")
    url = "/admin/specialists/specialist/add/"
    data = form_post_data(rendered_form(operator, url))
    data |= {"salon": str(salon.pk), "name": json.dumps({"en": "Jane"}), "is_active": "on"}

    assert _form_errors(operator.post(url, data)) == {}
    assert Specialist.unscoped_objects.get(salon=salon).is_active is True


def test_another_mistake_is_reported_alone(operator, salon):
    _open(salon, MONDAY, "10:00", "18:00")
    jane = _specialist(salon, "Jane", is_active=False)
    _work(jane, MONDAY, "08:00", "20:00")

    wrong_name = _save(operator, jane, active=True, name="")

    assert set(_form_errors(wrong_name)) == {"name"}
    assert RULE_TEXT not in wrong_name.content.decode()
    # The check itself is there.
    assert set(_form_errors(_save(operator, jane, active=True))) == {"is_active"}
