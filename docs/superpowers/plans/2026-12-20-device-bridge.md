# Universal Device Bridge Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the Django/web foundation for a cross-platform EasyWallet Device Bridge with safe diagnostics, passbook-print jobs, WebAuthn capability reporting, HID-keypad testing, and browser fallbacks.

**Architecture:** A new `devices` Django app owns authorization, workstation preferences, immutable device-job snapshots, audit transitions, and the responsive Devices page. A dependency-free browser client communicates with a future installer-managed HTTPS loopback bridge through a versioned contract while retaining existing browser printing and WebAuthn paths.

**Tech Stack:** Python 3.14, Django 5.2, Django TestCase, vanilla JavaScript, Node 22 built-in test runner, HTML/CSS.

**Spec:** `docs/superpowers/specs/2026-12-20-device-bridge-design.md`

## Global Constraints

- The bridge endpoint is fixed to `https://127.0.0.1:8766` in Version 1.
- Device discovery and bridge calls are progressive enhancements; current EasyWallet workflows must remain usable while offline or unsupported.
- Raw fingerprints, biometric templates, passwords, secret codes, session cookies, and unrelated customer data must never enter a device job or bridge request.
- WebAuthn/FIDO2 remains the authoritative biometric mechanism.
- A bridge result never marks passbook rows printed automatically; an operator must confirm physical output.
- A passbook job owns an immutable snapshot of exact `(transaction_id, entry_index)` pairs.
- Administrators and super-administrators configure devices; agents can inspect/use devices when their access sections allow it; clients have no Devices navigation.
- Preserve the existing KYC, passbook, withdrawal, and 32-test behavior.
- No native bridge executable or proprietary SDK is part of this plan.

## Review Focus

- A new transaction created after print-job creation must not be marked printed when the old job is confirmed; Task 5 tests the row snapshot.
- Repeated job submission or confirmation must not print/mark rows twice; Tasks 4 and 5 test idempotency.
- Malformed, oversized, or unsupported bridge data must fail safely without trusted HTML injection; Tasks 3 and 4 test normalization and bounds.
- A missing/invalid workstation identifier must not expose another workstation's preferences or jobs; Tasks 1 and 4 test ownership and validation.
- Offline, permission-denied, and unsupported browsers must retain OS print, WebAuthn, and keyboard fallback behavior; Tasks 3 and 6 test every fallback.

---

### Task 1: Device domain, access section, and migrations

**Files:**
- Create: `devices/__init__.py`
- Create: `devices/apps.py`
- Create: `devices/models.py`
- Create: `devices/migrations/__init__.py`
- Create: `devices/tests/__init__.py`
- Create: `devices/tests/test_models.py`
- Modify: `config/settings.py`
- Modify: `accounts/models.py`
- Modify: `accounts/middleware.py`
- Test: `devices/tests/test_models.py`

**Interfaces:**
- Produces: `DeviceWorkstationPreference(user, installation_id, bridge_enabled, selected_printer_id, selected_printer_name)` with unique `(user, installation_id)`.
- Produces: `DeviceJob` with UUID primary key, `JobType.PASSBOOK_PRINT`, states `created`, `accepted`, `printing`, `completed`, `failed`, `unknown`, `confirmed`, immutable `row_snapshot`, `payload_digest`, `idempotency_key`, optional `plan`, non-sensitive `device_descriptor`, bridge/error fields, and timestamps.
- Produces: `DeviceJob.transition_to(state, *, bridge_job_id="", error_code="")` enforcing allowed forward transitions.
- Produces: access section value `devices` and route mapping for `device_dashboard`.

- [ ] **Step 1: Write failing model and access tests**

Add tests named `test_devices_is_default_for_admin_superadmin_and_employee_not_client`, `test_workstation_preference_is_unique_per_user_and_installation`, `test_device_job_rejects_invalid_state_transition`, and `test_device_job_snapshot_and_idempotency_are_immutable`. Assert client exclusion, ownership isolation, valid transition order, and that saving cannot replace snapshot/digest/key after creation.

- [ ] **Step 2: Run the model tests and verify RED**

Run: `venv/bin/python manage.py test devices.tests.test_models --verbosity 2`

Expected: FAIL because the `devices` app and models do not exist.

