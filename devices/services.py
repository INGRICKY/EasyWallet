import hashlib
import json
import re
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from savings.models import PassbookPrintedEntry, PassbookPrinterSettings
from savings.views import _build_passbook_entries, _passbook_print_pages


INSTALLATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
BRIDGE_STATES = {"accepted", "printing", "completed", "failed", "unknown"}


def normalize_installation_id(value: str) -> str:
    value = str(value or "").strip()
    if not INSTALLATION_ID_PATTERN.fullmatch(value):
        raise ValidationError("Identifiant de poste invalide.")
    return value


def _json_value(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def build_passbook_payload(plan, user, installation_id=None):
    entries, _ = _build_passbook_entries(plan)
    printed = set(
        PassbookPrintedEntry.objects.filter(plan=plan).values_list("transaction_id", "entry_index")
    )
    pending = [
        entry for entry in entries
        if entry.get("transaction_id") and (entry["transaction_id"], entry["entry_index"]) not in printed
    ]
    if not pending:
        raise ValidationError("Aucune ligne en attente d'impression.")
    if len(pending) > 40:
        raise ValidationError("Le travail depasse 40 lignes.")

    printer, _ = PassbookPrinterSettings.objects.get_or_create(user=user)
    printer.refresh_from_db()
    rows = []
    snapshot = []
    for entry in pending:
        snapshot.append({"transaction_id": entry["transaction_id"], "entry_index": entry["entry_index"]})
        rows.append({
            "transaction_id": entry["transaction_id"],
            "entry_index": entry["entry_index"],
            "date": _json_value(entry.get("date")),
            "code": str(entry.get("code") or ""),
            "label": str(entry.get("label") or ""),
            "fixed_date": _json_value(entry.get("fixed_date")),
            "paid_day": str(entry.get("paid_day") or ""),
            "amount": str(entry.get("amount") or 0),
            "balance": str(entry.get("balance") or 0),
        })
    row_by_key = {(row["transaction_id"], row["entry_index"]): row for row in rows}
    pages = [
        {
            "number": page["number"],
            "start_line": page["start_line"],
            "rows": [row_by_key[(entry["transaction_id"], entry["entry_index"])] for entry in page["entries"]],
        }
        for page in _passbook_print_pages(pending, len(printed), printer.rows_per_page)
    ]
    selected_printer = {"id": "", "name": ""}
    if installation_id:
        from .models import DeviceWorkstationPreference
        preference = DeviceWorkstationPreference.objects.filter(
            user=user, installation_id=installation_id
        ).first()
        if preference:
            selected_printer = {"id": preference.selected_printer_id, "name": preference.selected_printer_name}
    payload = {
        "api_version": "1.0",
        "rows": rows,
        "pages": pages,
        "printer": selected_printer,
        "calibration": {
            "page_width_mm": str(printer.page_width_mm),
            "page_height_mm": str(printer.page_height_mm),
            "top_offset_mm": str(printer.top_offset_mm),
            "left_offset_mm": str(printer.left_offset_mm),
            "right_margin_mm": str(printer.right_margin_mm),
            "bottom_margin_mm": str(printer.bottom_margin_mm),
            "row_height_mm": str(printer.row_height_mm),
            "rows_per_page": printer.rows_per_page,
            "font_size_pt": str(printer.font_size_pt),
            "show_print_header": printer.show_print_header,
        },
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(encoded) > 262144:
        raise ValidationError("Le travail d'impression est trop volumineux.")
    return payload, snapshot, hashlib.sha256(encoded).hexdigest()


@transaction.atomic
def transition_device_job(job_id, user, installation_id, state, *, bridge_job_id="", error_code="", descriptor=None):
    """Apply a bridge callback once while holding the job row lock."""
    from .models import DeviceJob

    installation_id = normalize_installation_id(installation_id)
    job = DeviceJob.objects.select_for_update().filter(pk=job_id, created_by=user).first()
    if job is None:
        raise DeviceJob.DoesNotExist
    if job.installation_id != installation_id:
        raise PermissionDenied("Ce travail appartient a un autre poste.")
    if state not in BRIDGE_STATES:
        raise ValidationError("Etat du bridge invalide.")
    if job.state == state:
        return job

    # Some bridges report only their latest durable state. Preserve the server
    # state machine by filling the omitted intermediate accepted state.
    if job.state == DeviceJob.State.CREATED and state in {DeviceJob.State.PRINTING, DeviceJob.State.COMPLETED}:
        job.transition_to(DeviceJob.State.ACCEPTED, bridge_job_id=bridge_job_id)
    job.transition_to(state, bridge_job_id=bridge_job_id, error_code=error_code)

    descriptor = descriptor or {}
    job.device_descriptor = {
        "id": str(descriptor.get("id") or "")[:128],
        "name": str(descriptor.get("name") or "")[:160],
        "transport": str(descriptor.get("transport") or "")[:32],
    }
    job.save(update_fields=["device_descriptor", "updated_at"])
    return job

