"""
Stage 3-R.D.5 — password-reset endpoints
(``POST /api/v1/salons/<slug>/auth/password-reset/`` and
``.../password-reset/confirm/``; docs/DECISIONS.md § Stage 3-R.D.5).

RED phase: written against the agreed contract before
``PasswordResetRequestView`` / ``PasswordResetConfirmView`` or their URL
tails exist. Nothing here imports from the unwritten views — only Django's
own password-reset primitives (``default_token_generator``, the
``urlsafe_base64``/``force_bytes`` helpers), ``accounts.models`` and
``core.tenancy`` — so collection succeeds and every pre-implementation
failure is a clean 404: the ``salons/<slug>/`` prefix resolves, the
``auth/password-reset/`` and ``auth/password-reset/confirm/`` tails do not
yet (``test_confirm_get_is_405`` is a 404 too until the route lands).

The contract under test (docs/DECISIONS.md § Stage 3-R.D.5):

* reset-request: an identical empty ``202`` whether or not an account with
  that email exists in the bound salon; a reset email is enqueued only when
  one does, and the lookup never reaches past the bound tenant. Throttled at
  the ``password_reset`` rate (3/hour).
* reset-confirm: ``{uid, token, new_password}`` -> empty ``204`` and the
  password is actually changed. The generator token self-invalidates on the
  password change (single use). Every uid/token failure — malformed base64,
  unknown account, tampered or expired token, wrong salon — collapses to one
  neutral ``400`` with ``error.code == "invalid_or_expired_token"`` and
  leaves the password untouched. A weak ``new_password`` is a *field-level*
  ``400`` (password strength), not that collapse, and also leaves the
  password untouched.
"""

import datetime as dt

import pytest
from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator, default_token_generator
from django.core import mail
from django.middleware.csrf import get_token
from django.test import RequestFactory
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

from accounts.models import Account
from core.i18n import legacy_resolve_translation
from core.tenancy import tenant_context

pytestmark = pytest.mark.django_db

STRONG_PASSWORD = "a-strong-passw0rd!"
NEW_PASSWORD = "an-even-str0nger-passphrase!"
OTHER_NEW_PASSWORD = "y3t-another-genu1ne-secret!"
WEAK_PASSWORD = "123"

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"
SESSION_HINT_COOKIE = "session_hint"
CSRF_COOKIE = "csrftoken"

# docs/DECISIONS.md § "Item 11 decisions (forgot password)", point 1.
SUBJECT_RESET = "Відновлення пароля"
GREETING = "Вітаємо!"
LINK_TEXT = "Щоб задати новий пароль до акаунта в салоні {salon}, перейдіть за посиланням: {link}"
VALIDITY_TEXT = "Посилання діє 1 годину."
NOT_YOU_TEXT = "Якщо ви не просили змінити пароль, просто проігноруйте цей лист."


@pytest.fixture
def client() -> APIClient:
    return APIClient()


@pytest.fixture(autouse=True)
def _subdomain_frontend_url(settings):
    # Credential-email links are subdomain-based: FRONTEND_URL carries a
    # `{slug}` placeholder filled per salon via `.format(slug=...)` — see
    # docs/DECISIONS.md § "Frontend routing: subdomain-based". Mirrors the
    # production `.env` pattern (`FRONTEND_URL=http://{slug}.localhost:3000`).
    settings.FRONTEND_URL = "http://{slug}.testserver"


def _reset_request_url(slug: str) -> str:
    return f"/api/v1/salons/{slug}/auth/password-reset/"


def _reset_confirm_url(slug: str) -> str:
    return f"/api/v1/salons/{slug}/auth/password-reset/confirm/"


def _make_account(salon, email: str = "reset-me@example.com") -> Account:
    with tenant_context(salon.id):
        return Account.objects.create_account(salon=salon, email=email, password=STRONG_PASSWORD)


def _encode_uid(pk: int) -> str:
    return urlsafe_base64_encode(force_bytes(pk))


def _make_reset_token(account: Account) -> str:
    return default_token_generator.make_token(account)


def _salon_name(salon) -> str:
    return legacy_resolve_translation(salon.name, "uk")


def _link_from(body: str) -> tuple[str, str]:
    """The uid and token of the reset link in an email body."""
    after = body.partition("#uid=")[2]
    uid_value, _, token_tail = after.partition("&token=")
    return uid_value, token_tail.split()[0]


def _assert_empty_202(response) -> None:
    assert response.status_code == 202
    assert response.data is None
    assert response.content == b""


# --- reset-request: POST auth/password-reset/ ---------------------------


