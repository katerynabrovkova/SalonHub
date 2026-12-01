"""
Stage 18 sub-step 6: the account holder's language, `Account.language`
(docs/DECISIONS.md § Identity, "Email language"). `""` means unset (the
salon's main language applies). It changes only by the person's own choice:

- registration stores the page language, sent as the body field `language`
  (never read from `?lang=`); an unsupported code is a 400;
- login stores `chosen_language` (the switcher's remembered manual choice)
  after the credentials check; an invalid value is ignored and the login
  still succeeds; a plain `?lang=` never changes it;
- PATCH auth/me/language/ (the logged-in switcher) stores `language`.

A supported code the salon has not enabled is stored everywhere: the email
language falls back to the main language at send time. Each write touches
only the authenticated (or registering) account of the URL's salon.
"""

import pytest
from rest_framework.test import APIClient

from accounts.models import Account, AccountRole
from core.tenancy import tenant_context

pytestmark = pytest.mark.django_db

PASSWORD = "a-strong-passw0rd!"


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def _url(salon, path: str) -> str:
    return f"/api/v1/salons/{salon.slug}/auth/{path}"


def _account(salon, email: str, *, language: str = "") -> Account:
    with tenant_context(salon.id):
        return Account.objects.create_account(
            salon=salon, email=email, password=PASSWORD, role=AccountRole.CLIENT, language=language
        )


def _language(account: Account) -> str:
    with tenant_context(account.salon_id):
        account.refresh_from_db()
    return account.language


def _registered(salon, email: str) -> Account:
    with tenant_context(salon.id):
        return Account.objects.get(email=email)


def _login(client, salon, account: Account, *, query: str = "", **extra):
    return client.post(
        _url(salon, "login/") + query,
        {"email": account.email, "password": PASSWORD, **extra},
        format="json",
    )


# --- Registration -----------------------------------------------------------------


def test_registration_stores_the_page_language(client, salon):
    response = client.post(
        _url(salon, "register/"),
        {"email": "new@example.com", "password": PASSWORD, "language": "uk"},
        format="json",
    )

    assert response.status_code == 202
    assert _registered(salon, "new@example.com").language == "uk"


def test_registration_without_a_language_stores_unset(client, salon):
    response = client.post(
        _url(salon, "register/"), {"email": "new@example.com", "password": PASSWORD}, format="json"
    )

    assert response.status_code == 202
    assert _registered(salon, "new@example.com").language == ""


def test_registration_with_an_unsupported_language_is_400_and_creates_nothing(client, salon):
    response = client.post(
        _url(salon, "register/"),
        {"email": "new@example.com", "password": PASSWORD, "language": "fr"},
        format="json",
    )

    assert response.status_code == 400
    assert "language" in response.data["error"]["details"]
    with tenant_context(salon.id):
        assert not Account.objects.filter(email="new@example.com").exists()


def test_registering_an_existing_email_again_does_not_change_its_language(client, salon):
    existing = _account(salon, "taken@example.com", language="en")

    response = client.post(
        _url(salon, "register/"),
        {"email": "taken@example.com", "password": PASSWORD, "language": "uk"},
        format="json",
    )

    assert response.status_code == 202
    assert _language(existing) == "en"


def test_registration_never_reads_the_query_language(client, salon):
    response = client.post(
        _url(salon, "register/") + "?lang=en",
        {"email": "new@example.com", "password": PASSWORD},
        format="json",
    )

    assert response.status_code == 202
    assert _registered(salon, "new@example.com").language == ""


# --- Login ------------------------------------------------------------------------


def test_login_with_chosen_language_stores_it_on_that_account_only(client, salon):
    bystander = _account(salon, "bystander@example.com", language="en")
    account = _account(salon, "anna@example.com", language="en")
    assert account.pk > bystander.pk

    response = _login(client, salon, account, chosen_language="uk")

    assert response.status_code == 200
    assert _language(account) == "uk"
    assert _language(bystander) == "en"


def test_login_with_only_the_query_language_changes_nothing(client, salon):
    account = _account(salon, "anna@example.com", language="en")

    response = _login(client, salon, account, query="?lang=uk")

    assert response.status_code == 200
    assert _language(account) == "en"


