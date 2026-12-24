"""
Block F, sub-step F10b: a specialist's working hours must lie inside the
salon's opening hours (docs/DECISIONS.md § Scheduling, "Salon opening hours are
content only"). One rule, `specialists.hours`, behind the salon import, the
admin of working hours and the admin of the salon.

First the rule itself, then the same cases through all three places, then what
each place adds. The error texts are written out here, not read from the code.
Booking does not use the rule: tests/test_scheduling_period_fits_hours.py.

The rule is imported inside the tests, so before it exists each test fails on
its own.
"""

import datetime as dt
from typing import Any

import pytest
from openpyxl.utils import get_column_letter

from core.tenancy import tenant_context
from specialists.models import Specialist, WorkingHours
from tenants.models import OpeningHours, Salon
from tenants.salon_import.salon_sheet import SalonSheet
from tenants.salon_import.tables import TABLE_CODES, SalonTables, parse_tables
from tenants.salon_import.workbook import WorkbookCell, WorkbookContents
from tests.admin_forms import change_url, form_post_data, rendered_form
from tests.conftest import make_working_hours

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONDAY, TUESDAY, WEDNESDAY, SUNDAY = 0, 1, 2, 6

ADD_HOURS_URL = "/admin/specialists/workinghours/add/"
INLINE = "tenants_openinghours_set"
# In every message of the rule, and in no other text of the admin.
RULE_TEXT = "but the salon is"

type Hours = tuple[str, str]


def _time(text: str) -> dt.time:
    return dt.time.fromisoformat(text)


# === The rule ================================================================


def _interval(hours: Hours) -> Any:
    from specialists.hours import Interval

    return Interval(_time(hours[0]), _time(hours[1]))


def _fits(working: list[Hours], opening: Hours | None) -> bool:
    from specialists.hours import fits_opening_hours

    return fits_opening_hours(
        [_interval(part) for part in working], None if opening is None else _interval(opening)
    )


# Working hours of one day, the salon's hours that day (None: closed), whether they fit.
CASES = [
    pytest.param([("11:00", "17:00")], ("10:00", "18:00"), True, id="inside"),
    pytest.param([("10:00", "18:00")], ("10:00", "18:00"), True, id="equal_edges"),
    pytest.param([("09:59", "18:00")], ("10:00", "18:00"), False, id="minute_early"),
    pytest.param([("10:00", "18:01")], ("10:00", "18:00"), False, id="minute_late"),
    pytest.param([("09:00", "19:00")], ("10:00", "18:00"), False, id="around"),
    pytest.param([("18:00", "19:00")], ("10:00", "18:00"), False, id="starts_at_closing"),
    pytest.param([("09:00", "10:00")], ("10:00", "18:00"), False, id="ends_at_opening"),
    pytest.param([("10:00", "13:00"), ("14:00", "18:00")], ("10:00", "18:00"), True, id="break"),
    pytest.param(
        [("10:00", "13:00"), ("14:00", "19:00")], ("10:00", "18:00"), False, id="second_part_late"
    ),
    pytest.param(
        [("09:00", "13:00"), ("14:00", "18:00")], ("10:00", "18:00"), False, id="first_part_early"
    ),
    pytest.param([("10:00", "18:00")], None, False, id="closed"),
    pytest.param([("00:00", "23:59")], ("00:00", "23:59"), True, id="until_2359"),
    pytest.param([("20:00", "23:59")], ("10:00", "23:58"), False, id="2359_after_2358"),
]


@pytest.mark.parametrize(("working", "opening", "expected"), CASES)
def test_rule(working, opening, expected):
    assert _fits(working, opening) is expected


@pytest.mark.parametrize("opening", [("10:00", "18:00"), None], ids=["open", "closed"])
def test_day_off_always_fits(opening):
    assert _fits([], opening) is True


def test_touching_intervals_are_judged_one_by_one():
    """The import refuses them, but saved rows may touch."""
    touching = [("10:00", "13:00"), ("13:00", "18:00")]

    assert _fits(touching, ("10:00", "18:00")) is True
    assert _fits(touching, ("10:00", "17:00")) is False