def test_reset_request_for_existing_account_returns_202_empty_and_sends_one_salon_aware_email(
    client, salon
) -> None:
    account = _make_account(salon)

    response = client.post(_reset_request_url(salon.slug), {"email": account.email}, format="json")

    _assert_empty_202(response)

    assert len(mail.outbox) == 1
    sent = mail.outbox[0]
    assert sent.to == [account.email]
    assert f"{settings.FRONTEND_URL.format(slug=salon.slug)}/reset-password#uid=" in sent.body

    # The emailed link carries a working credential, not just the right URL
    # shape: the uid is this account's, and the token verifies against it.
    after = sent.body.partition("#uid=")[2]
    uid_value, _, token_tail = after.partition("&token=")
    token_value = token_tail.split()[0]
    assert uid_value == _encode_uid(account.pk)
    assert default_token_generator.check_token(account, token_value)


def test_reset_request_for_unknown_email_returns_identical_202_empty_and_sends_nothing(
    client, salon
) -> None:
    # No account exists. The response must be byte-identical to the
    # existing-account branch above (status 202, empty body); the ONLY
    # observable difference is that no mail is sent.
    response = client.post(
        _reset_request_url(salon.slug),
        {"email": "nobody-here@example.com"},
        format="json",
    )

    _assert_empty_202(response)
    assert mail.outbox == []


def test_reset_request_for_account_in_another_salon_returns_202_empty_and_sends_nothing(
    client, salon, other_salon
) -> None:
    account = _make_account(salon, email="cross@example.com")

    # Same address, POSTed to a different salon: the lookup is tenant-scoped
    # and must not see the account — identical empty 202, no mail, no
    # cross-salon existence leak.
    response = client.post(
        _reset_request_url(other_salon.slug), {"email": account.email}, format="json"
    )

    _assert_empty_202(response)
    assert mail.outbox == []


def test_reset_request_is_throttled_after_the_configured_rate(client, salon) -> None:
    for i in range(3):  # password_reset: 3/hour (docs/DECISIONS.md § Stage 3-R.D.5)
        response = client.post(
            _reset_request_url(salon.slug),
            {"email": f"throttle-{i}@example.com"},
            format="json",
        )
        assert response.status_code == 202

    response = client.post(
        _reset_request_url(salon.slug),
        {"email": "throttle-over@example.com"},
        format="json",
    )
    assert response.status_code == 429


# --- reset email (docs/DECISIONS.md § "Item 11 decisions (forgot password)",
# point 1) ---------------------------------------------------------------


def test_reset_email_is_ukrainian_with_the_salon_name_and_the_link_in_the_agreed_order(
    client, salon
) -> None:
    account = _make_account(salon)

    response = client.post(_reset_request_url(salon.slug), {"email": account.email}, format="json")

    _assert_empty_202(response)
    assert len(mail.outbox) == 1
    letter = mail.outbox[0]
    assert letter.to == [account.email]
    assert letter.subject == SUBJECT_RESET

    salon_name = _salon_name(salon)
    body = letter.body
    # The token is per-request, so the sentence is matched up to "&token=".
    link_start = (
        f"{settings.FRONTEND_URL.format(slug=salon.slug)}/reset-password"
        f"#uid={_encode_uid(account.pk)}&token="
    )
    link_text = LINK_TEXT.format(salon=salon_name, link=link_start)
    assert GREETING in body
    assert link_text in body
    assert VALIDITY_TEXT in body
    assert NOT_YOU_TEXT in body
    assert (
        body.index(GREETING)
        < body.index(link_text)
        < body.index(VALIDITY_TEXT)
        < body.index(NOT_YOU_TEXT)
    )
    assert body.rstrip().endswith(salon_name)


def test_reset_email_link_completes_a_reset_on_confirm(client, salon) -> None:
    account = _make_account(salon)
    client.post(_reset_request_url(salon.slug), {"email": account.email}, format="json")
    uid_value, token_value = _link_from(mail.outbox[0].body)

    response = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": uid_value, "token": token_value, "new_password": NEW_PASSWORD},
        format="json",
    )

    assert response.status_code == 204
    assert Account.unscoped_objects.get(pk=account.pk).check_password(NEW_PASSWORD)


# --- reset-confirm: POST auth/password-reset/confirm/ ------------------


def test_valid_uid_and_token_and_strong_password_returns_204_and_changes_the_password(
    client, salon
) -> None:
    account = _make_account(salon)
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)

    response = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": uid, "token": token, "new_password": NEW_PASSWORD},
        format="json",
    )

    assert response.status_code == 204
    assert response.data is None

    row = Account.unscoped_objects.get(pk=account.pk)
    assert row.check_password(NEW_PASSWORD)
    assert not row.check_password(STRONG_PASSWORD)