- [ ] **Step 3: Implement the app, models, access defaults, and route mapping**

Use `installation_id` validation `^[A-Za-z0-9_-]{16,64}$`; store no pairing credential. Allow state transitions `created -> accepted|failed|unknown`, `accepted -> printing|completed|failed|unknown`, `printing -> completed|failed|unknown`, and `completed -> confirmed`. Generate the idempotency key server-side.

- [ ] **Step 4: Create migrations**

Run: `venv/bin/python manage.py makemigrations devices accounts`

Expected: one initial `devices` migration and an accounts migration only if Django detects serialized access-choice changes.

- [ ] **Step 5: Run tests and system checks**

Run: `venv/bin/python manage.py test devices.tests.test_models --verbosity 2 && venv/bin/python manage.py check`

Expected: model tests PASS; system check reports no issues.

- [ ] **Step 6: Commit the domain change when Git is writable**

```bash
git add devices config/settings.py accounts/models.py accounts/middleware.py
git commit -m "feat: add device bridge domain"
```

### Task 2: Authorized Devices page and navigation

**Files:**
- Create: `devices/urls.py`
- Create: `devices/views.py`
- Create: `devices/templates/devices/dashboard.html`
- Create: `devices/tests/test_views.py`
- Modify: `config/urls.py`
- Modify: `templates/admins/_sidebars.html`
- Modify: `templates/partials/_sidebars.html`
- Modify: `templates/admins/admin_space.html`
- Test: `devices/tests/test_views.py`

**Interfaces:**
- Produces: `device_dashboard(request)` at route name `device_dashboard`.
- Produces: page JSON configuration with bridge origin, API range `1.x`, 2-second health timeout, 15-second submission timeout, 40-row and 256-KiB limits.
- Consumes: access section `devices` from Task 1.

- [ ] **Step 1: Write failing access and rendering tests**

Cover anonymous redirect, client denial, agent/admin access, absence of the client navigation link, presence of six status cards, and safe JSON configuration rendered with Django `json_script` rather than interpolated executable JavaScript.

- [ ] **Step 2: Run the view tests and verify RED**

Run: `venv/bin/python manage.py test devices.tests.test_views --verbosity 2`

Expected: FAIL because the URL/view/template do not exist.

- [ ] **Step 3: Implement routes, authorization, responsive template, and navigation**

Cards: Device Bridge, Passbook printer, Biometric, Numeric keypad, Browser support, Network. Actions: Refresh, Test print, Test biometric, Test keypad, and Calibrate (links to `passbook_printer_calibration`). Do not initiate permissions on page load.

- [ ] **Step 4: Run page tests and relevant navigation smoke tests**

Run: `venv/bin/python manage.py test devices.tests.test_views pages.tests.RoleBasedPageSmokeTests --verbosity 2`

Expected: PASS.

- [ ] **Step 5: Commit when Git is writable**

```bash
git add devices/urls.py devices/views.py devices/templates devices/tests/test_views.py config/urls.py templates
git commit -m "feat: add device diagnostics dashboard"
```

### Task 3: Dependency-free bridge browser client

**Files:**
- Create: `config/static/assets/js/device_bridge.js`
- Create: `devices/js_tests/device_bridge.test.mjs`
- Modify: `devices/templates/devices/dashboard.html`
- Test: `devices/js_tests/device_bridge.test.mjs`

**Interfaces:**
- Produces: `EasyWalletDeviceBridge.createClient(options)`.
- Produces methods `capabilities()`, `health()`, `devices()`, `submitPassbook(job, pairingSession)`, and `jobStatus(id, pairingSession)`.
- Produces normalized result states `unsupported`, `offline`, `permission_required`, `ready`, `busy`, and `error`.
- Emits `easywallet:bridge-status` and `easywallet:bridge-job` CustomEvents.

- [ ] **Step 1: Write failing Node tests**

Use `node:test` with injected `fetch`, timers, navigator, and event target. Test capability normalization, HTTPS loopback URL enforcement, 2-second abort, malformed JSON, unsupported `api_version`, payload limits, one retry with the same idempotency key, standardized error mapping, and the absence of credentials/cookies in fetch options.

- [ ] **Step 2: Run the JavaScript tests and verify RED**

