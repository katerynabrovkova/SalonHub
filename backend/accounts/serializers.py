"""
Auth serializers (docs/ARCHITECTURE.md § 3).

`LogoutSerializer` validates the refresh token to be blacklisted.
`RegisterSerializer` (Stage 3-R.D.3) validates a client self-registration
payload — email format + password strength only. It deliberately does NOT
check for a duplicate email: the view issues an identical 202 whether or
not the address is already registered in this salon, per the
no-enumeration rule (docs/DECISIONS.md § Stage 3-R.D.3).

`PasswordResetRequestSerializer` / `PasswordResetConfirmSerializer` /
`ResendVerificationSerializer` (Stage 3-R.D.5) replace the password-reset
surface removed in 3-R.D.2; a weak `new_password` on confirm is a
field-level 400, never the neutral token-failure collapse.

`AccountTokenObtainPairSerializer` / `AccountTokenRefreshSerializer` (Stage
3-R.E) retarget login/refresh from `User` onto `Account`, tenant-scoped to
the salon bound from the URL slug — see docs/DECISIONS.md § Stage 3-R.E for
the full contract (login request shape, no-enumeration failure, the
`identity_model` claim mitigation).

`MeSerializer` (Stage 12) is the read representation for `GET auth/me/` —
see docs/DECISIONS.md § "`/me/` endpoint (Stage 12)".
"""

from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import exceptions, serializers
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenObtainSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.authentication import (
    ACCOUNT_IDENTITY_MODEL,
    IDENTITY_MODEL_CLAIM,
    SESSION_VERSION_CLAIM,
)
from accounts.models import Account, Customer
from accounts.services import normalize_login_email
from accounts.tokens import read_password_reset_link
from core.exceptions import (
    InvalidPasswordError,
    SameEmailError,
    SamePasswordError,
)
from core.i18n import SUPPORTED_LANGUAGES


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, validators=[validate_password])
    # The page language, stored as Account.language (docs/DECISIONS.md §
    # Identity, "Email language"). A body field, never `?lang=`: that is a
    # display parameter auth endpoints ignore. Missing means unset ("").
    language = serializers.ChoiceField(choices=SUPPORTED_LANGUAGES, required=False)

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class MeLanguageSerializer(serializers.Serializer):
    """Body of ``PATCH auth/me/language/``: a supported code, required.
    Enabled or not: a code the salon has not enabled is stored and resolves
    to the main language when an email is built."""

    language = serializers.ChoiceField(choices=SUPPORTED_LANGUAGES)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class PasswordResetConfirmSerializer(serializers.Serializer):
    """
    Body of ``POST auth/password-reset/confirm/`` (docs/DECISIONS.md § "Item
    11 decisions (forgot password)", point 2).

    `validate()` checks the link first: every uid/token failure collapses to
    `InvalidOrExpiredTokenError`, even with a weak new password. Only then
    `validate_password(..., user=account)`, as a field-level 400 on
    `new_password`. The strength check lives here, not as a field
    validator, because DRF runs field validators before `validate()` and a
    weak password would then win over a bad link. The resolved account is
    returned as ``validated_data["account"]``.
    """

    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        # Raises InvalidOrExpiredTokenError for every link failure; shared
        # with the check endpoint.
        account = read_password_reset_link(attrs)
        try:
            # Same django-stubs friction as MePasswordChangeSerializer.
            validate_password(attrs["new_password"], user=account)  # type: ignore[arg-type]
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": list(exc.messages)}) from exc
        attrs["account"] = account
        return attrs


class ResendVerificationSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class MeSerializer(serializers.ModelSerializer):
    """
    Read representation for ``GET auth/me/`` (docs/DECISIONS.md § "`/me/`
    endpoint (Stage 12)", widened in § Stage 15 planning, item 7). No
    `salon` (the frontend already has the slug from the subdomain before
    login happens). `email_verified` is a derived boolean
    (`email_verified_at is not None`) -- the timestamp itself is never
    exposed (docs/DECISIONS.md § Stage 15 planning, item 5, "Extended
    19.09.2026").

    `name`/`phone` are sourced from the Account's linked `Customer`
    (`Account.customer`, a nullable forward `OneToOneField` -- unlike
    `Payment.appointment`'s *reverse* OneToOne, reading a null forward FK
    never raises; it simply returns `None`, so no `getattr(..., None)`
    guard is needed here the way booking's `AppointmentAccountSerializer`
    needs one for its reverse `appointment.payment` access). Both fields
    are `null`, never `""` or omitted, when the Account has no linked
    Customer yet -- a real, not-rare state (item 5's recon: an Account can
    be logged in before its guest-Customer merge ever happens). Same
    null-means-absence convention as `Payment.refund_initiated_at`/
    `AppointmentAccountSerializer`'s `payment_status`/the `photo` field of
    the specialist API responses.
    """

    name = serializers.SerializerMethodField()
    phone = serializers.SerializerMethodField()
    email_verified = serializers.SerializerMethodField()

    class Meta:
        model = Account
        fields = ["email", "role", "name", "phone", "email_verified"]
        read_only_fields = fields

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def get_name(self, obj: Account) -> str | None:
        return obj.customer.name if obj.customer is not None else None

    def get_phone(self, obj: Account) -> str | None:
        return obj.customer.phone if obj.customer is not None else None

    def get_email_verified(self, obj: Account) -> bool:
        return obj.email_verified_at is not None


class MeCustomerUpdateSerializer(serializers.ModelSerializer):
    """
    Body and response of ``PATCH auth/me/customer/`` (docs/DECISIONS.md §
    "Item 10 design details (edit name and phone)"). Lists exactly `name`
    and `phone`, never `__all__`/`exclude`, so any other key in the body
    (`email`, `salon`, `preferred_language`) is ignored. The limits come from
    the model (255 / 32, non-blank), the same as the booking serializers'
    `customer_name`/`customer_phone`. Used with `partial=True`; `validate()`
    rejects a body that carries neither field.
    """

    class Meta:
        model = Customer
        fields = ["name", "phone"]

    def validate(self, attrs: dict) -> dict:
        if not attrs:
            raise serializers.ValidationError("Provide name and/or phone.")
        return attrs

    def update(self, instance: Customer, validated_data: dict) -> Customer:
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=[*validated_data, "updated_at"])
        return instance


class MeEmailChangeSerializer(serializers.Serializer):
    """
    Body of ``POST auth/me/email-change/`` (docs/DECISIONS.md § "Item 8
    decisions (change email)"). Needs ``context={"account": <Account>}``.

    `validate()` checks the password first, then the same-email case, and
    raises DomainError subclasses for both so each gets its own code in the
    envelope -- the same pattern as `ReviewCreateSerializer.validate()`
    raising `DuplicateReviewError`. A DRF ValidationError would always carry
    the generic `invalid` code. A bad email format is still the ordinary
    field-level 400 on `new_email`, raised before `validate()` runs.
    """

    new_email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate_new_email(self, value: str) -> str:
        return value.strip().lower()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        account: Account = self.context["account"]
        if not account.check_password(attrs["password"]):
            raise InvalidPasswordError()
        if attrs["new_email"] == account.email:
            raise SameEmailError()
        return attrs