def test_reset_token_is_single_use_second_confirm_with_same_token_returns_neutral_400(
    client, salon
) -> None:
    account = _make_account(salon)
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)

    first = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": uid, "token": token, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert first.status_code == 204

    # The generator hash folds in the current password hash, so changing the
    # password invalidates the very token that authorised the change.
    second = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": uid, "token": token, "new_password": OTHER_NEW_PASSWORD},
        format="json",
    )

    assert second.status_code == 400
    assert second.data["error"]["code"] == "invalid_or_expired_token"

    row = Account.unscoped_objects.get(pk=account.pk)
    assert row.check_password(NEW_PASSWORD)
    assert not row.check_password(OTHER_NEW_PASSWORD)


def test_confirm_with_malformed_base64_uid_returns_neutral_400(client, salon) -> None:
    account = _make_account(salon)
    token = _make_reset_token(account)

    response = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": "!!!!not-base64!!!!", "token": token, "new_password": NEW_PASSWORD},
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["code"] == "invalid_or_expired_token"
    assert Account.unscoped_objects.get(pk=account.pk).check_password(STRONG_PASSWORD)


def test_confirm_with_uid_naming_no_account_returns_neutral_400(client, salon) -> None:
    # A well-formed uid that decodes to a pk no account has.
    response = client.post(
        _reset_confirm_url(salon.slug),
        {
            "uid": _encode_uid(999_999),
            "token": "irrelevant-token",
            "new_password": NEW_PASSWORD,
        },
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["code"] == "invalid_or_expired_token"


def test_confirm_with_tampered_token_returns_neutral_400(client, salon) -> None:
    account = _make_account(salon)
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)
    tampered = token[:-1] + ("a" if token[-1] != "a" else "b")

    response = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": uid, "token": tampered, "new_password": NEW_PASSWORD},
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["code"] == "invalid_or_expired_token"
    assert Account.unscoped_objects.get(pk=account.pk).check_password(STRONG_PASSWORD)


def test_confirm_with_expired_token_returns_neutral_400(client, salon, settings) -> None:
    account = _make_account(salon)
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)

    # Django's PasswordResetTokenGenerator reads PASSWORD_RESET_TIMEOUT at
    # check time; a negative timeout ages every token out instantly.
    settings.PASSWORD_RESET_TIMEOUT = -1

    response = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": uid, "token": token, "new_password": NEW_PASSWORD},
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["code"] == "invalid_or_expired_token"
    assert Account.unscoped_objects.get(pk=account.pk).check_password(STRONG_PASSWORD)


def test_confirm_with_weak_new_password_returns_field_level_400_and_does_not_change_the_password(
    client, salon
) -> None:
    account = _make_account(salon)
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)

    response = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": uid, "token": token, "new_password": "123"},
        format="json",
    )

    assert response.status_code == 400
    # Password strength is a field validation error, NOT the neutral
    # token-failure collapse.
    assert response.data["error"]["code"] != "invalid_or_expired_token"
    assert "password" in str(response.data).lower()

    assert Account.unscoped_objects.get(pk=account.pk).check_password(STRONG_PASSWORD)


