# Device diagnostics after the hardware UI fixes

The browser does not automatically control arbitrary USB fingerprint scanners,
signature pads, or passbook printers. Keep the actual device driver and
middleware installed on the **operator's workstation**, not on Render.

## WebAuthn

Use the correct HTTPS application origin on Render and across the LAN. On the
server itself, http://localhost is supported by the WebAuthn library; HTTP on
a LAN IP (or 127.0.0.1 with this library) is not a reliable enrollment origin.
Do not bypass browser or TLS security settings. Credentials are RP-bound;
a separate local hostname may require a separate enrollment.

Registration requests allow both platform and external WebAuthn-compatible
authenticators, but still require user verification. WebAuthn does not expose
raw fingerprints or certify that the local Windows Hello gesture belongs to
the named customer. Use an authenticator genuinely controlled by that customer;
a proprietary fingerprint scanner needs its supported secure integration.

## Signature

The canvas now supports mouse, pen and touch with pointer capture and only
stores successfully finished strokes. Cancelled strokes are removed and blank
clicks do not write an image. This captures a signature specimen, not a
cryptographic/legal digital signature. Proprietary pads that do not emit
standard pointer input need their manufacturer's integration. Files stored on
the local Windows server and Render are not automatically shared; use approved
private, durable media storage rather than exposing KYC files publicly.

## Printer

Visit Appareils on the workstation. The dashboard now checks bridge health
on opening, requests the device list, and allows the operator to choose and
save a detected passbook printer. The bridge contract remains HTTPS-only on
127.0.0.1:8766; this repository includes the web foundation, **not** a complete
native bridge installer. If it is not installed and running, use the system
print dialog (with the correct OS driver). Do not retry an unknown or failed
physical print until it is verified; a completed bridge result is not a
physical operator confirmation.

## Regression commands

```text
node --test tests/device_frontend.test.cjs
python manage.py test accounts.test_webauthn_devices --settings=config.settings
```

Run the Django tests with PRODUCTION=0 and the project's dependencies installed,
against a test database, not the live financial database. Afterward use the
manual physical-device acceptance matrix in device-bridge-manual-acceptance.md.
