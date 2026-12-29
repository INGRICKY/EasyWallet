# Device Bridge Manual Acceptance

Run this matrix after a native bridge build is available.

- Chrome/Edge: dashboard detects supported APIs; offline bridge falls back cleanly.
- Firefox/Safari: unsupported USB/HID features show fallback; page remains usable.
- Certificate: trusted local certificate connects; missing/expired certificate
  reports offline without weakening TLS.
- Epson passbook via OS driver: calibration sheet aligns; pending rows print once.
- Paper jam: job becomes `failed` or `unknown`; no row is marked printed.
- Completed print: rows remain pending until the operator presses confirmation.
- Duplicate submission: the same idempotency key produces no second print.
- Later transaction: confirming an older job does not mark the later row printed.
- FIDO2 authenticator: dashboard reports WebAuthn capability without creating or
  deleting a credential.
- USB/Bluetooth HID keypad: digits enter only in the focused test/amount/PIN field;
  no background key capture occurs.
- Network printer: discovered by the bridge and identified without customer data.
- Bridge offline: normal browser/OS printing, WebAuthn, and keyboard entry continue.

