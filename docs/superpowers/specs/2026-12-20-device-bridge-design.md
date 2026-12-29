# EasyWallet Universal Device Bridge Design

## Intent

EasyWallet must work with passbook printers, external biometric authenticators,
and numeric keypads connected by USB, Bluetooth, or the local network. Operators
should see whether each device is ready, test it, and fall back safely when a
direct integration is unavailable.

The goal is broad standards-based compatibility, not a false promise that every
proprietary device can work without its operating-system driver or manufacturer
SDK.

## Goals

- Add one responsive **Devices** page showing bridge, printer, biometric, keypad,
  browser, and connection status.
- Detect browser capabilities without requesting device permissions on page load.
- Connect to a versioned local bridge over loopback HTTP with short timeouts and
  clear offline behavior.
- Keep the existing browser print flow as the universal printer fallback.
- Allow a bridge-backed passbook print job and mark lines as printed only after a
  confirmed successful result.
- Continue using WebAuthn/FIDO2 as the preferred biometric path; never send or
  store raw fingerprint images in EasyWallet.
- Treat standard numeric keypads as keyboard/HID input without requiring a bridge.
- Define adapters so Epson/passbook protocols and manufacturer biometric SDKs can
  be added without changing financial workflows.
- Work progressively: unsupported browsers and missing bridges retain all current
  EasyWallet functions.

## Non-goals for Version 1

- Shipping native bridge binaries for Windows, Linux, macOS, Android, and iOS.
- Bundling proprietary printer or fingerprint SDKs.
- Bypassing operating-system permissions, drivers, or browser permission prompts.
- Automatically trusting an unknown local or network device.
- Storing biometric templates or raw fingerprints in Django.
- Silent printing when neither a trusted bridge nor an OS print service allows it.

## Constraints

- EasyWallet remains a Django application and must preserve its existing
  passbook, KYC, withdrawal, and WebAuthn behavior.
- Direct browser USB, HID, and Bluetooth APIs are optional progressive
  enhancements because they are not available consistently across browsers.
- The page must remain usable on narrow mobile screens.
- Local bridge calls must never include session cookies, passwords, secret codes,
  biometric material, or unrelated customer data.
- Financial state is authoritative in Django. The bridge only discovers devices
  and performs bounded I/O jobs.

## Approaches Considered

### Browser-only integration

This has the smallest install footprint, but WebUSB, WebHID, and Web Bluetooth do
not cover every browser or operating system. It cannot meet the cross-platform
goal and is retained only as a capability/fallback layer.

### Hybrid Django application plus local Device Bridge (selected)

Django owns users, permissions, print jobs, and audit state. A small local agent
owns hardware discovery and device-specific I/O. Version 1 builds the Django/web
side and a stable bridge contract; native agents and proprietary adapters can be
delivered independently afterward.

### Separate native EasyWallet clients

Native clients provide the deepest device access but multiply UI, release, and
security maintenance across platforms. This is unnecessary while the existing
Django UI remains the primary product.

## User Experience

Administrators and authorized operators see a **Devices** entry in EasyWallet.
The page presents six cards:

```text
Devices
--------------------------------------------------
Device Bridge       Connected / Offline
Passbook printer    Selected device / OS fallback
Biometric           WebAuthn ready / unavailable
Numeric keypad      Keyboard input ready
Browser support     USB / HID / Bluetooth capabilities
Network             Bridge endpoint and last check

[Refresh] [Test print] [Test biometric] [Calibrate]
```

No permission prompt appears merely by visiting the page. Buttons that require a
browser permission explain the action before opening the browser chooser.

If the bridge is offline, the page says so without blocking EasyWallet. Passbook
printing continues through the existing OS/browser dialog. A keypad continues to
work as keyboard input. WebAuthn continues independently of the bridge.

## Django Components

### Device application

A new `devices` Django app owns:

- the Devices page and its authorization;
- JSON endpoints that expose non-sensitive configuration and create audited
  device jobs;
- per-browser workstation preferences such as selected printer and bridge-enabled
  choice, keyed by a random non-secret installation identifier;
- device-job audit records with type, status, timestamps, non-sensitive device
  identity, error code, and related passbook plan when applicable.

The app does not persist discovered-device inventories because they are local and
ephemeral.

### Browser client

A small dependency-free JavaScript client provides:

- browser capability detection (`credentials`, `hid`, `usb`, `bluetooth`);
- bridge health and device-list requests with abort timeouts;
- normalized states: `unsupported`, `offline`, `permission_required`, `ready`,
  `busy`, and `error`;
- a keypad input test that listens for keyboard events only while the test field
  is focused;
- custom DOM events so the passbook page can request a bridge print without
  coupling to device-specific code.