class MePasswordChangeSerializer(serializers.Serializer):
    """
    Body of ``POST auth/me/password-change/`` (docs/DECISIONS.md § "Item 9
    decisions (change password): ending sessions", "Endpoint and page,
    decided 06.10.2026", point 2). Needs ``context={"account": <Account>}``.

    `validate()` runs the checks in the agreed order: the current password
    (`InvalidPasswordError`), then a new password equal to it
    (`SamePasswordError`), then `validate_password(..., user=account)`. The
    strength check lives here, not as a field validator, because DRF runs
    field validators before `validate()` and a weak new password would then
    win over a wrong current one. Its failure is still a field-level 400 on
    `new_password`.
    """

    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        account: Account = self.context["account"]
        if not account.check_password(attrs["current_password"]):
            raise InvalidPasswordError()
        if attrs["new_password"] == attrs["current_password"]:
            raise SamePasswordError()
        try:
            # django-stubs types `user` as AUTH_USER_MODEL (`User`); the
            # validators only read attributes, so an Account works. Same
            # known stub friction as get_token() below.
            validate_password(attrs["new_password"], user=account)  # type: ignore[arg-type]
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": list(exc.messages)}) from exc
        return attrs


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class AccountTokenObtainPairSerializer(TokenObtainSerializer):
    """
    Issues an access/refresh pair for an `Account`, tenant-scoped to the
    salon bound from the URL slug (docs/DECISIONS.md § Stage 3-R.E, "Login
    request shape") — never a salon named in the request body: the salon
    isn't even a declared field here, so a "salon" key in the body is
    silently ignored, same as register/reset-request.

    Does not call `TokenObtainSerializer.validate()`'s stock
    implementation: that runs Django's `authenticate()`, which goes
    through `AUTHENTICATION_BACKENDS` against `AUTH_USER_MODEL` (`User`) —
    the wrong model entirely for this login.

    Wrong password and unknown email collapse to the exact same
    `AuthenticationFailed` call — same message, same code — so the two
    failure responses are byte-identical (no-enumeration, same posture as
    D.3 register / D.5 password-reset-request).
    """

    username_field = "email"
    token_class = RefreshToken

    # The `email` field itself is added by TokenObtainSerializer.__init__,
    # but DRF still runs this per-field hook for it. Stored emails are
    # lowercase (AccountManager.create_account), so the lookup below must
    # see the same form (docs/DECISIONS.md § "Email normalization and admin
    # email lock (before item 8)", point 1).
    def validate_email(self, value: str) -> str:
        return normalize_login_email(value)

    def validate(self, attrs: dict[str, Any]) -> dict[str, str]:
        email = attrs[self.username_field]
        password = attrs["password"]

        account = Account.objects.filter(email=email).first()
        if account is None or not account.check_password(password) or not account.is_active:
            raise exceptions.AuthenticationFailed(
                self.error_messages["no_active_account"], "no_active_account"
            )

        refresh = self.get_token(account)

        data = {"refresh": str(refresh), "access": str(refresh.access_token)}

        if api_settings.UPDATE_LAST_LOGIN:
            # Inlined rather than calling django.contrib.auth.models.
            # update_last_login(None, account) (what stock
            # TokenObtainSerializer.validate() does): that function's
            # django-stubs signature is pinned to the concrete User model,
            # not AbstractBaseUser, so passing an Account fails mypy for no
            # real reason — the function body is exactly these two lines.
            account.last_login = timezone.now()
            account.save(update_fields=["last_login"])

        chosen = self._chosen_language()
        if chosen is not None and chosen != account.language:
            account.language = chosen
            account.save(update_fields=["language", "updated_at"])

        return data

    def _chosen_language(self) -> str | None:
        """
        ``chosen_language`` from the body: the person's own manual choice in
        the switcher, remembered by the frontend (docs/DECISIONS.md §
        Identity, "Email language"). Read only here, after the credentials
        check, so a failed login writes nothing. Not a declared field: an
        invalid value (unsupported, empty, not a string) is ignored instead
        of failing the login with a 400, since it comes from a cookie that
        may be stale. ``?lang=`` is never read.
        """
        data = self.initial_data
        value = data.get("chosen_language") if isinstance(data, dict) else None
        return value if isinstance(value, str) and value in SUPPORTED_LANGUAGES else None

    # django-stubs types TokenObtainSerializer.get_token()'s `user` param as
    # the module-level AuthUser TypeVar (AbstractBaseUser | TokenUser), not
    # generic per subclass — narrowing to Account here is a real, intended
    # narrowing (this serializer only ever mints tokens for Account), not a
    # Liskov violation in practice. Same known stub friction as
    # `AccountManager`/`User.objects = UserManager()` in accounts/models.py.
    @classmethod
    def get_token(cls, user: Account) -> RefreshToken:  # type: ignore[override]
        """
        Builds the token payload directly rather than calling
        `RefreshToken.for_user()` (the stock `TokenObtainSerializer.
        get_token()` implementation): `RefreshToken` picks up
        `BlacklistMixin.for_user()` via MRO (the `token_blacklist` app is
        installed, config/settings/base.py), which eagerly does
        `OutstandingToken.objects.create(user=user, ...)` —
        `OutstandingToken.user` is a hard FK to `AUTH_USER_MODEL` (`User`),
        so passing an `Account` instance raises `ValueError` at model
        construction. This is a fourth SimpleJWT integration point the
        docs/DECISIONS.md recon didn't surface (it only exercised
        `BlacklistMixin.blacklist()`/`outstand()`, which degrade
        gracefully — see below).

        This reproduces the two lines `Token.for_user()` itself runs
        (`getattr(user, USER_ID_FIELD)`, no `isinstance`/`get_user_model()`
        — the duck-typing the recon did confirm) and nothing else, so it
        loses no real tracking: `outstand()`/`blacklist()` (used by
        refresh/logout) already wrap their own `User.objects.get()` lookup
        in `try`/`except DoesNotExist`, degrading to a `user=None` row when
        the claimed id names no `User` row — so the `OutstandingToken` row
        is simply created lazily on the first `outstand()`/`blacklist()`
        call instead of at mint time, with the same eventual shape.
        """
        user_id = str(getattr(user, api_settings.USER_ID_FIELD))
        token = cls.token_class()
        token[api_settings.USER_ID_CLAIM] = user_id
        token[IDENTITY_MODEL_CLAIM] = ACCOUNT_IDENTITY_MODEL
        # Copied onto the access token by `RefreshToken.access_token`.
        token[SESSION_VERSION_CLAIM] = user.session_version
        return token