def test_seconds_count():
    assert _fits([("10:00", "18:00:30")], ("10:00", "18:00")) is False


@pytest.mark.parametrize(
    ("working", "opening", "message"),
    [
        pytest.param(
            [("09:00", "13:00"), ("14:00", "18:00")],
            ("10:00", "18:00"),
            "Jane works 09:00-13:00, 14:00-18:00 on Tuesday, but the salon is open 10:00-18:00.",
            id="open",
        ),
        pytest.param(
            [("09:00", "18:00")],
            None,
            "Jane works 09:00-18:00 on Tuesday, but the salon is closed.",
            id="closed",
        ),
        # Without the seconds it would name two equal closing times.
        pytest.param(
            [("10:00", "18:00:30")],
            ("10:00", "18:00"),
            "Jane works 10:00-18:00:30 on Tuesday, but the salon is open 10:00-18:00.",
            id="seconds",
        ),
    ],
)
def test_message_shows_both_sets_of_hours(working, opening, message):
    from specialists.hours import outside_opening_hours_message

    text = outside_opening_hours_message(
        "Jane",
        TUESDAY,
        [_interval(part) for part in working],
        None if opening is None else _interval(opening),
    )

    assert text == message


# === Helpers: the admin ======================================================


def _specialist(salon: Salon, name: str, *, is_active: bool = True) -> Specialist:
    with tenant_context(salon.id):
        return Specialist.objects.create(salon=salon, name={"en": name}, is_active=is_active)


def _work(specialist: Specialist, weekday: int, *parts: Hours) -> WorkingHours:
    """Saved without any check; returns the last row."""
    for start, end in parts:
        row = make_working_hours(
            salon=specialist.salon,
            specialist=specialist,
            day_of_week=weekday,
            start_time=_time(start),
            end_time=_time(end),
        )
    return row


def _open(salon: Salon, week: dict[int, Hours]) -> None:
    for weekday, (opens, closes) in week.items():
        OpeningHours.unscoped_objects.create(
            salon=salon, weekday=weekday, opens=_time(opens), closes=_time(closes)
        )


def _saved_opening(salon: Salon) -> dict[int, Hours]:
    rows = OpeningHours.unscoped_objects.filter(salon=salon)
    return {row.weekday: (f"{row.opens:%H:%M}", f"{row.closes:%H:%M}") for row in rows}


def _saved_work(specialist: Specialist) -> list[tuple[int, str, str]]:
    rows = WorkingHours.unscoped_objects.filter(specialist=specialist).order_by("pk")
    return [(row.day_of_week, f"{row.start_time:%H:%M}", f"{row.end_time:%H:%M}") for row in rows]


def _errors(response: Any) -> list[str]:
    """The errors at the top of the form; [] when it was saved."""
    if response.status_code == 302:
        return []
    assert response.status_code == 200
    return list(response.context["adminform"].form.non_field_errors())


def _opening_errors(response: Any) -> list[str]:
    """The errors above the opening hours; [] when the page was saved."""
    if response.status_code == 302:
        return []
    assert response.status_code == 200
    (inline,) = response.context["inline_admin_formsets"]
    return list(inline.formset.non_form_errors())


def _add_work(client: Any, specialist: Specialist, weekday: int, hours: Hours) -> Any:
    data = {
        "salon": str(specialist.salon_id),
        "specialist": str(specialist.pk),
        "day_of_week": str(weekday),
        "start_time": hours[0],
        "end_time": hours[1],
        "_save": "Save",
    }
    return client.post(ADD_HOURS_URL, data)


def _change_work(client: Any, row: WorkingHours, **changes: str) -> Any:
    data = form_post_data(rendered_form(client, change_url(row)))
    return client.post(change_url(row), data | changes)