Run: `node --test devices/js_tests/device_bridge.test.mjs`

Expected: FAIL because `device_bridge.js` does not exist.

- [ ] **Step 3: Implement the client as a browser global plus CommonJS-free ES export**

Keep pure normalization helpers exportable for Node. Pairing input is an ephemeral origin-bound session supplied by the caller and is never read from or written to `localStorage`.

- [ ] **Step 4: Run JavaScript and Django rendering tests**

Run: `node --test devices/js_tests/device_bridge.test.mjs && venv/bin/python manage.py test devices.tests.test_views --verbosity 1`

Expected: all tests PASS.

- [ ] **Step 5: Commit when Git is writable**

```bash
git add config/static/assets/js/device_bridge.js devices/js_tests devices/templates/devices/dashboard.html
git commit -m "feat: add secure browser bridge client"
```

### Task 4: Workstation preferences and audited job API

**Files:**
- Modify: `devices/urls.py`
- Modify: `devices/views.py`
- Create: `devices/services.py`
- Create: `devices/tests/test_api.py`
- Test: `devices/tests/test_api.py`

**Interfaces:**
- Produces: `normalize_installation_id(value: str) -> str`.
- Produces: `save_workstation_preference(request)` accepting JSON only.
- Produces: `create_passbook_job(request, plan_id)` returning a bounded bridge payload and Django job UUID.
- Produces: `update_device_job(request, job_id)` accepting only bridge state/result metadata, never arbitrary payload replacement.
- Consumes: `_build_passbook_entries(plan)` and access checks from the savings domain.

- [ ] **Step 1: Write failing API tests**

Test method/content-type enforcement, role/plan authorization, workstation ownership, invalid identifier rejection, CSRF behavior, 40-row truncation rejection (not silent truncation), 256-KiB rejection, safe device descriptors, accepted API version, standardized errors, and duplicate job creation returning the same job for the same idempotency key.

- [ ] **Step 2: Run API tests and verify RED**

Run: `venv/bin/python manage.py test devices.tests.test_api --verbosity 2`

Expected: FAIL because endpoints/services do not exist.

- [ ] **Step 3: Implement validation and audited APIs**

Build bridge payloads from server-owned formatted rows/calibration only. Never accept row snapshots, amounts, customer identity, or bridge origin from the browser. Return JSON with stable error codes and no stack traces.

- [ ] **Step 4: Run API and model tests**

Run: `venv/bin/python manage.py test devices.tests.test_api devices.tests.test_models --verbosity 1`

Expected: PASS.

- [ ] **Step 5: Commit when Git is writable**

```bash
git add devices
git commit -m "feat: add audited device job API"
```

### Task 5: Passbook bridge workflow with mandatory manual confirmation

**Files:**
- Modify: `savings/urls.py`
- Modify: `savings/views.py`
- Modify: `templates/saving_plans/passbook.html`
- Create: `devices/tests/test_passbook_bridge.py`
- Modify: `savings/tests.py`
- Test: `devices/tests/test_passbook_bridge.py`

**Interfaces:**
- Produces: `confirm_passbook_device_job(request, job_id)` which marks only the snapshotted rows after a `completed` job and explicit operator POST.
- Consumes: `DeviceJob` and browser events from Tasks 1 and 3.
- Preserves: existing `saving_plan_passbook_confirm_print` browser fallback.

- [ ] **Step 1: Write failing workflow tests**

Test that bridge failure/unknown does not mark rows, completed still requires manual POST, a later transaction is excluded from old-job confirmation, repeated confirmation is idempotent, another user cannot confirm, and browser fallback continues to work without JavaScript/bridge.

- [ ] **Step 2: Run workflow tests and verify RED**

Run: `venv/bin/python manage.py test devices.tests.test_passbook_bridge --verbosity 2`

Expected: FAIL because job confirmation and template integration do not exist.

- [ ] **Step 3: Implement bridge print controls and confirmation endpoint**

Add `Print with Device Bridge` only when the page has pending rows. Disable `Confirm printed` until the current job is `completed`, but keep the existing OS/browser print button and its independent manual confirmation flow.

- [ ] **Step 4: Run passbook and savings tests**

