from django.contrib.auth import SESSION_KEY
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from accounts.login_forms import EmailOrPhoneLoginForm, INVALID_LOGIN
from accounts.models import ProfileType, User
from accounts.phone_login import normalize_phone_login, phone_storage_variants


class PhoneIdentifierTests(SimpleTestCase):
    def test_haitian_formats(self):
        for value in (
            "3667 1234", "3667-1234", "(509) 3667-1234",
            "50936671234", "+509 3667 1234", "0050936671234",
            "+509\u00a03667\u202f1234",
        ):
            with self.subTest(value=value):
                self.assertEqual(normalize_phone_login(value), "+50936671234")
        self.assertEqual(
            set(phone_storage_variants("+50936671234")),
            {"+50936671234", "0050936671234", "50936671234", "36671234"},
        )

    def test_international_formats_and_invalid_values(self):
        self.assertEqual(normalize_phone_login("+1 (202) 555-0101"), "+12025550101")
        self.assertEqual(normalize_phone_login("0012025550101"), "+12025550101")
        for value in ("", "3667", "hello", "+5093667123", "+509366712345",
                      "3667-1234 ext 1", "++50936671234", "36/67/1234"):
            with self.subTest(value=value):
                self.assertIsNone(normalize_phone_login(value))


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    ACCOUNT_RATE_LIMITS={"login_failed": "5/300s/key,10/m/ip"},
)
class EmailOrPhoneLoginTests(TestCase):
    password = "test-password-for-login-only"

    def setUp(self):
        cache.clear()
        self.url = reverse("account_login")
        self.customer = self.make_account(
            "customer-login@example.com", "+509 3667-1234"
        )
        self.employee = self.make_account(
            "employee-login@example.com", "509.3777.1234", ProfileType.AGENT
        )

    def tearDown(self):
        cache.clear()

    def make_account(self, email, telephone, role=ProfileType.USER, **extra):
        user = User.objects.create_user(
            email=email, password=self.password, telephone=telephone,
            nif_or_cin="TEST-LOGIN", **extra,
        )
        user.profile.type = role
        user.profile.save(update_fields=["type"])
        return user

    def login(self, identifier, password=None):
        return self.client.post(
            self.url,
            {"login": identifier, "password": self.password if password is None else password},
        )

    def assert_authenticated(self, response, user):
        self.assertEqual(response.status_code, 302)
        self.assertEqual(str(self.client.session.get(SESSION_KEY)), str(user.pk))
        self.assertEqual(response.url, reverse("home"))
        self.client.logout()

    def assert_not_authenticated(self, response, generic=False):
        self.assertNotIn(SESSION_KEY, self.client.session)
        if generic:
            self.assertContains(response, INVALID_LOGIN)

    def test_form_accepts_both_identifiers_in_one_text_field(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        self.assertIsInstance(form, EmailOrPhoneLoginForm)
        self.assertEqual(form.fields["login"].widget.input_type, "text")
        self.assertContains(response, "E-mail ou numéro de téléphone")

    def test_customer_email_and_phone_use_same_account(self):
        for identifier in (self.customer.email, "36671234", "+509 3667-1234", "0050936671234"):
            with self.subTest(identifier=identifier):
                self.assert_authenticated(self.login(identifier), self.customer)

    def test_employee_can_use_email_and_phone(self):
        self.assert_authenticated(self.login(self.employee.email), self.employee)
        self.assert_authenticated(self.login("3777-1234"), self.employee)

    def test_wrong_password_and_unknown_number(self):
        self.assert_not_authenticated(self.login("36671234", "wrong"), generic=True)
        self.assert_not_authenticated(self.login("49991234"), generic=True)

    def test_duplicate_number_is_rejected_even_if_other_account_is_inactive(self):
        self.make_account("duplicate@example.com", "(509) 36671234", is_active=False)
        self.assert_not_authenticated(self.login("36671234"), generic=True)
        self.assert_authenticated(self.login(self.customer.email), self.customer)

    def test_inactive_customer_stays_inactive(self):
        self.customer.is_active = False
        self.customer.save(update_fields=["is_active"])
        self.assert_not_authenticated(self.login("36671234"))

    def test_blocked_customer_is_not_allowed_by_phone(self):
        self.customer.profile.is_blocked = True
        self.customer.profile.save(update_fields=["is_blocked"])
        self.assert_not_authenticated(self.login("36671234"), generic=True)

    def test_admin_remains_email_only(self):
        admin = self.make_account(
            "admin-login@example.com", "+509 3888-1234",
            ProfileType.ADMIN, is_staff=True,
        )
        self.assert_not_authenticated(self.login("38881234"), generic=True)
        response = self.login(admin.email)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(str(self.client.session.get(SESSION_KEY)), str(admin.pk))
        self.assertEqual(response.url, reverse("admin_space"))

    @override_settings(ACCOUNT_RATE_LIMITS={"login_failed": "2/300s/key"})
    def test_phone_and_email_share_password_attempt_limit(self):
        self.assert_not_authenticated(self.login("36671234", "wrong"))
        self.assert_not_authenticated(self.login(self.customer.email, "wrong"))
        # The correct password must still be refused until the rate limit expires.
        self.assert_not_authenticated(self.login("+50936671234"))
