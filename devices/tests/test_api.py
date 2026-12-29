import json

from django.test import TestCase
from django.urls import reverse

from accounts.models import ProfileType, User
from devices.models import DeviceJob, DeviceWorkstationPreference
from savings.models import SavingPlans, Status, TansactionType, Transaction


class DeviceApiTests(TestCase):
    installation_id = "workstation_api_01"

    def create_user(self, email, profile_type=ProfileType.ADMIN):
        user = User.objects.create_user(
            email=email,
            password="pass1234",
            first_name="Device",
            last_name="Admin",
            telephone="00000000",
            nif_or_cin=email.split("@")[0].upper(),
        )
        user.profile.type = profile_type
        user.profile.save(update_fields=["type"])
        return user

    def create_plan_with_entry(self, owner):
        plan = SavingPlans.objects.create(
            user=owner,
            plan_type="Bridge passbook",
            savings_type="regular",
            period=30,
            amount=10,
            book_price=0,
            is_active=True,
        )
        Transaction.objects.create(
            user=owner,
            sender=owner,
            recipient=owner,
            type=TansactionType.DEPOSIT,
            status=Status.COMPLETE,
            meta_data={"deposit_dict": {"plan": plan.pk, "target_days": [1], "batch_total_amount": 10}},
        )
        return plan

    def post_json(self, url, data):
        return self.client.post(url, data=json.dumps(data), content_type="application/json")

    def test_preference_api_validates_installation_and_isolates_users(self):
        admin = self.create_user("api-admin@example.com")
        other = self.create_user("api-other@example.com")
        self.client.force_login(admin)
        url = reverse("device_preference_api")
        invalid = self.post_json(url, {"installation_id": "short"})
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid.json()["error_code"], "invalid_payload")

        saved = self.post_json(url, {
            "installation_id": self.installation_id,
            "bridge_enabled": True,
            "selected_printer_id": "epson-plq",
            "selected_printer_name": "Epson PLQ",
        })
        self.assertEqual(saved.status_code, 200)
        self.assertTrue(DeviceWorkstationPreference.objects.filter(user=admin).exists())
        self.assertFalse(DeviceWorkstationPreference.objects.filter(user=other).exists())

    def test_create_passbook_job_uses_server_snapshot_and_reuses_duplicate(self):
        admin = self.create_user("job-admin@example.com")
        owner = self.create_user("job-owner@example.com", ProfileType.USER)
        plan = self.create_plan_with_entry(owner)
        self.client.force_login(admin)
        url = reverse("device_passbook_job_create", args=[plan.pk])
        payload = {"installation_id": self.installation_id}
        first = self.post_json(url, payload)
        second = self.post_json(url, payload)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json()["django_job_id"], second.json()["django_job_id"])
        self.assertEqual(DeviceJob.objects.count(), 1)
        bridge_payload = first.json()["bridge_payload"]
        self.assertEqual(len(bridge_payload["rows"]), 1)
        self.assertNotIn("email", json.dumps(bridge_payload).lower())
        self.assertNotIn("password", json.dumps(bridge_payload).lower())

    def test_job_state_api_rejects_unknown_error_and_foreign_owner(self):
        admin = self.create_user("state-admin@example.com")
        foreign = self.create_user("state-foreign@example.com")
        job = DeviceJob.objects.create(
            created_by=admin,
            installation_id=self.installation_id,
            row_snapshot=[{"transaction_id": 1, "entry_index": 0}],
            payload_digest="d" * 64,
        )
        self.client.force_login(foreign)
        response = self.post_json(reverse("device_job_update", args=[job.pk]), {"state": "failed", "error_code": "made_up"})
        self.assertEqual(response.status_code, 404)

        self.client.force_login(admin)
        response = self.post_json(reverse("device_job_update", args=[job.pk]), {"state": "failed", "error_code": "made_up"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error_code"], "invalid_payload")

    def test_active_job_is_reused_after_acceptance_and_callbacks_are_idempotent(self):
        admin = self.create_user("active-admin@example.com")
        owner = self.create_user("active-owner@example.com", ProfileType.USER)
        plan = self.create_plan_with_entry(owner)
        self.client.force_login(admin)
        create_url = reverse("device_passbook_job_create", args=[plan.pk])
        created = self.post_json(create_url, {"installation_id": self.installation_id}).json()
        update_url = created["update_url"]

        accepted = self.post_json(update_url, {
            "installation_id": self.installation_id,
            "state": "accepted",
            "bridge_job_id": "bridge-active",
        })
        self.assertEqual(accepted.status_code, 200)
        repeated = self.post_json(update_url, {
            "installation_id": self.installation_id,
            "state": "accepted",
            "bridge_job_id": "bridge-active",
        })
        self.assertEqual(repeated.status_code, 200)
        duplicate = self.post_json(create_url, {"installation_id": self.installation_id})
        self.assertEqual(duplicate.json()["django_job_id"], created["django_job_id"])

        completed = self.post_json(update_url, {
            "installation_id": self.installation_id,
            "state": "completed",
            "bridge_job_id": "bridge-active",
        })
        self.assertEqual(completed.status_code, 200)
        bypass = self.post_json(update_url, {
            "installation_id": self.installation_id,
            "state": "confirmed",
        })
        self.assertEqual(bypass.status_code, 400)

    def test_job_callback_requires_matching_workstation(self):
        admin = self.create_user("binding-admin@example.com")
        job = DeviceJob.objects.create(
            created_by=admin,
            installation_id=self.installation_id,
            row_snapshot=[{"transaction_id": 1, "entry_index": 0}],
            payload_digest="e" * 64,
        )
        self.client.force_login(admin)
        response = self.post_json(reverse("device_job_update", args=[job.pk]), {
            "installation_id": "another_station_01",
            "state": "accepted",
        })
        self.assertEqual(response.status_code, 403)
