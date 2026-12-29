from django.contrib.auth.models import AnonymousUser
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory, TestCase

from accounts.models import User
from accounts.models import ProfileType
from enterprises.middleware import ACTIVE_ENTERPRISE_SESSION_KEY, resolve_active_enterprise
from enterprises.models import Enterprise, EnterpriseMembership


class ActiveEnterpriseResolutionTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def create_user(self, email="member@example.com", **extra):
        values = {
            "password": "pass1234",
            "first_name": "Jean",
            "last_name": "Member",
            "telephone": "00000000",
            "nif_or_cin": email.split("@")[0].upper(),
        }
        values.update(extra)
        return User.objects.create_user(email=email, **values)

    def request_for(self, user):
        request = self.factory.get("/")
        SessionMiddleware(lambda current_request: None).process_request(request)
        request.session.save()
        request.user = user
        return request

    def make_enterprise(self, slug, **extra):
        values = {
            "legal_name": slug.title(),
            "display_name": slug.title(),
            "slug": slug,
        }
        values.update(extra)
        return Enterprise.objects.create(**values)

    def test_single_active_membership_is_selected_and_stored(self):
        user = self.create_user()
        enterprise = self.make_enterprise("alpha")
        membership = EnterpriseMembership.objects.create(
            enterprise=enterprise, user=user, role=EnterpriseMembership.Role.CLIENT
        )
        request = self.request_for(user)

        resolved_enterprise, resolved_membership = resolve_active_enterprise(request)

        self.assertEqual(resolved_enterprise, enterprise)
        self.assertEqual(resolved_membership, membership)
        self.assertEqual(request.session[ACTIVE_ENTERPRISE_SESSION_KEY], enterprise.pk)

    def test_valid_session_selects_requested_membership(self):
        user = self.create_user()
        first = self.make_enterprise("alpha")
        second = self.make_enterprise("beta")
        EnterpriseMembership.objects.create(
            enterprise=first, user=user, role=EnterpriseMembership.Role.CLIENT
        )
        second_membership = EnterpriseMembership.objects.create(
            enterprise=second, user=user, role=EnterpriseMembership.Role.ACCOUNTANT
        )
        request = self.request_for(user)
        request.session[ACTIVE_ENTERPRISE_SESSION_KEY] = second.pk

        enterprise, membership = resolve_active_enterprise(request)

        self.assertEqual(enterprise, second)
        self.assertEqual(membership, second_membership)

    def test_stale_or_foreign_session_falls_back_to_first_membership(self):
        user = self.create_user()
        own = self.make_enterprise("alpha")
        foreign = self.make_enterprise("beta")
        own_membership = EnterpriseMembership.objects.create(
            enterprise=own, user=user, role=EnterpriseMembership.Role.CLIENT
        )
        request = self.request_for(user)
        request.session[ACTIVE_ENTERPRISE_SESSION_KEY] = foreign.pk

        enterprise, membership = resolve_active_enterprise(request)

        self.assertEqual(enterprise, own)
        self.assertEqual(membership, own_membership)
        self.assertEqual(request.session[ACTIVE_ENTERPRISE_SESSION_KEY], own.pk)

    def test_inactive_membership_and_enterprise_are_not_selected(self):
        user = self.create_user()
        inactive_member_enterprise = self.make_enterprise("alpha")
        inactive_enterprise = self.make_enterprise("beta", is_active=False)
        EnterpriseMembership.objects.create(
            enterprise=inactive_member_enterprise,
            user=user,
            role=EnterpriseMembership.Role.CLIENT,
            is_active=False,
        )
        EnterpriseMembership.objects.create(
            enterprise=inactive_enterprise,
            user=user,
            role=EnterpriseMembership.Role.CLIENT,
        )
        request = self.request_for(user)
        request.session[ACTIVE_ENTERPRISE_SESSION_KEY] = inactive_enterprise.pk

        enterprise, membership = resolve_active_enterprise(request)

        self.assertIsNone(enterprise)
        self.assertIsNone(membership)
        self.assertNotIn(ACTIVE_ENTERPRISE_SESSION_KEY, request.session)

    def test_anonymous_request_has_no_active_enterprise(self):
        request = self.request_for(AnonymousUser())

        enterprise, membership = resolve_active_enterprise(request)

        self.assertIsNone(enterprise)
        self.assertIsNone(membership)

    def test_platform_superadmin_without_membership_uses_default(self):
        user = self.create_user("root@example.com", is_staff=True, is_superuser=True)
        default = Enterprise.get_default()
        request = self.request_for(user)

        enterprise, membership = resolve_active_enterprise(request)

        self.assertEqual(enterprise, default)
        self.assertIsNone(membership)
        self.assertEqual(request.session[ACTIVE_ENTERPRISE_SESSION_KEY], default.pk)

    def test_platform_superadmin_session_can_select_any_active_enterprise(self):
        user = self.create_user("root-select@example.com", is_staff=True, is_superuser=True)
        selected = self.make_enterprise("selected")
        request = self.request_for(user)
        request.session[ACTIVE_ENTERPRISE_SESSION_KEY] = selected.pk

        enterprise, membership = resolve_active_enterprise(request)

        self.assertEqual(enterprise, selected)
        self.assertIsNone(membership)

    def test_legacy_admin_without_membership_uses_default_during_migration(self):
        user = self.create_user("legacy-admin@example.com", is_staff=True)
        user.profile.type = ProfileType.ADMIN
        user.profile.save(update_fields=["type"])
        default = Enterprise.get_default()
        request = self.request_for(user)

        enterprise, membership = resolve_active_enterprise(request)

        self.assertEqual(enterprise, default)
        self.assertEqual(membership.role, EnterpriseMembership.Role.ADMIN)