def _salon_data(
    client: Any,
    salon: Salon,
    change: dict[int, dict[str, str]] | None = None,
    delete: tuple[int, ...] = (),
    add: dict[int, Hours] | None = None,
) -> dict[str, Any]:
    """The salon's page as rendered, with these edits of its opening hours."""
    response = client.get(change_url(salon))
    data = form_post_data(rendered_form(client, change_url(salon)))
    (inline,) = response.context["inline_admin_formsets"]
    prefixes = {form.instance.weekday: form.prefix for form in inline.formset.initial_forms}
    for weekday, values in (change or {}).items():
        for name, value in values.items():
            data[f"{prefixes[weekday]}-{name}"] = value
    for weekday in delete:
        data[f"{prefixes[weekday]}-DELETE"] = "on"
    total = len(prefixes)
    for weekday, (opens, closes) in (add or {}).items():
        row = {"weekday": str(weekday), "opens": opens, "closes": closes}
        data |= {f"{INLINE}-{total}-{name}": value for name, value in row.items()}
        total += 1
    return data | {f"{INLINE}-TOTAL_FORMS": str(total)}


def _save_salon(client: Any, salon: Salon, **edits: Any) -> Any:
    return client.post(change_url(salon), _salon_data(client, salon, **edits))


@pytest.fixture
def operator(client, superuser):
    client.force_login(superuser)
    return client


# === Helpers: the import =====================================================

# A cell the reader has already refused.
REFUSED = object()
WEEK: dict[str, object] = dict.fromkeys(DAYS, "10:00-18:00")


def _sheet(sheet: str, rows: list[dict[str, object]]) -> Any:
    """What the reader returns, data from row 3 on."""
    lines = []
    for number, row in enumerate(rows, start=3):
        codes = [code.code for code in TABLE_CODES[sheet]]
        assert set(row) <= set(codes)
        lines.append(
            {
                code: WorkbookCell(
                    None if row.get(code) is REFUSED else row.get(code),  # type: ignore[arg-type]
                    number,
                    get_column_letter(position),
                    row.get(code) is REFUSED,
                )
                for position, code in enumerate(codes, start=1)
            }
        )
    return tuple(lines)


def _import(
    opening: dict[str, object] | list[tuple[object, object]] | None,
    *lines: dict[str, object],
    active: tuple[object, ...] = (None, None),
) -> SalonTables:
    """
    A workbook with the specialists anna and maria. ``opening`` is the
    OpeningHours sheet (None: no such sheet), ``lines`` are the rows of
    WorkingHours, by default the salon's usual week.
    """
    team = ("anna", "maria")
    rows = opening.items() if isinstance(opening, dict) else opening
    given = [WEEK | {"specialist": key} | line for key, line in zip(team, lines, strict=False)]
    given += [WEEK | {"specialist": key} for key in team[len(lines) :]]
    given += [WEEK | line for line in lines[len(team) :]]
    sheets = {
        "Categories": [{"key": "nails", "name_en": "Nails"}],
        "Services": [
            {
                "key": "manicure",
                "category": "nails",
                "name_en": "Manicure",
                "duration_minutes": "60",
                "price": "50",
                "specialists": "anna, maria",
                "active": "no",
            }
        ],
        "Specialists": [
            {"key": key, "name_en": key, "role_en": "Stylist", "active": value}
            for key, value in zip(team, active, strict=True)
        ],
        "WorkingHours": given,
    }
    if rows is not None:
        opening_rows = [{"weekday": day, "hours": hours} for day, hours in rows]
        sheets = {"OpeningHours": opening_rows} | sheets  # type: ignore[assignment]
    contents = WorkbookContents(
        {name: _sheet(name, found) for name, found in sheets.items()},  # type: ignore[arg-type]
        (),
    )
    return parse_tables(contents, SalonSheet({"enabled_languages": ["en"]}, {}, ()))


def _found(tables: SalonTables) -> list[tuple[str | None, str, int | None, str | None]]:
    return [(error.code, error.sheet, error.row, error.column) for error in tables.errors]  # type: ignore[misc]


def _cell(parts: list[Hours]) -> str:
    return ", ".join(f"{start}-{end}" for start, end in parts)


# === One rule in all three places ============================================


