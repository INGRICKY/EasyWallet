# EasyWallet

## Device integration

EasyWallet includes the Django/web foundation for passbook printers, FIDO2/WebAuthn
authenticators, and HID numeric keypads. See
[`docs/device-bridge-api-v1.md`](docs/device-bridge-api-v1.md) for the native bridge
contract and
[`docs/device-bridge-manual-acceptance.md`](docs/device-bridge-manual-acceptance.md)
for the physical-device acceptance matrix.

## Multi-enterprise branding

EasyWallet now has an enterprise foundation in the `enterprises` app. On
migration, the current installation becomes the default `EasyWallet`
enterprise, current users receive memberships, existing site settings are
copied into `EnterpriseSettings`, and existing home banners are assigned to
that default enterprise.

An authenticated member's active enterprise is stored in the session as
`active_enterprise_id`. The switch endpoint is `POST /enterprises/switch/`;
the server accepts only an active enterprise backed by an active membership
(platform superadmins may select any active enterprise). Enterprise owners
and admins can use `/admins/settings/` and `/admins/home-banners/` to manage
their own identity, contacts, logo, favicon, hero image, colors, documents,
withdrawal delay, and banners.

Platform superadmins provision enterprises and memberships through Django
admin at `/admin/`. Users with more than one active membership receive an
enterprise selector in the application header.

This release isolates branding and banners only. Do not onboard independent
financial tenants until the models and queries listed in
[`docs/multi-enterprise-financial-isolation.md`](docs/multi-enterprise-financial-isolation.md)
are tenant-scoped and their isolation tests pass.
