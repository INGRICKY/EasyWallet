from django.test import RequestFactory, TestCase
from django.urls import reverse

from accounts.models import ChatMessage, ProfileType, User, UserCode
from agent.models import AgentInfo, Status as AgentStatus
from savings.models import (
    AgentPayroll,
    Deposit,
    PayrollEntry,
    PayrollEventType,
    PayrollRole,
    Pocket,
    PocketAdmin,
    SavingAccount,
    SavingPlans,
    Status,
    TansactionType,
    Transaction,
    UserFee,
)
from savings.views import parse_selected_days_from_request


class WithdrawalFlowTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def create_user(self, email, password="pass1234", **extra_fields):
        defaults = {
            "first_name": "Test",
            "last_name": "User",
            "telephone": "00000000",
            "nif_or_cin": email.split("@")[0].upper(),
        }
        defaults.update(extra_fields)
        return User.objects.create_user(email=email, password=password, **defaults)

    def test_agent_code_is_generated_automatically(self):
        agent_user = self.create_user("agent@example.com")
        agent_info = AgentInfo.objects.create(user=agent_user, status=AgentStatus.COMPLETE)
        self.assertEqual(agent_info.agent_code, f"AGT-{agent_user.id:06d}")

    def test_parse_selected_days_supports_list_and_payload(self):
        request = self.factory.post("/fake", {"selected_days[]": ["1", "3", "5"]})
        self.assertEqual(parse_selected_days_from_request(request), [1, 3, 5])

        request = self.factory.post("/fake", {"selected_days_payload": "[2,4]"})
        self.assertEqual(parse_selected_days_from_request(request), [2, 4])

    def test_api_agent_lookup_returns_agent_information(self):
        requester = self.create_user("user@example.com")
        admin_user = self.create_user("admin@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])

        agent_user = self.create_user("agent@example.com", first_name="Agent", last_name="Valide")
        agent_user.profile.type = ProfileType.AGENT
        agent_user.profile.save(update_fields=["type"])

        agent_info = AgentInfo.objects.create(user=agent_user, status=AgentStatus.COMPLETE)
        Pocket.objects.create(admin_user=admin_user, agent=agent_user, amount=500)

        self.client.force_login(requester)
        response = self.client.get(reverse("api_agent_lookup"), {"agent_code": agent_info.agent_code})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["agent_code"], agent_info.agent_code)
        self.assertEqual(payload["agent_id"], agent_user.id)

    def test_middleware_blocks_user_access_to_agent_only_deposit_route(self):
        regular_user = self.create_user("regular@example.com")
        regular_user.profile.type = ProfileType.USER
        regular_user.profile.save(update_fields=["type"])

        self.client.force_login(regular_user)
        response = self.client.get(reverse("deposit_create"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("account_login"), response["Location"])

    def test_middleware_blocks_route_based_section_without_path_fallback(self):
        current_user = self.create_user("limited@example.com")
        other_user = self.create_user("other@example.com")
        profile = current_user.profile
        profile.type = ProfileType.USER
        profile.set_custom_access_sections(["home"])
        profile.save(update_fields=["type", "uses_custom_access", "access_sections"])

        self.client.force_login(current_user)
        response = self.client.get(reverse("chat_messages_api", args=[other_user.id]))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], reverse("home"))

    def test_fund_pocket_reuses_existing_agent_pocket_created_by_another_admin(self):
        owner_admin = self.create_user("owner-admin@example.com")
        owner_admin.profile.type = ProfileType.ADMIN
        owner_admin.profile.save(update_fields=["type"])

        funding_admin = self.create_user("funding-admin@example.com")
        funding_admin.profile.type = ProfileType.ADMIN
        funding_admin.profile.save(update_fields=["type"])

        agent_user = self.create_user("agent-pocket@example.com")
        agent_user.profile.type = ProfileType.AGENT
        agent_user.profile.save(update_fields=["type"])

        pocket = Pocket.objects.create(admin_user=owner_admin, agent=agent_user, amount=500)

        self.client.force_login(funding_admin)
        response = self.client.post(
            reverse("fund_pocket"),
            {"agent_pocket": agent_user.id, "amount": "125"},
        )

        pocket.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(pocket.amount, 625)
        self.assertEqual(pocket.admin_user, owner_admin)

    def test_pay_plan_book_activates_plan_and_creates_activation_payroll_entries(self):
        admin_user = self.create_user("admin-system@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])
        admin_pocket = PocketAdmin.objects.create(user=admin_user, amount=0)

        agent_user = self.create_user("agent-activation@example.com")
        agent_user.profile.type = ProfileType.AGENT
        agent_user.profile.save(update_fields=["type"])

        plan_owner = self.create_user("plan-owner@example.com")
        owner_account = SavingAccount.objects.create(user=plan_owner, amount=250)
        plan = SavingPlans.objects.create(
            user=plan_owner,
            plan_type="Plan test",
            savings_type="regular",
            period=30,
            amount=10,
            book_price=100,
            agent_activation_payroll_percentage=10,
            admin_activation_payroll_percentage=5,
            is_active=False,
        )

        self.client.force_login(agent_user)
        response = self.client.post(
            reverse("pay_plan_book"),
            {"selected_user": plan_owner.id, "plan": plan.id},
        )

        plan.refresh_from_db()
        owner_account.refresh_from_db()
        admin_pocket.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(plan.is_active)
        self.assertTrue(UserFee.objects.filter(plan=plan).exists())
        self.assertEqual(owner_account.amount, 150)
        self.assertEqual(admin_pocket.amount, 105)

        agent_entry = PayrollEntry.objects.get(
            plan=plan,
            role=PayrollRole.AGENT,
            event_type=PayrollEventType.BOOK_ACTIVATION,
            user=agent_user,
        )
        admin_entry = PayrollEntry.objects.get(
            plan=plan,
            role=PayrollRole.ADMIN,
            event_type=PayrollEventType.BOOK_ACTIVATION,
            user=admin_user,
        )
        self.assertEqual(agent_entry.payroll_amount, 10)
        self.assertEqual(admin_entry.payroll_amount, 5)

    def test_deposit_create_adds_admin_commission_immediately_to_admin_pocket(self):
        admin_user = self.create_user("admin-commission@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])
        admin_pocket = PocketAdmin.objects.create(user=admin_user, amount=0)

        agent_user = self.create_user("agent-commission@example.com")
        agent_user.profile.type = ProfileType.AGENT
        agent_user.profile.save(update_fields=["type"])
        pocket = Pocket.objects.create(admin_user=admin_user, agent=agent_user, amount=120)

        plan_owner = self.create_user("owner-commission@example.com")
        SavingAccount.objects.create(user=plan_owner, amount=0)
        plan = SavingPlans.objects.create(
            user=plan_owner,
            plan_type="Plan commission depot",
            savings_type="regular",
            period=30,
            amount=20,
            book_price=0,
            admin_deposit_payroll_percentage=10,
            is_active=True,
        )

        self.client.force_login(agent_user)
        response = self.client.post(
            reverse("deposit_create"),
            {
                "selected_user": plan_owner.id,
                "plan": plan.id,
                "payment_mode": "recharge",
                "amount": "20",
                "payment_times": "1",
            },
        )

        admin_pocket.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(admin_pocket.amount, 2)
        self.assertTrue(
            PayrollEntry.objects.filter(
                plan=plan,
                role=PayrollRole.ADMIN,
                event_type=PayrollEventType.DEPOSIT,
                user=admin_user,
                payroll_amount=2,
            ).exists()
        )

    def test_generate_payroll_does_not_create_employee_pocket(self):
        from admins.views import _credit_payroll_to_agent

        admin_user = self.create_user("admin-payroll@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])
        PocketAdmin.objects.create(user=admin_user, amount=0)

        agent_user = self.create_user("agent-payroll@example.com")
        agent_user.profile.type = ProfileType.AGENT
        agent_user.profile.save(update_fields=["type"])

        plan_owner = self.create_user("owner-payroll@example.com")
        plan = SavingPlans.objects.create(
            user=plan_owner,
            plan_type="Plan payroll",
            savings_type="regular",
            period=30,
            amount=10,
            book_price=0,
            is_active=True,
        )
        PayrollEntry.objects.create(
            user=agent_user,
            role=PayrollRole.AGENT,
            event_type=PayrollEventType.DEPOSIT,
            plan=plan,
            source_user=agent_user,
            base_amount=100,
            payroll_percentage=10,
            payroll_amount=10,
        )
        payroll = AgentPayroll.objects.create(
            agent=agent_user,
            admin_user=admin_user,
            activation_count=1,
            amount=10,
        )

        _credit_payroll_to_agent(payroll, actor_user=admin_user)
        payroll.refresh_from_db()
        self.assertTrue(payroll.credited_to_agent)
        self.assertFalse(Pocket.objects.filter(agent=agent_user).exists())

        _credit_payroll_to_agent(payroll, actor_user=admin_user)
        payroll.refresh_from_db()
        self.assertFalse(Pocket.objects.filter(agent=agent_user).exists())

    def test_pay_plan_book_rejects_when_user_balance_is_insufficient(self):
        admin_user = self.create_user("admin-balance@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])
        PocketAdmin.objects.create(user=admin_user, amount=0)

        agent_user = self.create_user("agent-balance@example.com")
        agent_user.profile.type = ProfileType.AGENT
        agent_user.profile.save(update_fields=["type"])

        plan_owner = self.create_user("owner-balance@example.com")
        SavingAccount.objects.create(user=plan_owner, amount=20)
        plan = SavingPlans.objects.create(
            user=plan_owner,
            plan_type="Plan carnet",
            savings_type="regular",
            period=30,
            amount=10,
            book_price=100,
            is_active=False,
        )

        self.client.force_login(agent_user)
        response = self.client.post(
            reverse("pay_plan_book"),
            {"selected_user": plan_owner.id, "plan": plan.id},
        )

        plan.refresh_from_db()
        self.assertEqual(response.status_code, 400)
        self.assertFalse(plan.is_active)
        self.assertFalse(UserFee.objects.filter(plan=plan).exists())

    def test_deposit_create_recharge_one_day_succeeds_for_active_plan(self):
        admin_user = self.create_user("admin-pocket@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])

        agent_user = self.create_user("agent-recharge@example.com")
        agent_user.profile.type = ProfileType.AGENT
        agent_user.profile.save(update_fields=["type"])
        pocket = Pocket.objects.create(admin_user=admin_user, agent=agent_user, amount=120)

        plan_owner = self.create_user("owner-recharge@example.com")
        plan = SavingPlans.objects.create(
            user=plan_owner,
            plan_type="Plan recharge",
            savings_type="regular",
            period=30,
            amount=10,
            book_price=0,
            is_active=True,
        )
        SavingAccount.objects.create(user=plan_owner, amount=0)

        self.client.force_login(agent_user)
        response = self.client.post(
            reverse("deposit_create"),
            {
                "selected_user": plan_owner.id,
                "plan": plan.id,
                "payment_mode": "recharge",
                "amount": "10",
                "payment_times": "1",
            },
        )

        plan.refresh_from_db()
        pocket.refresh_from_db()
        owner_account = SavingAccount.objects.get(user=plan_owner)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(owner_account.amount, 10)
        self.assertEqual(pocket.amount, 110)
        self.assertEqual(plan.balance, 10)
        messages = ChatMessage.objects.filter(
            recipient__in=[plan_owner, agent_user],
        ).order_by("recipient_id", "created_at")
        self.assertEqual(messages.count(), 2)
        self.assertIn("Code transaction", messages.first().message)
        self.assertIn("Montant : 10.00 HTG", messages.first().message)
        self.assertIn("Reste a recevoir : 10.00 HTG", messages.first().message)

    def test_deposit_create_due_day_rejects_withdrawn_day(self):
        admin_user = self.create_user("admin-due@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])

        agent_user = self.create_user("agent-due@example.com")
        agent_user.profile.type = ProfileType.AGENT
        agent_user.profile.save(update_fields=["type"])
        pocket = Pocket.objects.create(admin_user=admin_user, agent=agent_user, amount=120)

        plan_owner = self.create_user("owner-due@example.com")
        owner_account = SavingAccount.objects.create(user=plan_owner, amount=0)
        plan = SavingPlans.objects.create(
            user=plan_owner,
            plan_type="Plan due",
            savings_type="regular",
            period=30,
            amount=10,
            book_price=0,
            is_active=True,
            balance=10,
        )

        deposit = Deposit.objects.create(plan=plan, amount=10, payment_times=1, pocket=pocket)
        Transaction.objects.create(
            user=agent_user,
            sender=agent_user,
            recipient=plan_owner,
            meta_data={
                "deposit_dict": {
                    **Deposit.to_dict(deposit),
                    "plan": plan.id,
                    "target_days": [1],
                }
            },
            type=TansactionType.DEPOSIT,
            status=Status.COMPLETE,
        )
        owner_account.amount = 10
        owner_account.save(update_fields=["amount"])
        Transaction.objects.create(
            user=plan_owner,
            sender=agent_user,
            recipient=plan_owner,
            meta_data={
                "withdrawal_dict": {
                    "user": plan_owner.id,
                    "plan": plan.id,
                    "selected_days": [1],
                    "amount": 10,
                }
            },
            type=TansactionType.WITHDRAWAL,
            status=Status.COMPLETE,
        )
        owner_account.amount = 0
        owner_account.save(update_fields=["amount"])

        self.client.force_login(agent_user)
        response = self.client.post(
            reverse("deposit_create"),
            {
                "selected_user": plan_owner.id,
                "plan": plan.id,
                "payment_mode": "due_day",
                "amount": "10",
                "payment_times": "1",
            },
        )

        plan.refresh_from_db()
        pocket.refresh_from_db()
        owner_account.refresh_from_db()
        self.assertEqual(response.status_code, 400)
        payload = response.json()
        self.assertIn("Aucun jour du disponible", payload["error"])
        self.assertEqual(owner_account.amount, 0)
        self.assertEqual(pocket.amount, 120)
        self.assertEqual(plan.balance, 0)

    def test_deposit_create_due_day_succeeds_for_due_withdrawal_mode(self):
        admin_user = self.create_user("admin-due-mode@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])

        agent_user = self.create_user("agent-due-mode@example.com")
        agent_user.profile.type = ProfileType.AGENT
        agent_user.profile.save(update_fields=["type"])
        pocket = Pocket.objects.create(admin_user=admin_user, agent=agent_user, amount=120)

        plan_owner = self.create_user("owner-due-mode@example.com")
        owner_account = SavingAccount.objects.create(user=plan_owner, amount=0)
        plan = SavingPlans.objects.create(
            user=plan_owner,
            plan_type="Plan due mode",
            savings_type="regular",
            period=30,
            amount=10,
            book_price=0,
            is_active=True,
            balance=10,
        )

        deposit = Deposit.objects.create(plan=plan, amount=10, payment_times=1, pocket=pocket)
        Transaction.objects.create(
            user=agent_user,
            sender=agent_user,
            recipient=plan_owner,
            meta_data={
                "deposit_dict": {
                    **Deposit.to_dict(deposit),
                    "plan": plan.id,
                    "target_days": [1],
                }
            },
            type=TansactionType.DEPOSIT,
            status=Status.COMPLETE,
        )
        owner_account.amount = 10
        owner_account.save(update_fields=["amount"])
        Transaction.objects.create(
            user=plan_owner,
            sender=agent_user,
            recipient=plan_owner,
            meta_data={
                "withdrawal_dict": {
                    "user": plan_owner.id,
                    "plan": plan.id,
                    "selected_days": [1],
                    "amount": 10,
                    "withdrawal_mode": "due",
                }
            },
            type=TansactionType.WITHDRAWAL,
            status=Status.COMPLETE,
        )
        owner_account.amount = 0
        owner_account.save(update_fields=["amount"])

        self.client.force_login(agent_user)
        response = self.client.post(
            reverse("deposit_create"),
            {
                "selected_user": plan_owner.id,
                "plan": plan.id,
                "payment_mode": "due_day",
                "amount": "10",
                "payment_times": "1",
            },
        )

        plan.refresh_from_db()
        pocket.refresh_from_db()
        owner_account.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(owner_account.amount, 10)
        self.assertEqual(pocket.amount, 110)
        self.assertEqual(plan.balance, 10)

    def test_admin_can_make_direct_withdrawal_from_client_account(self):
        admin_user = self.create_user("admin-direct-withdrawal@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])

        client_user = self.create_user("client-direct-withdrawal@example.com")
        client_user.profile.type = ProfileType.USER
        client_user.profile.save(update_fields=["type"])
        account = SavingAccount.objects.create(user=client_user, amount=75)
        user_code = UserCode.objects.create(user=client_user)
        user_code.set_secret_code("1234")
        user_code.save(update_fields=["secret_code"])

        from admins.views import _admin_apply_client_account_transaction

        request = self.factory.post(
            "/admins/user/",
            {
                "action": "client_account_transaction",
                "operation": "debit",
                "amount": "25",
                "note": "Retrait cash",
                "secret_code": "1234",
            },
        )
        request.user = admin_user
        _admin_apply_client_account_transaction(request, client_user)

        account.refresh_from_db()
        transaction_obj = Transaction.objects.get(
            type=TansactionType.WITHDRAWAL,
            meta_data__withdrawal_dict__user=client_user.id,
        )
        self.assertEqual(account.amount, 50)
        self.assertEqual(transaction_obj.meta_data["withdrawal_dict"]["withdrawal_mode"], "direct")
