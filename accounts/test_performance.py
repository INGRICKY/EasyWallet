"""Regression tests for read-only dashboard and notification optimizations."""
from decimal import Decimal
from unittest.mock import patch

from django.test import RequestFactory, TestCase
from django.utils import timezone

from accounts.context_processors import get_notifications_count
from accounts.models import ProfileType, User
from accounts.views import admin_space_view
from savings.models import (
    AgentPayroll, PayrollEntry, PayrollEventType, PayrollRole, SavingAccount,
    SavingPlans, Status, TansactionType, Transaction, UserFee,
)


class PerformanceReadTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client_user = User.objects.create_user(
            email="perf-client@example.com", password="test-only-password",
            telephone="00000000", nif_or_cin="PERF-CLIENT",
        )
        cls.agent = User.objects.create_user(
            email="perf-agent@example.com", password="test-only-password",
            telephone="00000001", nif_or_cin="PERF-AGENT",
        )
        cls.client_user.profile.type = ProfileType.USER
        cls.client_user.profile.save(update_fields=["type"])
        cls.agent.profile.type = ProfileType.AGENT
        cls.agent.profile.save(update_fields=["type"])

    def make_transaction(self, kind, status, payload):
        return Transaction.objects.create(
            user=self.client_user, type=kind, status=status, meta_data=payload
        )

    def test_notification_counts_keep_numeric_and_string_withdrawal_ids(self):
        pk = self.client_user.pk
        for value in (pk, str(pk)):
            self.make_transaction(TansactionType.WITHDRAWAL, Status.PENDING,
                                  {"withdrawal_dict": {"user": value}})
            self.make_transaction(TansactionType.WITHDRAWAL, Status.WAITING_VALIDATION,
                                  {"withdrawal_dict": {"agent": value}})
        self.make_transaction(TansactionType.WITHDRAWAL, Status.COMPLETE,
                              {"withdrawal_dict": {"user": pk}})
        self.make_transaction(TansactionType.WITHDRAWAL, Status.PENDING,
                              {"withdrawal_dict": {"user": self.agent.pk}})
        self.make_transaction(TansactionType.TRANSFER, Status.PENDING,
                              {"transfer_dict": {"send_user": pk}})
        self.make_transaction(TansactionType.TRANSFER, Status.PENDING,
                              {"transfer_dict": {"send_user": str(pk)}})
        # The original implementation counts both matching payloads here.
        self.make_transaction(TansactionType.WITHDRAWAL, Status.PENDING,
                              {"withdrawal_dict": {"user": pk},
                               "transfer_dict": {"send_user": pk}})
        self.make_transaction(TansactionType.DEPOSIT, Status.WAITING_VALIDATION,
                              {"withdrawal_dict": {"agent": pk}})
        request = RequestFactory().get("/")
        request.user = self.client_user
        # No plans exist: one notification aggregate, one plans query, one sum.
        with self.assertNumQueries(3):
            result = get_notifications_count(request)
        self.assertEqual(result["withdrawal_transactions_count"], 5)
        self.assertEqual(result["agent_withdrawal_notifications_count"], 2)
        self.assertEqual(result["user_solde"], 0)

    def make_dashboard_data(self):
        regular = SavingPlans.objects.create(
            user=self.client_user, savings_type="regular", period=30,
            amount=5, balance=125, is_active=True,
        )
        SavingPlans.objects.create(
            user=self.agent, savings_type="irregular", period=30,
            amount=5, balance=75,
        )
        SavingAccount.objects.update_or_create(
            user=self.client_user, defaults={"amount": 40}
        )
        AgentPayroll.objects.create(agent=self.agent, amount=Decimal("17.50"))
        self.make_transaction(TansactionType.AGENT_REQUEST, Status.PENDING, {})
        self.make_transaction(TansactionType.DEPOSIT, Status.WAITING_VALIDATION, {})
        self.make_transaction(TansactionType.AGENT_REQUEST, Status.COMPLETE, {})
        return regular

    def dashboard(self):
        request = RequestFactory().get("/admin-space/")
        request.user = self.client_user
        # Measure only the view's eager queries; the template's recent
        # transactions and context processors are deliberately excluded.
        with patch("accounts.views.render", side_effect=lambda r, t, c: c):
            with self.assertNumQueries(7):
                return admin_space_view(request)

    def test_dashboard_counts_sums_and_admin_commission(self):
        regular = self.make_dashboard_data()
        for role, amount in ((PayrollRole.ADMIN, "12.50"), (PayrollRole.AGENT, "6.00")):
            PayrollEntry.objects.create(
                user=self.agent, plan=regular, role=role,
                event_type=PayrollEventType.DEPOSIT, payroll_amount=Decimal(amount),
            )
        context = self.dashboard()
        for key, expected in {
            "total_users": 1, "total_agents": 1, "total_saving_plans": 2,
            "active_saving_plans": 1, "regular_saving_plans": 1,
            "irregular_saving_plans": 1, "pending_agent_requests": 1,
            "pending_transactions": 2, "total_savings_balance": 200,
            "total_account_balance": 40, "total_agent_fees": 0,
            "generated_payroll_amount": Decimal("17.50"),
            "today_admin_gain": Decimal("12.50"), "week_admin_gain": Decimal("12.50"),
        }.items():
            self.assertEqual(context[key], expected, key)

    def test_dashboard_book_fee_date_filters(self):
        regular = self.make_dashboard_data()
        other = SavingPlans.objects.get(user=self.agent)
        # These synthetic read-only fixtures must not credit a real pocket.
        current, old = UserFee.objects.bulk_create([
            UserFee(agent=self.agent, plan=regular, amount=9),
            UserFee(agent=self.agent, plan=other, amount=4),
        ])
        UserFee.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - timezone.timedelta(days=14)
        )
        context = self.dashboard()
        self.assertEqual(context["today_admin_gain"], 9)
        self.assertEqual(context["week_admin_gain"], 9)
        self.assertEqual(context["total_agent_fees"], 13)