def test_confirm_with_uid_and_token_minted_in_another_salon_returns_neutral_400(
    client, salon, other_salon
) -> None:
    account = _make_account(salon, email="cross-confirm@example.com")
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)

    # Valid credentials, wrong salon in the URL: the account load is
    # tenant-scoped and misses, collapsing to the same neutral 400.
    response = client.post(
        _reset_confirm_url(other_salon.slug),
        {"uid": uid, "token": token, "new_password": NEW_PASSWORD},
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["code"] == "invalid_or_expired_token"
    assert Account.unscoped_objects.get(pk=account.pk).check_password(STRONG_PASSWORD)


def test_confirm_get_is_405(client, salon) -> None:
    response = client.get(_reset_confirm_url(salon.slug))

    assert response.status_code == 405


# --- reset-confirm: check order, user-aware validation, cookies
# (docs/DECISIONS.md § "Item 11 decisions (forgot password)", points 2-4).
# The row lock of point 3 is not observable from a sequential test, like
# item 9's; it is not tested here.


def _login_url(slug: str) -> str:
    return f"/api/v1/salons/{slug}/auth/login/"


def _refresh_url(slug: str) -> str:
    return f"/api/v1/salons/{slug}/auth/refresh/"


def _login(client: APIClient, salon, account: Account) -> None:
    """Real cookie login with a valid CSRF pair, so the client holds the auth cookies."""
    csrf = get_token(RequestFactory().get("/"))
    client.cookies[CSRF_COOKIE] = csrf
    response = client.post(
        _login_url(salon.slug),
        {"email": account.email, "password": STRONG_PASSWORD},
        format="json",
        HTTP_X_CSRFTOKEN=csrf,
    )
    assert response.status_code == 200


def _assert_cleared(response, name: str, path: str) -> None:
    cookie = response.cookies.get(name)
    assert cookie is not None, f"{name} must be deleted by the response"
    assert cookie.value == ""
    assert int(cookie["max-age"]) == 0
    assert cookie["path"] == path


@pytest.mark.parametrize("failure", ["tampered", "expired"])
def test_bad_link_with_weak_password_reports_invalid_or_expired_token_not_a_field_error(
    client, salon, settings, failure
) -> None:
    account = _make_account(salon)
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)
    if failure == "tampered":
        token = token[:-1] + ("a" if token[-1] != "a" else "b")
    else:
        settings.PASSWORD_RESET_TIMEOUT = -1

    response = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": uid, "token": token, "new_password": WEAK_PASSWORD},
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["code"] == "invalid_or_expired_token"
    assert "new_password" not in (response.data["error"].get("details") or {})
    assert Account.unscoped_objects.get(pk=account.pk).check_password(STRONG_PASSWORD)


def test_valid_link_with_password_similar_to_the_account_email_is_a_400_on_new_password(
    client, salon
) -> None:
    # Long enough, not common, not numeric: only UserAttributeSimilarityValidator
    # rejects it, and only when validate_password() gets user=account.
    account = _make_account(salon)

    response = client.post(
        _reset_confirm_url(salon.slug),
        {
            "uid": _encode_uid(account.pk),
            "token": _make_reset_token(account),
            "new_password": f"{account.email}1",
        },
        format="json",
    )

    assert response.status_code == 400
    assert "new_password" in response.data["error"]["details"]
    assert Account.unscoped_objects.get(pk=account.pk).check_password(STRONG_PASSWORD)


def test_valid_link_with_weak_password_changes_nothing_and_the_link_still_works(
    client, salon
) -> None:
    account = _make_account(salon)
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)

    weak = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": uid, "token": token, "new_password": WEAK_PASSWORD},
        format="json",
    )

    assert weak.status_code == 400
    assert "new_password" in weak.data["error"]["details"]
    row = Account.unscoped_objects.get(pk=account.pk)
    assert row.check_password(STRONG_PASSWORD)
    assert row.session_version == account.session_version

    strong = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": uid, "token": token, "new_password": NEW_PASSWORD},
        format="json",
    )

    assert strong.status_code == 204
    assert Account.unscoped_objects.get(pk=account.pk).check_password(NEW_PASSWORD)


def test_successful_confirm_clears_the_access_refresh_and_session_hint_cookies(
    client, salon
) -> None:
    account = _make_account(salon)
    _login(client, salon, account)
    assert ACCESS_COOKIE in client.cookies
    assert REFRESH_COOKIE in client.cookies
    assert SESSION_HINT_COOKIE in client.cookies
    # Minted after login: login updates last_login, which the token covers
    # (Item 11 decisions, point 7).
    account = Account.unscoped_objects.get(pk=account.pk)

    response = client.post(
        _reset_confirm_url(salon.slug),
        {
            "uid": _encode_uid(account.pk),
            "token": _make_reset_token(account),
            "new_password": NEW_PASSWORD,
        },
        format="json",
    )

    assert response.status_code == 204
    _assert_cleared(response, ACCESS_COOKIE, "/")
    _assert_cleared(response, REFRESH_COOKIE, _refresh_url(salon.slug))
    _assert_cleared(response, SESSION_HINT_COOKIE, "/")


# --- reset-check: POST auth/password-reset/check/ (docs/DECISIONS.md §
# "Item 11 decisions (forgot password)", "Early link check, decided
# 15.10.2026", points 1, 2 and 4) ----------------------------------------


def _reset_check_url(slug: str) -> str:
    return f"/api/v1/salons/{slug}/auth/password-reset/check/"


def _tampered(token: str) -> str:
    return token[:-1] + ("a" if token[-1] != "a" else "b")


def _assert_invalid_or_expired(response) -> None:
    assert response.status_code == 400
    assert response.data["error"]["code"] == "invalid_or_expired_token"


