import base64
from io import BytesIO
from types import SimpleNamespace

from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image, ImageDraw

from accounts.context_processors import get_notifications_count
from accounts.models import EmployeeStatus, ProfileType, User
from agent.models import Status as AgentStatus
from savings.models import AgentPayroll, Pocket, PocketAdmin, SavingAccount, SavingPlans, Status, Transaction, TansactionType

from .views import (
    _can_manage_employee_payroll,
    _create_client_account,
    _create_employee_account,
    _deposit_employee_payroll_to_plan,
    _generate_employee_payroll,
    _update_user_account,
)


class EmployeeCreationTests(TestCase):
    def create_user(self, email, password="pass1234", **extra_fields):
        defaults = {
            "first_name": "Admin",
            "last_name": "User",
            "telephone": "00000000",
            "nif_or_cin": email.split("@")[0].upper(),
        }
        defaults.update(extra_fields)
        return User.objects.create_user(email=email, password=password, **defaults)

    def image_file(self, name="photo.jpg"):
        return SimpleUploadedFile(name, b"image-content", content_type="image/jpeg")

    def camera_image_data_url(self):
        image = Image.new("RGB", (600, 600), "white")
        draw = ImageDraw.Draw(image)
        for y in range(0, 600, 20):
            for x in range(0, 600, 20):
                if (x // 20 + y // 20) % 2:
                    draw.rectangle((x, y, x + 19, y + 19), fill="black")
        payload = BytesIO()
        image.save(payload, format="JPEG", quality=90)
        encoded = base64.b64encode(payload.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{encoded}"

    def test_admin_can_register_active_employee_without_pocket(self):
        admin_user = self.create_user("admin-employee@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])

        employee = _create_employee_account(
            {
                "first_name": "Jean",
                "last_name": "Employe",
                "email": "employee@example.com",
                "telephone": "12345678",
                "nif_or_cin": "EMP001",
                "password": "pass1234",
                "employee_payroll_amount": "2500",
            },
            admin_user,
            files={
                "identity_photo": self.image_file("employee-identity.jpg"),
                "id_document_photo": self.image_file("employee-document.jpg"),
            },
        )

        employee.refresh_from_db()
        self.assertEqual(employee.profile.type, ProfileType.AGENT)
        self.assertEqual(employee.profile.employee_status, EmployeeStatus.CASHIER)
        self.assertEqual(employee.profile.employee_payroll_amount, 2500)
        self.assertEqual(employee.agent_info.status, AgentStatus.COMPLETE)
        self.assertEqual(employee.agent_info.agent_code, f"AGT-{employee.id:06d}")
        self.assertTrue(employee.identity_photo.name)
        self.assertTrue(employee.id_document_photo.name)
        self.assertFalse(Pocket.objects.filter(agent=employee).exists())
        self.assertIn("admin_users", employee.profile.effective_access_sections)
        self.assertIn("agent_space", employee.profile.effective_access_sections)

        employee.first_name = "Jean Sauve"
        employee.save(update_fields=["first_name"])
        employee.refresh_from_db()
        self.assertEqual(employee.profile.type, ProfileType.AGENT)

    def test_admin_can_register_accountant_employee_with_default_privileges(self):
        admin_user = self.create_user("admin-accountant@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])

        employee = _create_employee_account(
            {
                "first_name": "Marie",
                "last_name": "Comptable",
                "email": "accountant@example.com",
                "telephone": "87654321",
                "nif_or_cin": "EMP002",
                "password": "pass1234",
                "employee_status": EmployeeStatus.ACCOUNTANT,
            },
            admin_user,
        )

        employee.refresh_from_db()
        self.assertEqual(employee.profile.type, ProfileType.AGENT)
        self.assertEqual(employee.profile.employee_status, EmployeeStatus.ACCOUNTANT)
        self.assertFalse(Pocket.objects.filter(agent=employee).exists())
        self.assertIn("admin_reports", employee.profile.effective_access_sections)
        self.assertIn("admin_agents", employee.profile.effective_access_sections)
        self.assertIn("employee_payroll", employee.profile.effective_access_sections)

    def test_admin_can_register_client_with_images(self):
        admin_user = self.create_user("admin-client-image@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])

        live_document_image = self.camera_image_data_url()
        client = _create_client_account(
            {
                "first_name": "Client",
                "last_name": "Image",
                "email": "client-image@example.com",
                "telephone": "11112222",
                "nif_or_cin": "CLIIMG",
                "password": "pass1234",
                "id_document_live_recto": "1",
                "id_document_live_verso": "1",
                "id_document_camera_photo": live_document_image,
                "id_document_back_camera_photo": live_document_image,
                "id_document_issue_date": "2020-01-01",
                "id_document_expiry_date": "2099-01-01",
            },
            files={
                "identity_photo": self.image_file("client-identity.jpg"),
                "id_document_photo": self.image_file("client-document.jpg"),
            },
        )

        client.refresh_from_db()
        self.assertTrue(client.identity_photo.name)
        self.assertTrue(client.id_document_photo.name)
        self.assertTrue(client.id_document_back_photo.name)

    def test_admin_can_update_user_account(self):
        admin_user = self.create_user("admin-update-user@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])
        target_user = self.create_user("target-update@example.com")

        request = SimpleNamespace(
            POST={
                "email": "updated-target@example.com",
                "first_name": "Updated",
                "last_name": "Target",
                "telephone": "99998888",
                "nif_or_cin": "UPDATED",
            },
            FILES={},
        )

        _update_user_account(request, target_user)
        target_user.refresh_from_db()
        self.assertEqual(target_user.email, "updated-target@example.com")
        self.assertEqual(target_user.first_name, "Updated")

    def test_client_current_balance_uses_savings_balance_only(self):
        client_user = self.create_user("client-solde@example.com")
        SavingAccount.objects.create(user=client_user, amount=75)
        plan = SavingPlans.objects.create(
            user=client_user,
            plan_type="Solde courant",
            savings_type="regular",
            period=30,
            amount=10,
            book_price=0,
            is_active=True,
        )
        Transaction.objects.create(
            user=client_user,
            sender=client_user,
            recipient=client_user,
            type=TansactionType.DEPOSIT,
            status=Status.COMPLETE,
            meta_data={
                "deposit_dict": {
                    "plan": plan.pk,
                    "amount": 10,
                    "batch_total_amount": 40,
                    "payment_times": 4,
                    "target_days": [1, 2, 3, 4],
                }
            },
        )

        request = SimpleNamespace(user=client_user)
        context = get_notifications_count(request)

        self.assertEqual(context["user_solde"], 40)

    def test_payroll_can_be_deposited_to_employee_plan(self):
        admin_user = self.create_user("admin-payroll-plan@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])
        employee = self.create_user("employee-payroll-plan@example.com")
        employee.profile.type = ProfileType.AGENT
        employee.profile.employee_status = EmployeeStatus.CASHIER
        employee.profile.save(update_fields=["type", "employee_status"])
        account = SavingAccount.objects.create(user=employee, amount=0)
        plan = SavingPlans.objects.create(
            user=employee,
            plan_type="Payroll carnet",
            savings_type="regular",
            period=30,
            amount=50,
            book_price=0,
            is_active=True,
        )
        payroll = AgentPayroll.objects.create(agent=employee, admin_user=admin_user, activation_count=0, amount=100)

        _deposit_employee_payroll_to_plan(employee, plan, 100, payroll, admin_user)

        account.refresh_from_db()
        plan.refresh_from_db()
        self.assertEqual(account.amount, 100)
        self.assertEqual(plan.balance, 100)
        self.assertTrue(
            Transaction.objects.filter(
                type=TansactionType.DEPOSIT,
                meta_data__deposit_dict__payroll_id=payroll.pk,
            ).exists()
        )

    def test_only_admin_or_accountant_can_manage_employee_payroll(self):
        accountant = self.create_user("accountant-payroll@example.com")
        accountant.profile.type = ProfileType.AGENT
        accountant.profile.employee_status = EmployeeStatus.ACCOUNTANT
        accountant.profile.save(update_fields=["type", "employee_status"])
        cashier = self.create_user("cashier-payroll@example.com")
        cashier.profile.type = ProfileType.AGENT
        cashier.profile.employee_status = EmployeeStatus.CASHIER
        cashier.profile.save(update_fields=["type", "employee_status"])

        self.assertTrue(_can_manage_employee_payroll(accountant))
        self.assertFalse(_can_manage_employee_payroll(cashier))

    def test_generate_employee_payroll_creates_report_and_plan_deposit(self):
        admin_user = self.create_user("admin-payroll-report@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])
        employee = self.create_user("employee-payroll-report@example.com")
        employee.profile.type = ProfileType.AGENT
        employee.profile.employee_status = EmployeeStatus.ACCOUNTANT
        employee.profile.employee_payroll_amount = 100
        employee.profile.save(update_fields=["type", "employee_status", "employee_payroll_amount"])
        SavingAccount.objects.create(user=employee, amount=0)
        plan = SavingPlans.objects.create(
            user=employee,
            plan_type="Payroll carnet",
            savings_type="regular",
            period=30,
            amount=50,
            book_price=0,
            is_active=True,
        )

        payroll = _generate_employee_payroll(employee, admin_user, plan=plan)

        plan.refresh_from_db()
        self.assertEqual(payroll.amount, 100)
        self.assertEqual(payroll.source_meta["payroll_plan_id"], plan.pk)
        self.assertEqual(plan.balance, 100)
        self.assertTrue(
            Transaction.objects.filter(
                type=TansactionType.PAYROLL,
                meta_data__payroll_dict__payroll_id=payroll.pk,
            ).exists()
        )

    def test_admin_can_open_employee_payroll_center(self):
        admin_user = self.create_user("admin-payroll-page@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])
        self.client.force_login(admin_user)

        response = self.client.get(reverse("employee_payroll"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Payroll employe")

    def test_financial_report_exposes_requested_balances_and_volumes(self):
        admin_user = self.create_user("admin-financial-report@example.com")
        admin_user.profile.type = ProfileType.ADMIN
        admin_user.profile.save(update_fields=["type"])
        employee = self.create_user("employee-financial-report@example.com")
        employee.profile.type = ProfileType.AGENT
        employee.profile.employee_status = EmployeeStatus.CASHIER
        employee.profile.save(update_fields=["type", "employee_status"])
        client = self.create_user("client-financial-report@example.com")
        SavingAccount.objects.create(user=employee, amount=75)
        PocketAdmin.objects.create(user=admin_user, amount=50)
        Pocket.objects.create(admin_user=admin_user, agent=employee, amount=25)
        SavingPlans.objects.create(
            user=client,
            plan_type="Carnet rapport",
            savings_type="regular",
            period=30,
            amount=10,
            book_price=0,
            is_active=True,
            balance=100,
        )
        Transaction.objects.create(
            user=client,
            sender=employee,
            recipient=client,
            type=TansactionType.DEPOSIT,
            status=Status.COMPLETE,
            meta_data={"deposit_dict": {"amount": 40, "batch_total_amount": 40}},
        )
        Transaction.objects.create(
            user=employee,
            sender=admin_user,
            recipient=employee,
            type=TansactionType.DEPOSIT,
            status=Status.COMPLETE,
            meta_data={"deposit_dict": {"amount": 999, "payroll_deposit": True}},
        )
        Transaction.objects.create(
            user=client,
            sender=client,
            recipient=employee,
            type=TansactionType.WITHDRAWAL,
            status=Status.COMPLETE,
            meta_data={"withdrawal_dict": {"amount": 20}},
        )
        Transaction.objects.create(
            user=client,
            sender=client,
            recipient=employee,
            type=TansactionType.TRANSFER,
            status=Status.COMPLETE,
            meta_data={"transfer_dict": {"amount": 10}},
        )
        Transaction.objects.create(
            user=employee,
            sender=admin_user,
            recipient=employee,
            type=TansactionType.PAYROLL,
            status=Status.COMPLETE,
            meta_data={"payroll_dict": {"amount": 30}},
        )
        self.client.force_login(admin_user)

        response = self.client.get(reverse("report_list"))

        self.assertEqual(response.status_code, 200)
        summaries = response.context["summaries"]
        self.assertEqual(summaries["plan_balance"], 100)
        self.assertEqual(summaries["employee_balance"], 100)
        self.assertEqual(summaries["deposit_volume"], 40)
        self.assertEqual(summaries["withdrawal_volume"], 20)
        self.assertEqual(summaries["transfer_volume"], 10)
        self.assertEqual(summaries["payroll_generated"], 30)
        self.assertEqual(summaries["admin_balance"], 50)
        self.assertEqual(summaries["company_total_balance"], 250)
        self.assertEqual(summaries["daily_balance"], -10)
        self.assertEqual(summaries["monthly_balance"], -10)
        self.assertEqual(summaries["semester_balance"], -10)
        self.assertEqual(summaries["custom_balance"], -10)
        self.assertEqual(summaries["daily_withdrawal"], 20)
        self.assertEqual(summaries["monthly_withdrawal"], 20)
        self.assertEqual(summaries["semester_withdrawal"], 20)
        self.assertEqual(summaries["custom_withdrawal"], 20)
