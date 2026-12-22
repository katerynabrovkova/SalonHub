from typing import Any

from django import forms
from django.contrib import admin
from django.contrib.auth.password_validation import validate_password
from django.http import HttpRequest

from accounts.models import Account, Customer, User
from core.admin import ProtectedReasonAdminMixin, SalonScopedAdmin, TenantBoundModelForm


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    """
    Bespoke, not django.contrib.auth.admin.UserAdmin — that base class's
    stock forms/fieldsets assume a `username` field, which this project's
    User doesn't have (docs/DECISIONS.md § Stage 3 decisions). Platform
    `User` accounts are created via `createsuperuser` or the Django shell,
    never here (`/api/v1/auth/register/` was removed in Stage 3-R.D.2):
    add is disabled, and `password` is read-only rather than editable —
    Django's default form widget for a plain CharField would let an
    operator overwrite it with a literal string instead of hashing it, a
    well-known admin footgun this sidesteps entirely rather than building a
    full custom creation form for this narrow sub-step.
    """

    list_display = ("email", "is_staff", "is_superuser", "is_active", "email_verified_at")
    list_filter = ("is_staff", "is_superuser", "is_active")
    search_fields = ("email",)
    readonly_fields = ("password", "email_verified_at", "last_login", "date_joined")
    fields = (
        "email",
        "password",
        "is_staff",
        "is_superuser",
        "is_active",
        "email_verified_at",
        "last_login",
        "date_joined",
    )

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False


def _is_linked(customer: Customer) -> bool:
    return Account.unscoped_objects.filter(customer=customer).exists()


@admin.register(Customer)
class CustomerAdmin(ProtectedReasonAdminMixin, SalonScopedAdmin):
    list_display = ("salon", "name", "email", "phone")

    def get_readonly_fields(self, request: HttpRequest, obj: Customer | None = None) -> Any:
        # A linked Customer's email cannot be changed here (docs/DECISIONS.md
        # § Identity): the Account's verified email and the Customer's must
        # not drift apart. An unlinked (guest) Customer's email stays editable.
        readonly = super().get_readonly_fields(request, obj)
        if obj is not None and _is_linked(obj):
            return (*readonly, "email")
        return readonly

    def has_delete_permission(self, request: HttpRequest, obj: Customer | None = None) -> bool:
        # A linked Customer cannot be deleted here: its Account would be
        # silently unlinked (docs/DECISIONS.md § Identity). An unlinked one
        # can, one at a time; get_actions() drops the bulk delete, which
        # would not check the link per row.
        if obj is not None and _is_linked(obj):
            return False
        return super().has_delete_permission(request, obj)

    def get_actions(self, request: HttpRequest) -> Any:
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


class AccountAdminAddForm(TenantBoundModelForm):
    """
    First-admin provisioning form (docs/DECISIONS.md § Stage 3-R.D.1).
    Mirrors django.contrib.auth.forms.UserCreationForm: `password1` /
    `password2` are declared form fields, deliberately NOT in Meta.fields,
    so ModelForm's construct_instance never writes the raw value onto
    `Account.password`. The only assignment to `account.password` is
    `set_password()` in save() below — that is what guarantees the row
    stores a hash, never the literal.

    Deliberately does not route through AccountManager.create_account: the
    admin add lifecycle needs save(commit=False) semantics and instance/pk
    propagation into LogEntry / the post-add redirect, and Django's own
    UserAdmin hashes in the form rather than the manager. Parity with
    create_account (full-lowercase email, validate_password) is kept
    explicitly here instead.

    No `customer` field: the Account -> Customer link is created only by
    email verification (docs/DECISIONS.md § Identity).
    """

    password1 = forms.CharField(
        label="Password", widget=forms.PasswordInput, validators=[validate_password]
    )
    password2 = forms.CharField(label="Password confirmation", widget=forms.PasswordInput)

    class Meta:
        model = Account
        fields = ("salon", "email", "role", "is_active")

    def clean_email(self) -> str:
        # Full lowercase, matching AccountManager.create_account so an
        # admin-created and an API-registered account collide identically
        # at (salon, email).
        return self.cleaned_data["email"].strip().lower()

    def clean_password2(self) -> Any:
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")
        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("The two password fields didn't match.")
        return password2

    def save(self, commit: bool = True) -> Account:
        account = super().save(commit=False)
        account.set_password(self.cleaned_data["password1"])
        if commit:
            account.save()
        return account


@admin.register(Account)
class AccountAdmin(SalonScopedAdmin):
    """
    Per-salon login (docs/DECISIONS.md § Stage 3-R.D.1). SalonScopedAdmin,
    not plain ModelAdmin: `Account.objects` (AccountManager) raises
    TenantContextMissingError with no tenant bound, which every admin
    request is — the base class routes the changelist and FK dropdowns
    through `unscoped_objects` instead.

    Add is enabled (unlike UserAdmin): creating a salon's first admin
    Account here is the whole point of this step. `password` is read-only
    on the change form, so no admin path can overwrite a stored hash with
    a plaintext literal; the add form (AccountAdminAddForm) is the only
    creation path and always hashes.
    """

    add_form = AccountAdminAddForm

    list_display = ("email", "language", "salon", "role", "is_active", "email_verified_at")
    list_filter = ("salon", "role", "is_active")
    search_fields = ("email",)
    # `language` is read-only: it changes only by the account holder's own
    # choice (docs/DECISIONS.md § Identity, "Email language").
    readonly_fields = (
        "language",
        "password",
        "last_login",
        "email_verified_at",
        "created_at",
        "updated_at",
    )

    add_fieldsets = (
        (
            None,
            {
                "fields": (
                    "salon",
                    "email",
                    "role",
                    "is_active",
                    "password1",
                    "password2",
                )
            },
        ),
    )
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "salon",
                    "email",
                    "language",
                    "role",
                    "customer",
                    "is_active",
                    "email_verified_at",
                    "password",
                    "last_login",
                    "created_at",
                    "updated_at",
                )
            },
        ),
    )

    def get_form(
        self,
        request: HttpRequest,
        obj: Account | None = None,
        change: bool = False,
        **kwargs: Any,
    ) -> Any:
        if obj is None:
            kwargs["form"] = self.add_form
        return super().get_form(request, obj, change=change, **kwargs)

    def get_fieldsets(self, request: HttpRequest, obj: Account | None = None) -> Any:
        if obj is None:
            return self.add_fieldsets
        return super().get_fieldsets(request, obj)

    def get_readonly_fields(self, request: HttpRequest, obj: Account | None = None) -> Any:
        # Email is read-only on the change page only: an edit here would
        # skip lowercasing and keep email_verified_at, breaking "verified
        # means the current email is proven". A client changes their own
        # email through item 8 (docs/DECISIONS.md § "Email normalization and
        # admin email lock (before item 8)", point 2).
        # The Customer link is read-only too: it is created only by email
        # verification (docs/DECISIONS.md § Identity).
        readonly = super().get_readonly_fields(request, obj)
        if obj is None:
            return readonly
        return (*readonly, "email", "customer")

    def has_delete_permission(self, request: HttpRequest, obj: Account | None = None) -> bool:
        # No delete view and no "delete selected" action: a deleted Account
        # would leave its Customer for a new registration to claim at
        # verification. Operators deactivate (`is_active`) instead; real
        # deletion with anonymisation is the self-service account deletion
        # (docs/DECISIONS.md § Identity).
        return False
