# EasyWallet Multi-Enterprise Branding Design

## Goal

Make EasyWallet support multiple enterprises while allowing each enterprise to control its own name, logo, banners, colors, contact details, documents, and operational settings without exposing another enterprise's configuration.

## Scope and delivery boundary

This design is the first independently deployable part of the multi-enterprise conversion. It establishes enterprises, memberships, active-enterprise resolution, enterprise branding, and enterprise-owned banners. Financial tenant keys and query isolation for plans, transactions, pockets, payroll, reports, notifications, and devices are a second delivery built on these interfaces.

The first delivery must not claim that financial records are tenant-isolated. Until the second delivery lands, only the platform superadmin may create additional enterprises in production.

## Domain model

### Enterprise

`enterprises.Enterprise` stores the durable identity of an organization:

- legal name and display name
- unique slug
- telephone, support email, address, and currency
- active/inactive state
- creation and update timestamps

The existing EasyWallet installation becomes a default enterprise through a data migration. Existing data and users remain usable.

### Membership

`enterprises.EnterpriseMembership` connects a user to an enterprise with one of these enterprise-local roles: owner, admin, manager, cashier, accountant, or agent. A user may belong to multiple enterprises, but the `(enterprise, user)` pair is unique.

The existing global `SUPERADMIN` remains the platform administrator. Enterprise roles do not grant Django superuser privileges.

### Enterprise settings

`enterprises.EnterpriseSettings` is a one-to-one configuration for an enterprise. It owns:

- site/display name
- logo, favicon, and hero image
- light/dark appearance mode
- primary, secondary, heading, body, muted, sidebar background, and sidebar text colors
- support email and telephone
- withdrawal delay
- help and role-specific policy documents

Every enterprise receives settings automatically. Missing optional branding uses the existing EasyWallet static assets and palette.

### Home banners

`admins.HomeBanner` gains a required enterprise foreign key after existing rows are assigned to the default enterprise. Publication scheduling remains unchanged. Ordering and duplication are calculated inside the active enterprise only.

## Active-enterprise resolution

Authenticated users select among their active memberships. The selected enterprise ID is stored in the Django session. Middleware validates it on every request and exposes `request.enterprise` and `request.enterprise_membership`.

Resolution order:

1. A valid active enterprise stored in session and backed by an active membership.
2. The user's first active membership.
3. For a platform superadmin only, the default enterprise.
4. No active enterprise, producing a controlled selection/access response for enterprise-admin screens.

An enterprise ID supplied by a form, URL, or session is never authorization by itself.

## Branding resolution

The global context processor exposes the active enterprise and its settings through the existing `site_settings` template name, minimizing template churn. Anonymous public pages use the default enterprise until domain/subdomain routing is introduced later.

Templates use uploaded enterprise logo/favicon/hero files when present and the current EasyWallet assets otherwise. Theme colors are derived from the enterprise settings and remain compatible with a user's permitted light/dark preference.

## Administration and authorization

The settings screen edits only `request.enterprise.settings`. Enterprise owner/admin members may edit branding and banners for their enterprise. Platform superadmins may manage the selected enterprise. Banner edit, toggle, duplicate, list, and delete queries always include the active enterprise.

The screen is organized into identity, contact, logo/images, appearance/colors, documents/rules, and banners. Existing role/access controls remain separate until membership-based access conversion in the second delivery.

## Migration and compatibility

The migration creates an EasyWallet default enterprise and settings, copies the current singleton `SiteSettings` values and files, attaches existing banners, and creates memberships inferred from current profiles. Data changes are additive first; required constraints are applied only after backfill.

`SiteSettings` remains temporarily readable during the compatibility window but no request path writes to it after cutover. Removal belongs to a later cleanup migration after all consumers are verified.

## Safety and verification

Automated tests must prove:

- existing settings and banners migrate to the default enterprise;
- a member resolves only an enterprise to which they belong;
- an invalid or stale session selection cannot cross enterprises;
- an enterprise admin can edit its own branding but not another enterprise's;
- banner list, edit, toggle, duplicate, and delete operations are tenant-scoped;
- missing uploads render EasyWallet fallbacks;
- inactive memberships and enterprises are rejected;
- existing single-enterprise pages continue to render.

The project already contains unrelated local changes. Implementation must preserve them and avoid rewriting overlapping files wholesale.
