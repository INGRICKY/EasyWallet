# Multi-Enterprise Branding Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a safe multi-enterprise foundation and enterprise-specific names, logos, colors, documents, and home banners while preserving the current EasyWallet installation.

**Architecture:** A new `enterprises` app owns enterprises, memberships, settings, and active-enterprise resolution. Existing branding consumers keep using the `site_settings` context contract, but it resolves to the active enterprise settings; `HomeBanner` becomes tenant-owned. Financial model isolation is deliberately a separate delivery.

**Tech Stack:** Django 5.2, Django ORM/migrations, server-rendered templates, Django `TestCase`, Pillow-backed image fields.

**Spec:** `docs/superpowers/specs/2026-12-26-multi-enterprise-branding-design.md`

## Global Constraints

- Preserve all unrelated local modifications in the dirty worktree.
- Keep global `SUPERADMIN` as platform administration; enterprise roles never imply Django superuser privileges.
- Validate membership server-side; never trust an enterprise ID from a URL, form, or session alone.
- Keep the existing `site_settings` template context contract during migration.
- Do not claim financial tenant isolation in this delivery.
- Use additive migrations and backfill before applying required enterprise constraints.

## Review Focus

- Stale session enterprise ID: middleware must replace or reject it without leaking settings.
- User with multiple memberships: switching must select only an active membership and persist it.
- Inactive membership or enterprise: access must be denied even when its ID remains in session.
- Cross-tenant banner identifier: edit, toggle, duplicate, and delete must return 404/deny and leave the row unchanged.
- Missing logo/favicon/hero uploads: pages must render existing EasyWallet fallback assets without file access errors.

---

### Task 1: Enterprise domain and compatibility migration

**Files:**
- Create: `enterprises/__init__.py`
- Create: `enterprises/apps.py`
- Create: `enterprises/models.py`
- Create: `enterprises/tests/__init__.py`
- Create: `enterprises/tests/test_models.py`
- Create: `enterprises/migrations/__init__.py`
- Create: `enterprises/migrations/0001_initial.py`
- Modify: `config/settings.py`

**Interfaces:**
- Produces: `Enterprise`, `EnterpriseMembership`, `EnterpriseSettings`, `Enterprise.get_default()`, and `EnterpriseSettings.for_enterprise(enterprise)`.
- Consumes: `settings.AUTH_USER_MODEL` and current `ProfileType` values for the data backfill.

- [ ] **Step 1: Write failing model tests** for unique slugs, unique `(enterprise, user)` membership, automatic settings creation, default fallback values, and rejection of duplicate settings.
- [ ] **Step 2: Run** `venv/bin/python manage.py test enterprises.tests.test_models -v 2` and verify failures are caused by the absent app/models.
- [ ] **Step 3: Implement the app and models** with role choices `OWNER`, `ADMIN`, `MANAGER`, `CASHIER`, `ACCOUNTANT`, and `AGENT`; add `enterprises` to `INSTALLED_APPS` without disturbing `devices`.
- [ ] **Step 4: Create the additive migration and data migration** that creates the default EasyWallet enterprise, copies current `SiteSettings`, and creates memberships for current users.
- [ ] **Step 5: Run model tests and migration checks** using `venv/bin/python manage.py test enterprises.tests.test_models -v 2` and `venv/bin/python manage.py makemigrations --check --dry-run`.
- [ ] **Step 6: Commit** the enterprise domain and migration as one reviewable change.

### Task 2: Active-enterprise middleware and switching

**Files:**
- Create: `enterprises/middleware.py`
- Create: `enterprises/views.py`
- Create: `enterprises/urls.py`
- Create: `enterprises/tests/test_middleware.py`
- Create: `enterprises/tests/test_views.py`
- Modify: `config/settings.py`
- Modify: `config/urls.py`

**Interfaces:**
- Consumes: `Enterprise`, `EnterpriseMembership` from Task 1.
- Produces: `request.enterprise`, `request.enterprise_membership`, session key `active_enterprise_id`, `resolve_active_enterprise(request)`, and route `enterprise_switch`.

- [ ] **Step 1: Write failing middleware tests** covering one membership, multiple memberships, stale session IDs, inactive membership, inactive enterprise, anonymous requests, and platform-superadmin default fallback.
- [ ] **Step 2: Run** `venv/bin/python manage.py test enterprises.tests.test_middleware -v 2` and verify expected missing-interface failures.
- [ ] **Step 3: Implement `resolve_active_enterprise(request)` and `ActiveEnterpriseMiddleware`** and insert middleware after authentication/session middleware.
- [ ] **Step 4: Write failing switch-view tests** proving allowed selection persists and a foreign/inactive enterprise is rejected without changing the session.
- [ ] **Step 5: Implement the POST-only switch route** and redirect to a validated local `next` URL or home.
- [ ] **Step 6: Run** both enterprise middleware/view test modules and verify all pass.
- [ ] **Step 7: Commit** active-enterprise resolution and switching.

### Task 3: Enterprise-scoped branding context

**Files:**
- Create: `enterprises/tests/test_context_processors.py`
- Modify: `admins/context_processors.py`
- Modify: `accounts/views.py`
- Modify: `templates/base.html`
- Modify: `templates/home/base.html`
- Modify: `templates/account/base.html`
- Modify: `templates/partials/_header.html`