@pytest.mark.django_db
@pytest.mark.parametrize(("working", "opening", "expected"), CASES)
def test_import_and_both_admins_agree_with_the_rule(operator, salon, working, opening, expected):
    # Sunday stays open: without any opening hours the admin skips the rule.
    week = {SUNDAY: ("10:00", "18:00")}
    jane, mary = _specialist(salon, "Jane"), _specialist(salon, "Mary")

    # The salon's opening hours change around hours that are already saved.
    _open(salon, week | {MONDAY: ("00:00", "23:59")})
    _work(jane, MONDAY, *working)
    if opening is None:
        response = _save_salon(operator, salon, delete=(MONDAY,))
    else:
        change = {MONDAY: {"opens": opening[0], "closes": opening[1]}}
        response = _save_salon(operator, salon, change=change)
    assert (response.status_code == 302) is expected

    # Working hours are entered while those opening hours are saved.
    OpeningHours.unscoped_objects.filter(salon=salon).delete()
    _open(salon, week if opening is None else week | {MONDAY: opening})
    responses = [_add_work(operator, mary, MONDAY, part) for part in working]
    assert all(response.status_code == 302 for response in responses) is expected

    # Both are in the workbook.
    typed = "off" if opening is None else _cell([opening])
    tables = _import(WEEK | {"monday": typed}, {"monday": _cell(working)}, {"monday": "off"})
    assert (tables.errors == ()) is expected


# === The import ==============================================================


def test_import_names_the_cell_and_shows_both_sets_of_hours():
    """One error per day, however many intervals are outside; the day has no value."""
    tables = _import(
        WEEK | {"wednesday": "off"},
        {"wednesday": "off"},
        {"tuesday": "9:00-13:00, 14:00-19:00", "wednesday": "10:00-18:00"},
    )

    advice = " Correct this cell or the OpeningHours sheet."
    assert [error.message for error in tables.errors] == [
        "The specialist works 09:00-13:00, 14:00-19:00 on Tuesday, "
        "but the salon is open 10:00-18:00." + advice,
        "The specialist works 10:00-18:00 on Wednesday, but the salon is closed." + advice,
    ]
    assert _found(tables) == [
        ("outside_opening_hours", "WorkingHours", 4, "C"),
        ("outside_opening_hours", "WorkingHours", 4, "D"),
    ]
    anna, maria = tables.working_hours
    assert set(anna.days) == set(range(7))
    assert set(maria.days) == {0, 3, 4, 5, 6}


def _with_monday(hours: object) -> dict[str, object]:
    return WEEK | {"monday": hours}


@pytest.mark.parametrize(
    ("opening", "expected"),
    [
        pytest.param(
            _with_monday("10-18"), [("invalid_hours", "OpeningHours", 3, "B")], id="spelling"
        ),
        pytest.param(_with_monday(None), [("required", "OpeningHours", 3, "B")], id="empty"),
        pytest.param(_with_monday(REFUSED), [], id="refused_by_the_reader"),
        pytest.param(
            _with_monday("18:00-10:00"),
            [("reversed_hours", "OpeningHours", 3, "B")],
            id="reversed",
        ),
        # The salon has one interval per day, so its break is a mistake.
        pytest.param(
            _with_monday("10:00-13:00, 14:00-18:00"),
            [("several_intervals", "OpeningHours", 3, "B")],
            id="break",
        ),
        pytest.param(
            [("mon", "12:00-13:00"), *list(WEEK.items())[1:]],
            [("not_allowed", "OpeningHours", 3, "A")],
            id="unknown_weekday",
        ),
        pytest.param(
            list(WEEK.items())[1:],
            [("missing_weekday", "OpeningHours", None, None)],
            id="no_line",
        ),
        # Which of the two lines is right is not known.
        pytest.param(
            [("monday", "12:00-13:00"), *WEEK.items()],
            [("duplicate_weekday", "OpeningHours", 4, "A")],
            id="two_lines",
        ),
    ],
)
def test_import_reports_a_mistake_in_the_opening_hours_once(opening, expected):
    """Not again for every specialist; the other days are still compared."""
    tables = _import(
        opening, {"monday": "9:00-19:00"}, {"monday": "8:00-20:00", "sunday": "9:00-18:00"}
    )

    assert _found(tables) == [
        *expected,
        ("outside_opening_hours", "WorkingHours", 4, "H"),
    ]


