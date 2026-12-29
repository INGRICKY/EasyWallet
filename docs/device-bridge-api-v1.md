# EasyWallet Device Bridge API v1

The Version 1 bridge is an installer-managed native service bound to
`https://127.0.0.1:8766`. The installer creates and trusts a local certificate;
its private key never leaves the workstation.

## Security requirements

- Bind to loopback only. Reject non-loopback interfaces and unexpected `Host`.
- Validate `Origin` against configured EasyWallet HTTPS origins and return a
  narrow CORS policy. Validate both headers to prevent DNS rebinding.
- Pair explicitly and issue an origin-bound, rotating session credential. Do not
  place a long-lived pairing secret in local storage.
- Accept `api_version` 1.x only, at most 40 rows and 256 KiB per request.
- Never accept Django cookies, passwords, PINs, raw fingerprints, biometric
  templates, or arbitrary HTML.
- Honor `Idempotency-Key`: replay returns the original job/result and never prints
  a second physical copy.

## Endpoints

### `GET /v1/health`

Returns `{"api_version":"1.0","ready":true,"bridge_version":"..."}`.
EasyWallet aborts health checks after 2 seconds.

### `GET /v1/devices`

Returns normalized descriptors containing only `id`, `name`, `kind`, `transport`,
and `state`. Kinds are `passbook_printer`, `fido_authenticator`, `keypad`, and
`unknown`; transports are `usb`, `bluetooth`, `network`, and `system`.

### `POST /v1/print/passbook`

Requires the pairing authorization and `Idempotency-Key`. The JSON body contains:

- `api_version: "1.0"`;
- Django job/idempotency identifiers;
- formatted rows with transaction/entry indices, dates, labels, amount, balance;
- numeric page calibration values.

Returns `bridge_job_id` and one of `accepted`, `printing`, `completed`, `failed`,
or `unknown`. Only `completed` means the bridge believes output finished. The
operator must still confirm physical printing in EasyWallet.

### `GET /v1/jobs/{bridge_job_id}`

Returns the current normalized job state. Unknown physical outcome must remain
`unknown`; the bridge must not replay automatically.

## Errors

Errors use `error_code`: `unauthorized`, `unsupported_version`,
`invalid_payload`, `device_unavailable`, `device_busy`, `permission_denied`,
`print_failed`, or `timeout`.

## Printer adapters

The bridge uses the operating-system printer driver first. Epson/passbook adapters
may add ESC/P2, PR2, IBM4722, or PPDS behavior behind the same API. Proprietary
biometric adapters may return signed verification results but never raw biometric
material.

