from django.test import TestCase
from django.urls import reverse

from accounts.models import ProfileType, User
from devices.models import DeviceJob
from devices.services import build_passbook_payload
from savings.models import PassbookPrintedEntry, SavingPlans, Status, TansactionType, Transaction


class PassbookBridgeWorkflowTests(TestCase):
    installation_id = "workstation_print1"

    def create_user(self, email, profile_type):
        user = User.objects.create_user(
            email=email,
            password="pass1234",
            first_name="Print",
            last_name="Operator",
            telephone="00000000",
            nif_or_cin=email.split("@")[0].upper(),
        )
        user.profile.type = profile_type
        user.profile.save(update_fields=["type"])
        return user

    def setUp(self):
        self.admin = self.create_user("print-admin@example.com", ProfileType.ADMIN)
        self.owner = self.create_user("print-owner@example.com", ProfileType.USER)
        self.plan = SavingPlans.objects.create(
            user=self.owner,
            plan_type="Bridge print",
            savings_type="regular",
            period=30,
            amount=10,
            book_price=0,
            is_active=True,
        )
        self.first_transaction = self.add_transaction(1)
        self.client.force_login(self.admin)

    def add_transaction(self, day):
        return Transaction.objects.create(
            user=self.owner,
            sender=self.owner,
            recipient=self.owner,
            type=TansactionType.DEPOSIT,
            status=Status.COMPLETE,
            meta_data={"deposit_dict": {"plan": self.plan.pk, "target_days": [day], "batch_total_amount": 10}},
        )

    def make_job(self, state=DeviceJob.State.CREATED):
        _, snapshot, digest = build_passbook_payload(self.plan, self.admin)
        job = DeviceJob.objects.create(
            created_by=self.admin,
            installation_id=self.installation_id,
            plan=self.plan,
            row_snapshot=snapshot,
            payload_digest=digest,
        )
        if state == DeviceJob.State.COMPLETED:
            job.transition_to(DeviceJob.State.ACCEPTED)
            job.transition_to(DeviceJob.State.COMPLETED)
        elif state != DeviceJob.State.CREATED:
            job.transition_to(state)
        return job

    def test_completed_job_requires_manual_confirmation_and_only_marks_snapshot(self):
        job = self.make_job(DeviceJob.State.COMPLETED)
        later = self.add_transaction(2)
        self.assertEqual(PassbookPrintedEntry.objects.count(), 0)

        response = self.client.post(reverse("device_passbook_job_confirm", args=[job.pk]), {"installation_id": self.installation_id})
        self.assertEqual(response.status_code, 302)
        job.refresh_from_db()
        self.assertEqual(job.state, DeviceJob.State.CONFIRMED)
        self.assertTrue(PassbookPrintedEntry.objects.filter(transaction=self.first_transaction).exists())
        self.assertFalse(PassbookPrintedEntry.objects.filter(transaction=later).exists())

        self.client.post(reverse("device_passbook_job_confirm", args=[job.pk]), {"installation_id": self.installation_id})
        self.assertEqual(PassbookPrintedEntry.objects.count(), 1)

    def test_failed_or_unknown_job_cannot_confirm(self):
        for state in (DeviceJob.State.FAILED, DeviceJob.State.UNKNOWN):
            with self.subTest(state=state):
                job = self.make_job(state)
                response = self.client.post(reverse("device_passbook_job_confirm", args=[job.pk]), {"installation_id": self.installation_id})
                self.assertEqual(response.status_code, 409)
        self.assertEqual(PassbookPrintedEntry.objects.count(), 0)

    def test_foreign_operator_cannot_confirm(self):
        job = self.make_job(DeviceJob.State.COMPLETED)
        foreign = self.create_user("print-foreign@example.com", ProfileType.ADMIN)
        self.client.force_login(foreign)
        response = self.client.post(reverse("device_passbook_job_confirm", args=[job.pk]), {"installation_id": self.installation_id})
        self.assertEqual(response.status_code, 404)

    def test_existing_browser_confirmation_fallback_remains_available(self):
        response = self.client.post(reverse("saving_plan_passbook_confirm_print", args=[self.plan.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(PassbookPrintedEntry.objects.count(), 1)

    def test_passbook_page_wires_bridge_job_endpoint_and_safe_fallback(self):
        response = self.client.get(reverse("saving_plan_passbook", args=[self.plan.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("device_passbook_job_create", args=[self.plan.pk]))
        self.assertContains(response, "device_bridge.js")
        self.assertContains(response, "easyWalletBridgePairingSession")
        self.assertContains(response, "window.print()")

    def test_confirmation_rejects_a_different_workstation(self):
        job = self.make_job(DeviceJob.State.COMPLETED)
        response = self.client.post(
            reverse("device_passbook_job_confirm", args=[job.pk]),
            {"installation_id": "another_station_01"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(PassbookPrintedEntry.objects.count(), 0)