### Passbook integration

The existing HTML/CSS passbook output remains canonical. For bridge printing,
Django creates a print job containing only formatted passbook rows and page
calibration values. Each job snapshots the exact `(transaction_id, entry_index)`
pairs it owns, so transactions created afterward cannot be confirmed accidentally.
The browser sends this job to the bridge. Failure leaves every line pending and
offers the browser print fallback.

Version 1 never confirms physical printing automatically. Even after a bridge job
reaches `completed`, the operator must press **Confirm printed** after inspecting
the physical output. Confirmation accepts only the rows snapshotted in that Django
job and is idempotent.

### Biometric integration

Existing WebAuthn endpoints remain authoritative. The Devices page can launch a
WebAuthn capability/test ceremony that proves an authenticator is usable without
collecting fingerprints. Proprietary fingerprint readers require future bridge
plugins that expose only a signed verification result, never raw biometric data.

### Numeric keypad integration

Standard USB/Bluetooth keypads work as HID keyboards. EasyWallet accepts their
keystrokes in focused numeric fields and provides a diagnostic test. Specialized
keypads can later use a bridge adapter, but Version 1 does not globally capture
keystrokes.

## Bridge Contract

The default endpoint is `https://127.0.0.1:8766`, restricted to loopback in
Version 1. The native installer must create and trust a local certificate whose
private key remains on the workstation. The web client calls:

- `GET /v1/health` — bridge version and readiness;
- `GET /v1/devices` — normalized, non-sensitive device descriptors;
- `POST /v1/print/passbook` — one bounded print job;
- `GET /v1/jobs/{bridge_job_id}` — final job result when needed.

Every response includes `api_version`. Bridge job states are `accepted`,
`printing`, `completed`, `failed`, and `unknown`; only `completed` means that the
bridge believes physical output finished, and manual confirmation is still
required. Requests use an explicit, origin-bound pairing credential with rotation
and revocation. Long-lived bearer secrets are not stored in `localStorage`.

The bridge must validate `Origin` and `Host`, defend against DNS rebinding, allow
only configured EasyWallet HTTPS origins through CORS, bind to loopback, and reject
unknown schemas. Version 1 accepts API version `1.x`, at most 40 passbook rows and
256 KiB per request, uses a 2-second health timeout and a 15-second submission
timeout, and permits one retry only with the same `Idempotency-Key`. Standardized
errors are `unauthorized`, `unsupported_version`, `invalid_payload`,
`device_unavailable`, `device_busy`, `permission_denied`, `print_failed`, and
`timeout`.

Network-connected printers are discovered by the bridge, not by Django. Remote
bridge endpoints are deferred until mutual TLS or an equivalent authenticated
transport is designed.

## Permissions and Navigation

- Administrators and super-administrators can configure and test all devices.
- Agents/employees can see readiness and use devices required by sections they
  already have access to, but cannot change the global bridge endpoint.
- Regular clients do not receive the Devices navigation entry.
- Existing section-based middleware receives a `devices` section mapping rather
  than a path-based exception.
- The default section sets for administrators, super-administrators, and agents
  include `devices`; regular clients do not receive it.

## Error Handling

- A bridge timeout becomes `offline`; it never raises a server error.
- Invalid bridge data becomes `error` and is not rendered as trusted HTML.
- A print rejection keeps passbook lines pending; `unknown` requires the operator
  to inspect the printer and retry or confirm manually without automatic replay.
- A duplicate print request uses an idempotency key derived from the Django job;
  the bridge must return the original result rather than print twice.
- Unsupported browser APIs show a fallback instead of a broken action.
- Permission denial remains local to the requested device and can be retried.

## Testing

- Django model tests cover preferences, authorization, audit transitions, and
  idempotent passbook confirmation.
- View tests cover role access, safe endpoint validation, and offline fallback.
- Dependency-free JavaScript behavior is exercised through Django browser fixture
  pages plus a minimal Node test runner when `node` is available; Django tests
  always cover rendered configuration and fallback behavior.
- Existing 32 Django tests remain green.
- A WebAuthn diagnostic without a registered credential reports capability only;
  it never creates/deletes credentials or advances authentication counters.
- Manual acceptance covers Chrome/Edge, Firefox/Safari fallback behavior, one
  Epson passbook printer through its OS driver, a FIDO2 authenticator, and a USB
  HID keypad.

## Delivery Order

1. Django device domain, permissions, page, and tests.
2. Browser capability/bridge client and diagnostics.
3. Passbook bridge job integration with safe fallback and audit.
4. WebAuthn and HID keypad diagnostics.
5. Native bridge reference implementation and Epson adapter as a separate
   follow-up project.