def test_import_without_the_opening_hours_sheet_compares_nothing():
    """The reader has reported the missing sheet."""
    assert _import(None, {"monday": "0:00-23:59"}).errors == ()


def test_import_does_not_compare_a_working_day_with_an_error():
    tables = _import(
        _with_monday("off"),
        {"monday": "10:00-13:00, 13:00-18:00"},
        {"monday": "18-10"},
    )

    assert _found(tables) == [
        ("touching_hours", "WorkingHours", 3, "B"),
        ("invalid_hours", "WorkingHours", 4, "B"),
    ]


def test_import_compares_active_specialists_only():
    """Nor one whose "active" cell has an error, or whose line is not certain."""
    outside: dict[str, object] = {"monday": "9:00-19:00"}

    inactive = _import(WEEK, outside, outside, active=("no", "yes"))
    unknown = _import(WEEK, outside, active=("maybe", "yes"))
    nobody = _import(WEEK, outside | {"specialist": "ana"})
    twice = _import(WEEK, outside, {}, {"specialist": "anna"})

    assert _found(inactive) == [("outside_opening_hours", "WorkingHours", 4, "B")]
    assert _found(unknown) == [("not_allowed", "Specialists", 3, "Q")]
    assert _found(nobody) == [("unknown_key", "WorkingHours", 3, "A")]
    assert _found(twice) == [("duplicate_specialist", "WorkingHours", 5, "A")]


def test_import_of_a_salon_that_is_closed_all_week_refuses_every_working_day():
    tables = _import(dict.fromkeys(DAYS, "off"), {}, dict.fromkeys(DAYS, "off"))

    assert _found(tables) == [
        ("outside_opening_hours", "WorkingHours", 3, column) for column in "BCDEFGH"
    ]


# === The admin of working hours ==============================================


@pytest.mark.django_db
def test_hours_admin_refuses_new_hours_outside_and_saves_nothing(operator, salon):
    _open(salon, {MONDAY: ("10:00", "18:00")})
    jane = _specialist(salon, "Jane")

    monday = _add_work(operator, jane, MONDAY, ("09:00", "18:00"))
    tuesday = _add_work(operator, jane, TUESDAY, ("10:00", "18:00"))

    assert _errors(monday) == [
        "Jane works 09:00-18:00 on Monday, but the salon is open 10:00-18:00."
    ]
    assert _errors(tuesday) == ["Jane works 10:00-18:00 on Tuesday, but the salon is closed."]
    assert _saved_work(jane) == []


@pytest.mark.django_db
def test_hours_admin_judges_a_changed_row_by_its_new_values(operator, salon):
    _open(salon, {MONDAY: ("10:00", "18:00"), WEDNESDAY: ("12:00", "20:00")})
    jane = _specialist(salon, "Jane")
    row = _work(jane, MONDAY, ("10:00", "18:00"))

    late = _change_work(operator, row, end_time="19:00")
    closed = _change_work(operator, row, day_of_week=str(TUESDAY))
    refused = _saved_work(jane)
    moved = _change_work(
        operator, row, day_of_week=str(WEDNESDAY), start_time="12:00", end_time="20:00"
    )

    assert _errors(late) == ["Jane works 10:00-19:00 on Monday, but the salon is open 10:00-18:00."]
    assert _errors(closed) == ["Jane works 10:00-18:00 on Tuesday, but the salon is closed."]
    assert refused == [(MONDAY, "10:00", "18:00")]
    assert moved.status_code == 302
    assert _saved_work(jane) == [(WEDNESDAY, "12:00", "20:00")]


@pytest.mark.django_db
def test_hours_admin_with_hours_that_are_already_outside(operator, salon):
    """Saving them unchanged is allowed; any change must bring them inside."""
    _open(salon, {MONDAY: ("10:00", "18:00")})
    jane = _specialist(salon, "Jane")
    row = _work(jane, MONDAY, ("08:00", "18:00"))

    unchanged = _change_work(operator, row)
    closer = _change_work(operator, row, start_time="09:00")
    inside = _change_work(operator, row, start_time="10:00")

    assert unchanged.status_code == 302
    assert _errors(closer) == [
        "Jane works 09:00-18:00 on Monday, but the salon is open 10:00-18:00."
    ]
    assert inside.status_code == 302


