from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from accounts.models import (
    EmployeeStatus,
    ProfileType,
    User,
    get_default_access_sections,
    get_default_employee_access_sections,
)
from devices.models import DeviceJob, DeviceWorkstationPreference


class DeviceDomainTests(TestCase):
    def create_user(self, email="device@example.com"):
        return User.objects.create_user(
            email=email,
            password="pass1234",
            first_name="Device",
            last_name="Operator",
            telephone="00000000",
            nif_or_cin=email.split("@")[0].upper(),
        )

    def test_devices_is_default_for_admin_superadmin_and_employee_not_client(self):
        self.assertNotIn("devices", get_default_access_sections(ProfileType.USER))
        self.assertIn("devices", get_default_access_sections(ProfileType.AGENT))
        self.assertIn("devices", get_default_access_sections(ProfileType.ADMIN))
        self.assertIn("devices", get_default_access_sections(ProfileType.SUPERADMIN))
        for employee_status in EmployeeStatus.values:
            self.assertIn(
                "devices",
                get_default_employee_access_sections(employee_status),
                employee_status,
            )

    def test_workstation_preference_is_unique_per_user_and_installation(self):
        user = self.create_user()
        DeviceWorkstationPreference.objects.create(
            user=user,
            installation_id="workstation_1234",
            selected_printer_id="epson-1",
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            DeviceWorkstationPreference.objects.create(user=user, installation_id="workstation_1234")

        other = self.create_user("other-device@example.com")
        DeviceWorkstationPreference.objects.create(
            user=other,
            installation_id="workstation_1234",
        )

    def test_device_job_rejects_invalid_state_transition(self):
        user = self.create_user()
        job = DeviceJob.objects.create(
            created_by=user,
            installation_id="workstation_1234",
            row_snapshot=[{"transaction_id": 7, "entry_index": 0}],
            payload_digest="a" * 64,
        )
        with self.assertRaises(ValidationError):
            job.transition_to(DeviceJob.State.CONFIRMED)

        job.transition_to(DeviceJob.State.ACCEPTED, bridge_job_id="bridge-7")
        job.transition_to(DeviceJob.State.PRINTING)
        job.transition_to(DeviceJob.State.COMPLETED)
        job.transition_to(DeviceJob.State.CONFIRMED)
        self.assertEqual(job.state, DeviceJob.State.CONFIRMED)

    def test_device_job_snapshot_and_idempotency_are_immutable(self):
        user = self.create_user()
        snapshot = [{"transaction_id": 11, "entry_index": 2}]
        job = DeviceJob.objects.create(
            created_by=user,
            installation_id="workstation_1234",
            row_snapshot=snapshot,
            payload_digest="b" * 64,
        )
        original_key = job.idempotency_key
        job.row_snapshot = [{"transaction_id": 99, "entry_index": 0}]
        job.payload_digest = "c" * 64
        job.idempotency_key = "replacement"
        with self.assertRaises(ValidationError):
            job.save()
        job.refresh_from_db()
        self.assertEqual(job.row_snapshot, snapshot)
        self.assertEqual(job.payload_digest, "b" * 64)
        self.assertEqual(job.idempotency_key, original_key)