**Interfaces:**
- Consumes: `request.enterprise`, `EnterpriseSettings.for_enterprise()`.
- Produces: context keys `enterprise`, `site_settings`, `theme_palette`, and safe branding upload/fallback behavior.

- [ ] **Step 1: Write failing context tests** proving two requests receive different names/colors/documents and that anonymous/no-enterprise requests receive the default settings.
- [ ] **Step 2: Run** `venv/bin/python manage.py test enterprises.tests.test_context_processors -v 2` and verify the current singleton causes tenant assertions to fail.
- [ ] **Step 3: Refactor `global_site_context`** to resolve enterprise settings while retaining current notification, document, appearance, and pocket context behavior.
- [ ] **Step 4: Write failing template response tests** for custom uploaded logo and EasyWallet fallback logo/favicon when uploads are absent.
- [ ] **Step 5: Update base/header templates** to consume the new settings safely without breaking current pages.
- [ ] **Step 6: Run context tests plus existing account/admin template-facing tests** and verify pass.
- [ ] **Step 7: Commit** enterprise branding resolution.

### Task 4: Tenant-safe settings administration

**Files:**
- Create: `enterprises/forms.py`
- Create: `enterprises/tests/test_settings_admin.py`
- Modify: `admins/views.py`
- Modify: `admins/forms.py`
- Modify: `templates/admins/site_settings.html`
- Modify: `config/templatetags/site_text.py`

**Interfaces:**
- Consumes: `request.enterprise`, `request.enterprise_membership`, and `EnterpriseSettings`.
- Produces: `EnterpriseIdentityForm`, `EnterpriseBrandingForm`, and `EnterpriseOperationsForm`; existing `site_settings` route edits only the active enterprise.

- [ ] **Step 1: Write failing authorization tests** for enterprise owner/admin success, cashier denial, superadmin success, and cross-enterprise posted identifiers being ignored/rejected.
- [ ] **Step 2: Run** `venv/bin/python manage.py test enterprises.tests.test_settings_admin -v 2` and verify tenant authorization failures.
- [ ] **Step 3: Implement the three focused forms** with hex-color validation, upload fields, contact fields, documents, and withdrawal delay.
- [ ] **Step 4: Refactor `site_settings_view`** so identity, branding, and operations actions bind only to the active enterprise and its one-to-one settings.
- [ ] **Step 5: Restructure the settings template** into identity, contact, logo/images, appearance/colors, and documents/rules sections with current-image previews.
- [ ] **Step 6: Run the new settings tests and `admins.tests`** and verify pass.
- [ ] **Step 7: Commit** enterprise-scoped settings administration.

### Task 5: Tenant-owned home banners

**Files:**
- Create: `enterprises/tests/test_banners.py`
- Modify: `admins/models.py`
- Modify: `admins/forms.py`
- Modify: `admins/views.py`
- Modify: `admins/admin.py`
- Modify: `templates/admins/manage_home_banners.html`
- Create: `admins/migrations/0013_homebanner_enterprise.py`

**Interfaces:**
- Consumes: `request.enterprise` and `Enterprise` from Task 1.
- Produces: required `HomeBanner.enterprise`, with all UI operations scoped to the active enterprise.

- [ ] **Step 1: Write failing banner tests** for tenant-scoped list/statistics, create ownership, edit, toggle, duplicate order, delete, and cross-tenant 404 behavior.
- [ ] **Step 2: Run** `venv/bin/python manage.py test enterprises.tests.test_banners -v 2` and verify failures expose current global queries.
- [ ] **Step 3: Add the enterprise foreign key and migration** by adding nullable, backfilling to the default enterprise, then altering to required.
- [ ] **Step 4: Scope every banner query/action** to `request.enterprise`, assign enterprise server-side on create, and calculate duplicate order within that enterprise.
- [ ] **Step 5: Update admin/form/template presentation** without exposing an editable enterprise field to local admins.
- [ ] **Step 6: Run banner tests and existing `admins.tests`** and verify pass.
- [ ] **Step 7: Commit** tenant-owned banners.

### Task 6: Verification and second-delivery guardrail

**Files:**
- Modify: `README.md`
- Create: `docs/multi-enterprise-financial-isolation.md`

**Interfaces:**
- Consumes: all prior task interfaces.
- Produces: operator documentation explaining enterprise creation, membership assignment, branding, switching, default-enterprise migration, and the explicit financial-isolation limitation.

- [ ] **Step 1: Run targeted suites** with `venv/bin/python manage.py test enterprises admins.tests accounts.tests -v 2`.
- [ ] **Step 2: Run the complete suite** with `venv/bin/python manage.py test -v 2` and report every failure by name.
- [ ] **Step 3: Run integrity checks** with `venv/bin/python manage.py check`, `venv/bin/python manage.py makemigrations --check --dry-run`, and `venv/bin/python manage.py migrate --check`.
- [ ] **Step 4: Document operations and limitation** and enumerate the financial models/queries required for the second tenant-isolation delivery.
- [ ] **Step 5: Review the worktree diff** to confirm unrelated changes remain intact and no credentials/media are added.
- [ ] **Step 6: Commit** verification documentation separately.
