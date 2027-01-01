"""Single email/telephone login form backed by the existing allauth flow."""
from allauth.account.adapter import get_adapter
from allauth.account.forms import LoginForm
from django import forms
from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db.models import F, Value
from django.db.models.functions import Replace

from .models import ProfileType, User
from .phone_login import PHONE_SEPARATORS, normalize_phone_login, phone_storage_variants


INVALID_LOGIN = "Identifiant ou mot de passe incorrect."


def resolve_phone_account(canonical):
    """Return (pk, email) only for an unambiguous client/employee number.

    Check all accounts, including inactive/privileged ones, before testing
    eligibility. Never choose the first account when a number is shared.
    Normalize legacy formatting in SQL, without exposing all phone numbers
    to Python, changing stored values, or requiring a database migration.
    """
    if not canonical:
        return None
    compact = F("telephone")
    for character in PHONE_SEPARATORS:
        compact = Replace(compact, Value(character), Value(""))
    rows = list(
        User.objects.annotate(compact_phone=compact)
        .filter(compact_phone__in=phone_storage_variants(canonical))
        .order_by("pk")
        .values_list(
            "pk", "email", "profile__type", "profile__is_blocked",
            "is_staff", "is_superuser",
        )[:2]
    )
    if len(rows) != 1:
        return None
    pk, email, profile_type, blocked, staff, superuser = rows[0]
    if (
        not email or profile_type not in (ProfileType.USER, ProfileType.AGENT)
        or blocked or staff or superuser
    ):
        return None
    return pk, email


class EmailOrPhoneLoginForm(LoginForm):
    """Resolve phone aliases to their account email before allauth authenticates."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Keep the original POST field name, password, remember-me, and
        # allauth login flow. An EmailInput rejects telephone numbers in browsers.
        self.fields["login"] = forms.CharField(
            label="E-mail ou numéro de téléphone",
            max_length=254,
            widget=forms.TextInput(attrs={
                "placeholder": "E-mail ou téléphone",
                "autocomplete": "username",
                "autocapitalize": "none",
                "spellcheck": "false",
            }),
        )
        self._resolved_email = None
        self._phone_account_pk = None

    def clean_login(self):
        value = super().clean_login()
        if "@" in value:
            # Preserve email validation from the original EmailField.
            validate_email(value)
        return value

    def user_credentials(self):
        credentials = super().user_credentials()
        if self._resolved_email is not None:
            # Using the real email also shares allauth's per-account password
            # attempt limit between the email and all phone representations.
            credentials["email"] = self._resolved_email
        return credentials

    def clean(self):
        if self._errors:
            return super().clean()

        login = self.cleaned_data["login"]
        if "@" not in login:
            canonical = normalize_phone_login(login)
            account = resolve_phone_account(canonical)
            if account is None:
                # Unknown, malformed, privileged and shared phone identifiers
                # all fail alike. Apply allauth's IP/key attempt limits even
                # when we cannot safely map the identifier to an email.
                adapter = get_adapter(self.request)
                key = "telephone:" + (canonical or "invalid")
                adapter.pre_authenticate(
                    self.request, email=key, password=self.cleaned_data["password"]
                )
                make_password(self.cleaned_data["password"])
                adapter.authentication_failed(self.request, email=key)
                raise ValidationError(INVALID_LOGIN, code="invalid_login")
            self._phone_account_pk, self._resolved_email = account

        try:
            cleaned = super().clean()
        except ValidationError as exc:
            if getattr(exc, "code", None) == "email_password_mismatch":
                raise ValidationError(INVALID_LOGIN, code="invalid_login") from exc
            # In particular, do not swallow allauth's rate-limit errors.
            raise

        # Never accept a different account due to a legacy secondary-email
        # conflict in an authentication backend. The inherited login method
        # still handles inactivity, session, signals and redirect as before.
        if self._phone_account_pk is not None and (
            self.user is None or self.user.pk != self._phone_account_pk
        ):
            self.user = None
            raise ValidationError(INVALID_LOGIN, code="invalid_login")
        return cleaned