@pytest.mark.parametrize("value", ["fr", "", 5], ids=["unsupported", "empty", "not_a_string"])
def test_login_with_an_invalid_chosen_language_logs_in_and_changes_nothing(client, salon, value):
    account = _account(salon, "anna@example.com", language="en")

    response = _login(client, salon, account, chosen_language=value)

    assert response.status_code == 200
    assert _language(account) == "en"


def test_a_failed_login_with_chosen_language_writes_nothing(client, salon):
    account = _account(salon, "anna@example.com", language="en")

    response = client.post(
        _url(salon, "login/"),
        {"email": account.email, "password": "wrong-password", "chosen_language": "uk"},
        format="json",
    )

    assert response.status_code == 401
    assert _language(account) == "en"


def test_login_stores_a_supported_language_the_salon_has_not_enabled(client, salon):
    # The fixture salon is en / [en]; the email falls back to `en` at send time.
    account = _account(salon, "anna@example.com")

    response = _login(client, salon, account, chosen_language="ka")

    assert response.status_code == 200
    assert _language(account) == "ka"


def test_login_writes_only_the_url_salons_account_with_that_email(client, salon, other_salon):
    # The same person in two salons holds two Accounts; login sees only the
    # URL salon's one (tenant-scoped lookup).
    in_salon = _account(salon, "anna@example.com", language="en")
    in_other_salon = _account(other_salon, "anna@example.com", language="en")

    response = _login(client, other_salon, in_other_salon, chosen_language="uk")

    assert response.status_code == 200
    assert _language(in_other_salon) == "uk"
    assert _language(in_salon) == "en"


# --- PATCH auth/me/language/ (the logged-in switcher) -----------------------------


def test_switcher_stores_the_language_and_echoes_it(client, salon):
    bystander = _account(salon, "bystander@example.com", language="en")
    account = _account(salon, "anna@example.com", language="en")
    assert account.pk > bystander.pk
    client.force_authenticate(user=account)

    response = client.patch(_url(salon, "me/language/"), {"language": "uk"}, format="json")

    assert response.status_code == 200
    assert response.data == {"language": "uk"}
    assert _language(account) == "uk"
    assert _language(bystander) == "en"


def test_switcher_requires_authentication(client, salon):
    account = _account(salon, "anna@example.com", language="en")

    response = client.patch(_url(salon, "me/language/"), {"language": "uk"}, format="json")

    assert response.status_code == 401
    assert _language(account) == "en"


@pytest.mark.parametrize(
    "body", [{}, {"language": "fr"}, {"language": ""}], ids=["missing", "unsupported", "empty"]
)
def test_switcher_with_an_invalid_language_is_400_and_changes_nothing(client, salon, body):
    account = _account(salon, "anna@example.com", language="en")
    client.force_authenticate(user=account)

    response = client.patch(_url(salon, "me/language/"), body, format="json")

    assert response.status_code == 400
    assert "language" in response.data["error"]["details"]
    assert _language(account) == "en"


def test_switcher_stores_a_supported_language_the_salon_has_not_enabled(client, salon):
    account = _account(salon, "anna@example.com")
    client.force_authenticate(user=account)

    response = client.patch(_url(salon, "me/language/"), {"language": "ka"}, format="json")

    assert response.status_code == 200
    assert _language(account) == "ka"


def test_switcher_with_another_salons_cookie_is_refused_like_no_login(client, salon, other_salon):
    # Logged in to `salon` (a real cookie login), PATCHing `other_salon`'s URL:
    # the cookie's account is not visible to other_salon's tenant-scoped
    # lookup, so the request is refused with the same status as one with no
    # login at all (the shared /me/ guard in AccountJWTAuthentication).
    account = _account(salon, "anna@example.com", language="en")
    other_salons_account = _account(other_salon, "anna@example.com", language="en")
    assert _login(client, salon, account).status_code == 200

    response = client.patch(_url(other_salon, "me/language/"), {"language": "uk"}, format="json")
    unauthenticated = APIClient().patch(
        _url(other_salon, "me/language/"), {"language": "uk"}, format="json"
    )

    assert unauthenticated.status_code == 401
    assert response.status_code == unauthenticated.status_code
    assert _language(account) == "en"
    assert _language(other_salons_account) == "en"