@pytest.mark.django_db
def test_hours_admin_skips_inactive_specialists(operator, salon):
    """The chosen specialist counts, not the one the row belonged to."""
    _open(salon, {MONDAY: ("10:00", "18:00")})
    former, jane = _specialist(salon, "Mary", is_active=False), _specialist(salon, "Jane")

    added = _add_work(operator, former, MONDAY, ("09:00", "18:00"))
    row = WorkingHours.unscoped_objects.get(specialist=former)
    handed_over = _change_work(operator, row, specialist=str(jane.pk))

    assert added.status_code == 302
    assert _errors(handed_over) == [
        "Jane works 09:00-18:00 on Monday, but the salon is open 10:00-18:00."
    ]


@pytest.mark.django_db
def test_hours_admin_reads_only_the_same_salons_opening_hours(operator, salon, other_salon):
    """Without any of its own the rule is skipped, whatever another salon has."""
    _open(other_salon, {MONDAY: ("12:00", "13:00")})
    jane = _specialist(salon, "Jane")

    without_hours = _add_work(operator, jane, MONDAY, ("09:00", "20:00"))
    _open(salon, {MONDAY: ("10:00", "18:00")})
    OpeningHours.unscoped_objects.filter(salon=other_salon).update(
        opens=_time("00:00"), closes=_time("23:59")
    )
    with_hours = _add_work(operator, jane, MONDAY, ("08:00", "18:00"))

    assert without_hours.status_code == 302
    assert _errors(with_hours) == [
        "Jane works 08:00-18:00 on Monday, but the salon is open 10:00-18:00."
    ]


@pytest.mark.django_db
def test_hours_admin_reports_another_mistake_alone(operator, salon, other_salon):
    """Another salon's specialist, an end before the start, no day."""
    _open(salon, {MONDAY: ("10:00", "18:00")})
    jane, stranger = _specialist(salon, "Jane"), _specialist(other_salon, "Stranger")
    _add_work(operator, jane, MONDAY, ("10:00", "18:00"))

    row = WorkingHours.unscoped_objects.get(specialist=jane)
    foreign = _change_work(operator, row, specialist=str(stranger.pk), start_time="09:00")
    reversed_times = _change_work(operator, row, start_time="19:00", end_time="09:00")
    no_day = _change_work(operator, row, day_of_week="", start_time="09:00")

    for response in (foreign, reversed_times, no_day):
        assert response.status_code == 200
        assert response.context["adminform"].form.errors
        assert RULE_TEXT not in response.content.decode()
    # The check itself is there.
    assert RULE_TEXT in _change_work(operator, row, start_time="09:00").content.decode()


# === The admin of the salon ==================================================


@pytest.mark.django_db
def test_salon_admin_names_the_specialists_and_days_and_saves_nothing(operator, salon):
    """Deleted, moved and shortened days in one form; specialists in their usual order."""
    _open(salon, dict.fromkeys(range(5), ("09:00", "20:00")))
    jane, mary, ann = (_specialist(salon, name) for name in ("Jane", "Mary", "Ann"))
    for weekday in range(5):
        _work(jane, weekday, ("14:00", "20:00"), ("09:00", "13:00"))
        _work(ann, weekday, ("12:00", "15:00"))
    _work(mary, MONDAY, ("09:00", "12:00"), ("12:00", "18:00"))

    data = _salon_data(
        operator,
        salon,
        change={MONDAY: {"opens": "10:00"}, TUESDAY: {"weekday": str(SUNDAY)}},
        delete=(WEDNESDAY,),
    )
    response = operator.post(change_url(salon), data | {"phone": "+995555123456"})

    assert _opening_errors(response) == [
        "Jane works 09:00-13:00, 14:00-20:00 on Monday, but the salon is open 10:00-20:00.",
        "Jane works 09:00-13:00, 14:00-20:00 on Tuesday, but the salon is closed.",
        "Jane works 09:00-13:00, 14:00-20:00 on Wednesday, but the salon is closed.",
        "Mary works 09:00-12:00, 12:00-18:00 on Monday, but the salon is open 10:00-20:00.",
        "Ann works 12:00-15:00 on Tuesday, but the salon is closed.",
        "Ann works 12:00-15:00 on Wednesday, but the salon is closed.",
    ]
    assert _saved_opening(salon) == dict.fromkeys(range(5), ("09:00", "20:00"))
    salon.refresh_from_db()
    assert salon.phone == ""