class AccountTokenRefreshSerializer(TokenRefreshSerializer):
    """
    Retargets stock `TokenRefreshSerializer.validate()`'s "does the user
    this token names still exist and stay active" check off
    `AUTH_USER_MODEL` (`User`) onto `Account` — the stock lookup,
    unmodified, would either crash (`Account` ids and `User` ids are
    independent sequences; a real `Account` token's `user_id` usually
    names no `User` row at all, so `get_user_model().objects.get(...)`
    raises `DoesNotExist` uncaught) or, worse, silently succeed against an
    unrelated colliding `User`/`Account` row sharing that pk.

    The `identity_model` claim is checked before any pk lookup runs — the
    same collision guard as
    `accounts.authentication.AccountJWTAuthentication.get_user()`, for the
    same reason (docs/DECISIONS.md § Stage 3-R.E). Does not call
    `super().validate()`: that method's pk lookup is exactly what is being
    replaced.

    `RefreshToken.access_token` copies every claim already on the refresh
    token's payload (except `token_type`/`exp`/`jti`/`iat`) onto the new
    access token, and `ROTATE_REFRESH_TOKENS` re-signs the *same* payload
    in place — so `identity_model`, once present on the original refresh
    token, survives onto both the new access token and the rotated refresh
    token with no extra propagation code needed here.
    """

    def validate(self, attrs: dict[str, Any]) -> dict[str, str]:
        refresh = self.token_class(attrs["refresh"])

        if refresh.get(IDENTITY_MODEL_CLAIM) != ACCOUNT_IDENTITY_MODEL:
            raise InvalidToken("Token is missing a valid identity_model claim.")

        try:
            user_id = refresh[api_settings.USER_ID_CLAIM]
        except KeyError as exc:
            raise InvalidToken("Token contained no recognizable user identification") from exc

        try:
            account = Account.objects.get(pk=user_id)
        except Account.DoesNotExist as exc:
            raise exceptions.AuthenticationFailed(
                self.error_messages["no_active_account"], "no_active_account"
            ) from exc

        if not account.is_active:
            raise exceptions.AuthenticationFailed(
                self.error_messages["no_active_account"], "no_active_account"
            )

        # RefreshView turns a TokenError into the same 401 as a forged refresh
        # token. A token that passes carries the account's current value, which
        # the new access token and the rotated refresh token keep.
        if refresh.get(SESSION_VERSION_CLAIM) != account.session_version:
            raise TokenError(_("Token is invalid"))

        data = {"access": str(refresh.access_token)}

        if api_settings.ROTATE_REFRESH_TOKENS:
            if api_settings.BLACKLIST_AFTER_ROTATION:
                try:
                    refresh.blacklist()
                except AttributeError:
                    pass

            refresh.set_jti()
            refresh.set_exp()
            refresh.set_iat()
            refresh.outstand()

            data["refresh"] = str(refresh)

        return data