def test_check_with_a_valid_link_returns_empty_204_and_changes_nothing(client, salon) -> None:
    account = _make_account(salon)
    # A real last_login, so "unchanged" is not just None staying None. The
    # token is minted after it, since the token covers last_login.
    Account.unscoped_objects.filter(pk=account.pk).update(last_login=timezone.now())
    before = Account.unscoped_objects.get(pk=account.pk)
    uid = _encode_uid(before.pk)
    token = _make_reset_token(before)

    response = client.post(
        _reset_check_url(salon.slug), {"uid": uid, "token": token}, format="json"
    )

    assert response.status_code == 204
    assert response.data is None
    assert response.content == b""

    after = Account.unscoped_objects.get(pk=account.pk)
    assert after.password == before.password
    assert after.last_login == before.last_login
    assert after.session_version == before.session_version

    # The checked link is not used up.
    confirm = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": uid, "token": token, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert confirm.status_code == 204


@pytest.mark.parametrize("failure", ["tampered_token", "unknown_uid", "malformed_uid"])
def test_check_with_a_bad_link_returns_neutral_400(client, salon, failure) -> None:
    account = _make_account(salon)
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)
    if failure == "tampered_token":
        token = _tampered(token)
    elif failure == "unknown_uid":
        uid = _encode_uid(999_999)
    else:
        uid = "!!!!not-base64!!!!"

    response = client.post(
        _reset_check_url(salon.slug), {"uid": uid, "token": token}, format="json"
    )

    _assert_invalid_or_expired(response)


def test_check_with_an_expired_link_returns_neutral_400(
    client, salon, settings, monkeypatch
) -> None:
    # Django's token generator reads its clock through `_now()` (naive
    # datetime.now(), not timezone.now()), so that is what is frozen.
    minted_at = dt.datetime(2026, 10, 15, 12, 0)
    monkeypatch.setattr(PasswordResetTokenGenerator, "_now", lambda self: minted_at)
    account = _make_account(salon)
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)
    timeout = dt.timedelta(seconds=settings.PASSWORD_RESET_TIMEOUT)

    # Still inside the window: valid. Proves the 400 below is the expiry.
    last_valid = minted_at + timeout
    monkeypatch.setattr(PasswordResetTokenGenerator, "_now", lambda self: last_valid)
    inside = client.post(_reset_check_url(salon.slug), {"uid": uid, "token": token}, format="json")
    assert inside.status_code == 204

    expired_at = last_valid + dt.timedelta(seconds=1)
    monkeypatch.setattr(PasswordResetTokenGenerator, "_now", lambda self: expired_at)
    response = client.post(
        _reset_check_url(salon.slug), {"uid": uid, "token": token}, format="json"
    )

    _assert_invalid_or_expired(response)


def test_check_with_a_link_already_used_on_confirm_returns_neutral_400(client, salon) -> None:
    account = _make_account(salon)
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)
    confirm = client.post(
        _reset_confirm_url(salon.slug),
        {"uid": uid, "token": token, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert confirm.status_code == 204

    response = client.post(
        _reset_check_url(salon.slug), {"uid": uid, "token": token}, format="json"
    )

    _assert_invalid_or_expired(response)


@pytest.mark.parametrize(
    "body_kind",
    ["json_array", "non_string_uid", "non_string_token", "missing_uid", "missing_token", "empty"],
)
def test_check_with_a_malformed_body_returns_the_same_400_as_a_bad_token(
    client, salon, body_kind
) -> None:
    account = _make_account(salon)
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)
    bodies: dict[str, object] = {
        "json_array": [uid, token],
        "non_string_uid": {"uid": account.pk, "token": token},
        "non_string_token": {"uid": uid, "token": 12345},
        "missing_uid": {"token": token},
        "missing_token": {"uid": uid},
        "empty": {},
    }
    bad_token = client.post(
        _reset_check_url(salon.slug), {"uid": uid, "token": _tampered(token)}, format="json"
    )
    _assert_invalid_or_expired(bad_token)

    response = client.post(_reset_check_url(salon.slug), bodies[body_kind], format="json")

    _assert_invalid_or_expired(response)
    assert response.data == bad_token.data


def test_check_with_uid_and_token_minted_in_another_salon_returns_neutral_400(
    client, salon, other_salon
) -> None:
    account = _make_account(salon, email="cross-check@example.com")
    uid = _encode_uid(account.pk)
    token = _make_reset_token(account)

    # Valid on its own salon's URL.
    own = client.post(_reset_check_url(salon.slug), {"uid": uid, "token": token}, format="json")
    assert own.status_code == 204

    response = client.post(
        _reset_check_url(other_salon.slug), {"uid": uid, "token": token}, format="json"
    )

    _assert_invalid_or_expired(response)