Run: `venv/bin/python manage.py test devices.tests.test_passbook_bridge savings.tests --verbosity 1`

Expected: PASS with no duplicate printed entries.

- [ ] **Step 5: Commit when Git is writable**

```bash
git add savings devices/tests/test_passbook_bridge.py templates/saving_plans/passbook.html
git commit -m "feat: integrate passbook device jobs"
```

### Task 6: WebAuthn and HID-keypad diagnostics with fallbacks

**Files:**
- Modify: `config/static/assets/js/device_bridge.js`
- Modify: `devices/templates/devices/dashboard.html`
- Modify: `devices/js_tests/device_bridge.test.mjs`
- Create: `devices/tests/test_diagnostics.py`
- Test: `devices/tests/test_diagnostics.py`

**Interfaces:**
- Produces: `webauthnCapability()` that reports availability only and performs no credential ceremony.
- Produces: `attachKeypadDiagnostic(input, statusNode)` listening only while the diagnostic input is focused and removing listeners on teardown.

- [ ] **Step 1: Write failing diagnostic tests**

Node tests assert no `navigator.credentials.create/get` calls, capability-only status, focus-scoped numeric input, Enter completion, nonnumeric rejection, teardown, and unsupported fallbacks. Django tests assert no biometric secret or pairing token appears in rendered HTML.

- [ ] **Step 2: Run diagnostic tests and verify RED**

Run: `node --test devices/js_tests/device_bridge.test.mjs && venv/bin/python manage.py test devices.tests.test_diagnostics --verbosity 2`

Expected: new diagnostic assertions FAIL.

- [ ] **Step 3: Implement diagnostics and user-facing fallback copy**

Show WebAuthn readiness without registration/authentication side effects. Explain that HID keypads work as keyboards and that specialized readers require a future adapter.

- [ ] **Step 4: Run diagnostic and existing biometric tests**

Run: `node --test devices/js_tests/device_bridge.test.mjs && venv/bin/python manage.py test devices.tests.test_diagnostics accounts.tests admins.tests --verbosity 1`

Expected: PASS.

- [ ] **Step 5: Commit when Git is writable**

```bash
git add config/static/assets/js/device_bridge.js devices
git commit -m "feat: add biometric and keypad diagnostics"
```

### Task 7: Contract documentation and full verification

**Files:**
- Create: `docs/device-bridge-api-v1.md`
- Create: `docs/device-bridge-manual-acceptance.md`
- Modify: `README.md`

**Interfaces:**
- Documents exact HTTPS certificate, Origin/Host/DNS-rebinding, pairing, schemas, limits, timeouts, state machine, error codes, and idempotency requirements consumed by a future native bridge.

- [ ] **Step 1: Document the exact Version 1 bridge contract and manual matrix**

Include Chrome/Edge direct diagnostics, Firefox/Safari fallbacks, Epson via OS driver, one FIDO2 authenticator, HID keypad, bridge offline, paper jam/unknown result, duplicate submission, and certificate failure.

- [ ] **Step 2: Run fresh complete verification**

Run:

```bash
venv/bin/python -m pip check
venv/bin/python manage.py check
venv/bin/python manage.py makemigrations --check --dry-run
venv/bin/python manage.py migrate --check
node --test devices/js_tests/device_bridge.test.mjs
venv/bin/python manage.py test --verbosity 1
```

Expected: no dependency errors, no Django issues, no missing migrations, all JavaScript tests PASS, and all Django tests PASS.

- [ ] **Step 3: Verify production security configuration**

Run `manage.py check --deploy` with `PRODUCTION=1`, `DEBUG=0`, a temporary 50+ character `SECRET_KEY`, and non-secret placeholder PostgreSQL settings.

Expected: no security warnings.

- [ ] **Step 4: Review the final diff for scope and secrets**

Run: `git diff --check && git status --short && rg -n '(pairing|Authorization|SECRET_KEY|password|fingerprint)' devices docs config/static/assets/js/device_bridge.js`

Expected: no whitespace errors, no credentials or biometric material, and only planned files plus pre-existing user changes.

- [ ] **Step 5: Commit documentation when Git is writable**

```bash
git add docs README.md
git commit -m "docs: specify device bridge v1 contract"
```