@pytest.mark.django_db
def test_salon_admin_first_opening_hours_must_cover_the_whole_week(operator, salon):
    """Before them the rule did not apply, so a day left out is a change too."""
    jane = _specialist(salon, "Jane")
    _work(jane, MONDAY, ("09:00", "18:00"))
    _work(jane, TUESDAY, ("09:00", "18:00"))

    monday_only = _save_salon(operator, salon, add={MONDAY: ("09:00", "18:00")})
    after_refusal = _saved_opening(salon)
    both = {MONDAY: ("09:00", "18:00"), TUESDAY: ("08:00", "18:00")}
    complete = _save_salon(operator, salon, add=both)

    assert _opening_errors(monday_only) == [
        "Jane works 09:00-18:00 on Tuesday, but the salon is closed."
    ]
    assert after_refusal == {}
    assert complete.status_code == 302
    assert _saved_opening(salon) == both


@pytest.mark.django_db
def test_salon_admin_counts_an_added_day(operator, salon):
    _open(salon, {MONDAY: ("09:00", "18:00")})
    _work(_specialist(salon, "Jane"), TUESDAY, ("09:00", "18:00"))

    short = _save_salon(operator, salon, add={TUESDAY: ("10:00", "18:00")})
    enough = _save_salon(operator, salon, add={TUESDAY: ("09:00", "18:00")})

    assert _opening_errors(short) == [
        "Jane works 09:00-18:00 on Tuesday, but the salon is open 10:00-18:00."
    ]
    assert enough.status_code == 302


@pytest.mark.django_db
def test_salon_admin_ignores_an_added_day_that_is_ticked_for_deletion(operator, salon):
    """Django does not save it, so Tuesday stays closed: this save does not change it."""
    _open(salon, {MONDAY: ("09:00", "18:00")})
    _work(_specialist(salon, "Jane"), TUESDAY, ("09:00", "18:00"))

    data = _salon_data(operator, salon, add={TUESDAY: ("10:00", "18:00")})
    response = operator.post(change_url(salon), data | {f"{INLINE}-1-DELETE": "on"})

    assert _opening_errors(response) == []
    assert _saved_opening(salon) == {MONDAY: ("09:00", "18:00")}


@pytest.mark.django_db
def test_salon_admin_ignores_a_blank_added_row(operator, salon):
    """It is no opening day, so without Monday the salon has no opening hours left."""
    _open(salon, {MONDAY: ("09:00", "18:00")})
    _work(_specialist(salon, "Jane"), MONDAY, ("09:00", "18:00"))

    data = _salon_data(operator, salon, delete=(MONDAY,))
    data |= {f"{INLINE}-1-{name}": "" for name in ("weekday", "opens", "closes")}
    response = operator.post(change_url(salon), data | {f"{INLINE}-TOTAL_FORMS": "2"})

    assert _opening_errors(response) == []
    assert _saved_opening(salon) == {}


@pytest.mark.django_db
def test_salon_admin_skips_the_rule_when_no_opening_hours_are_left(operator, salon):
    _open(salon, {MONDAY: ("09:00", "18:00"), TUESDAY: ("09:00", "18:00")})
    jane = _specialist(salon, "Jane")
    _work(jane, MONDAY, ("09:00", "18:00"))

    one_left = _save_salon(operator, salon, delete=(MONDAY,))
    assert _opening_errors(one_left) == [
        "Jane works 09:00-18:00 on Monday, but the salon is closed."
    ]

    none_left = _save_salon(operator, salon, delete=(MONDAY, TUESDAY))
    assert none_left.status_code == 302
    assert _saved_opening(salon) == {}


