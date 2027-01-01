"""Regression tests for WebAuthn origin and credential ownership."""
import json
from types import SimpleNamespace

from django.test import RequestFactory, TestCase, override_settings

from accounts.models import User, BiometricCredential
from accounts.views import _webauthn_server, _store_biometric_credential, biometric_register_begin


@override_settings(
    WEBAUTHN_RP_ID=None,
    ALLOWED_HOSTS=["localhost", "127.0.0.1", "wallet.example.test"],
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class WebAuthnDeviceTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.first = User.objects.create_user(
            email="webauthn-one@example.com", password="test-only",
            telephone="36671234", nif_or_cin="TEST-ONE",
        )
        self.second = User.objects.create_user(
            email="webauthn-two@example.com", password="test-only",
            telephone="36671235", nif_or_cin="TEST-TWO",
        )

    def test_localhost_and_https_origins(self):
        for host, secure in (("localhost:8000", False), ("wallet.example.test", True)):
            with self.subTest(host=host):
                request = self.factory.get("/", HTTP_HOST=host, secure=secure)
                self.assertIsNotNone(_webauthn_server(request))
        with self.assertRaises(ValueError):
            _webauthn_server(self.factory.get("/", HTTP_HOST="127.0.0.1:8000"))

    def test_registration_supports_external_authenticator_and_requires_uv(self):
        request = self.factory.post("/", HTTP_HOST="localhost:8000")
        request.user = self.first
        request.session = {}
        response = biometric_register_begin(request)
        self.assertEqual(response.status_code, 200)
        selection = json.loads(response.content)["options"]["publicKey"]["authenticatorSelection"]
        self.assertEqual(selection["userVerification"], "required")
        self.assertIsNone(selection.get("authenticatorAttachment"))

    def test_existing_credential_cannot_be_reassigned(self):
        verified = SimpleNamespace(
            credential_data=SimpleNamespace(
                credential_id=b"synthetic-credential-not-a-real-key",
                public_key={1: 2, 3: -7},
            ),
            counter=0,
        )
        _store_biometric_credential(self.first, verified, "Test")
        with self.assertRaises(ValueError):
            _store_biometric_credential(self.second, verified, "Another")
        self.assertEqual(BiometricCredential.objects.get().user_id, self.first.pk)