@pytest.mark.django_db
def test_salon_admin_checks_only_the_days_it_changes(operator, salon):
    """Hours that are already outside do not block an unrelated change."""
    _open(salon, dict.fromkeys((MONDAY, TUESDAY), ("10:00", "18:00")))
    jane = _specialist(salon, "Jane")
    _work(jane, MONDAY, ("08:00", "18:00"))
    _work(jane, WEDNESDAY, ("08:00", "18:00"))

    data = _salon_data(operator, salon)
    phone = operator.post(change_url(salon), data | {"phone": "+995555123456"})
    other_day = _save_salon(operator, salon, change={TUESDAY: {"closes": "17:00"}})
    closer = _save_salon(operator, salon, change={MONDAY: {"opens": "09:00"}})
    inside = _save_salon(operator, salon, change={MONDAY: {"opens": "08:00"}})

    assert (phone.status_code, other_day.status_code) == (302, 302)
    salon.refresh_from_db()
    assert salon.phone == "+995555123456"
    assert _opening_errors(closer) == [
        "Jane works 08:00-18:00 on Monday, but the salon is open 09:00-18:00."
    ]
    assert inside.status_code == 302
    assert _saved_opening(salon) == {MONDAY: ("08:00", "18:00"), TUESDAY: ("10:00", "17:00")}


@pytest.mark.django_db
def test_salon_admin_skips_inactive_specialists_and_other_salons(operator, salon, other_salon):
    _open(salon, {MONDAY: ("09:00", "18:00")})
    _open(other_salon, {MONDAY: ("00:00", "23:59")})
    _work(_specialist(salon, "Former", is_active=False), MONDAY, ("09:00", "18:00"))
    _work(_specialist(other_salon, "Stranger"), MONDAY, ("09:00", "18:00"))
    change = {MONDAY: {"opens": "10:00"}}

    nobody_affected = _save_salon(operator, salon, change=change)
    OpeningHours.unscoped_objects.filter(salon=salon).update(opens=_time("09:00"))
    _work(_specialist(salon, "Jane"), MONDAY, ("09:00", "18:00"))
    affected = _save_salon(operator, salon, change=change)

    assert nobody_affected.status_code == 302
    assert _opening_errors(affected) == [
        "Jane works 09:00-18:00 on Monday, but the salon is open 10:00-18:00."
    ]
    assert "Stranger" not in affected.content.decode()


@pytest.mark.django_db
def test_salon_admin_counts_a_day_saved_after_the_page_was_opened(operator, salon):
    """The page does not send it, but saving leaves it in place."""
    _open(salon, {MONDAY: ("09:00", "18:00")})
    jane = _specialist(salon, "Jane")
    data = _salon_data(operator, salon, change={MONDAY: {"closes": "17:00"}})
    without_monday = _salon_data(operator, salon, delete=(MONDAY,))
    _open(salon, {TUESDAY: ("09:00", "18:00")})
    _work(jane, TUESDAY, ("09:00", "18:00"))

    shortened = operator.post(change_url(salon), data)
    _work(jane, MONDAY, ("09:00", "17:00"))
    deleted = operator.post(change_url(salon), without_monday)

    assert shortened.status_code == 302
    # Tuesday is still there, so the salon has opening hours and the rule applies.
    assert _opening_errors(deleted) == [
        "Jane works 09:00-17:00 on Monday, but the salon is closed."
    ]


@pytest.mark.django_db
def test_salon_admin_reports_a_wrong_row_alone(operator, salon):
    _open(salon, {MONDAY: ("09:00", "18:00"), TUESDAY: ("09:00", "18:00")})
    _work(_specialist(salon, "Jane"), TUESDAY, ("09:00", "18:00"))
    tuesday = {TUESDAY: {"opens": "10:00"}}

    wrong = [
        _save_salon(operator, salon, change=tuesday | {MONDAY: {"closes": value}})
        for value in ("08:00", "", "soon")
    ]
    correct = _save_salon(operator, salon, change=tuesday)

    for response in wrong:
        assert response.status_code == 200
        assert RULE_TEXT not in response.content.decode()
    assert _opening_errors(correct) == [
        "Jane works 09:00-18:00 on Tuesday, but the salon is open 10:00-18:00."
    ]
