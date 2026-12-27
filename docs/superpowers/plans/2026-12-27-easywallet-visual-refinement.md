# EasyWallet Visual Refinement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver one polished, responsive, accessible visual system across EasyWallet public, customer, agent, and administrator screens while preserving the original palette and all business behavior.

**Architecture:** Consolidate reusable visual primitives in `professional-ui.css`, keep breakpoints in `responsive.css`, and reduce `_theme_styles.html` to dynamic palette mapping. Shared shell and component partials establish the contract; representative Django templates adopt it first, then sibling pages migrate by workflow family.

**Tech Stack:** Django templates and test client, HTML5, CSS custom properties, Bootstrap-compatible markup, existing jQuery shell behavior, Django `TestCase`.

**Spec:** `docs/superpowers/specs/2026-12-27-easywallet-visual-refinement-design.md`

## Global Constraints

- Preserve the original fixed dark and light palettes; do not add enterprise color controls.
- Do not change URLs, form field names, permission rules, transaction behavior, tenant isolation, or financial calculations.
- Preserve Django template inheritance and Bootstrap/jQuery compatibility.
- Keep workflow copy and meaning stable.
- Maintain keyboard access, visible focus, and `prefers-reduced-motion` support.
- Do not introduce a new frontend framework or dependency.

## Review Focus

- Long enterprise and user names must truncate without hiding navigation or primary actions; pin this in Task 2.
- Empty, one-row, and wide transaction tables must remain usable at 320px and desktop widths; pin this in Task 4.
- Invalid, disabled, and read-only financial form fields must remain distinguishable and tied to help/error text; pin this in Task 3.
- Mobile drawer Escape/backdrop behavior must close the drawer and restore focus; pin this in Task 2.
- Dark/light mode and reduced-motion preferences must preserve contrast and remove nonessential transitions; pin this in Task 1.

---

### Task 1: Consolidate Visual Foundations

**Files:**
- Modify: `config/static/assets/css/professional-ui.css`
- Modify: `config/static/assets/css/responsive.css`
- Modify: `templates/partials/_theme_styles.html`
- Create: `pages/test_visual_system.py`

**Interfaces:**
- Consumes: existing `--brand-*`, `--sidebar-*`, and theme context variables.
- Produces: stable `--ew-*` tokens plus `.app-page-header`, `.app-card`, `.app-form`, `.app-table-wrap`, `.app-status`, `.app-empty-state`, `.app-actions`, and focus/motion contracts.

- [ ] **Step 1: Write failing foundation contract tests**

Add `VisualSystemStaticTests` assertions that the professional stylesheet defines the produced component classes and `:focus-visible`, that responsive rules include 991.98px and 640px adaptations, that reduced motion is supported, and that `_theme_styles.html` keeps the exact original palette defaults without enterprise color inputs.

- [ ] **Step 2: Run the targeted test and verify failure**

Run: `python manage.py test pages.test_visual_system.VisualSystemStaticTests -v 2`

Expected: FAIL because the complete component and reduced-motion contracts are not yet present or consolidated.

- [ ] **Step 3: Consolidate tokens and primitives**

Move static duplicate component/layout declarations out of `_theme_styles.html`; define the spacing, typography, radius, elevation, focus, state, form, table, empty-state, and action contracts in `professional-ui.css`; retain only dynamic Django-derived values in `_theme_styles.html`.

- [ ] **Step 4: Isolate responsive behavior**

Normalize desktop/tablet/mobile rules in `responsive.css`, remove conflicting duplicate breakpoints, add safe horizontal table overflow, touch targets, one-column mobile actions/forms, and `prefers-reduced-motion` handling.

- [ ] **Step 5: Run foundation tests**

Run: `python manage.py test pages.test_visual_system.VisualSystemStaticTests -v 2`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add config/static/assets/css/professional-ui.css config/static/assets/css/responsive.css templates/partials/_theme_styles.html pages/test_visual_system.py
git commit -m "refine shared EasyWallet visual foundations"
```

### Task 2: Refine the Shared Application Shell

**Files:**
- Modify: `templates/partials/_header.html`
- Modify: `templates/partials/_sidebars.html`
- Modify: `templates/admins/_sidebars.html`
- Modify: `templates/agent/_sidebars.html`
- Modify: `templates/base.html`
- Modify: `templates/admins/base.html`
- Modify: `templates/agent/base.html`
- Modify: `templates/transactions/base.html`
- Modify: `config/static/assets/js/custom.js`
- Modify: `pages/test_visual_system.py`

**Interfaces:**
- Consumes: Task 1 tokens and component contracts; existing `enterprise_branding` and role context.
- Produces: shared `.app-topbar`, `.app-sidebar`, `.app-brand`, `.app-user-chip`, and `data-app-drawer-*` shell behavior used by every authenticated page.

- [ ] **Step 1: Write failing shell response tests**

Add authenticated customer, agent, and admin response tests asserting one `main` landmark, labelled navigation, accessible icon controls, current enterprise identity, and stable shell classes. Add a long-name fixture and assert the full name remains in accessible text while visual text uses the truncation class.

- [ ] **Step 2: Write failing drawer behavior tests**

Add a JavaScript contract test for drawer open/close selectors, Escape handling, backdrop handling, `aria-expanded`, body scroll lock, and focus restoration.

- [ ] **Step 3: Run shell tests and verify failure**

Run: `python manage.py test pages.test_visual_system.VisualShellTests -v 2`

Expected: FAIL on missing landmarks, labels, or drawer contract.

- [ ] **Step 4: Normalize shell templates**

Apply the produced shell classes and semantic landmarks consistently across the four base templates and three sidebars; preserve all existing URL names, role checks, balances, and menu destinations.

- [ ] **Step 5: Implement accessible drawer state**

In `custom.js`, expose one initializer `initAppDrawer()` that toggles the existing drawer, updates ARIA state, closes on Escape/backdrop, prevents mobile background scrolling, and restores focus to the opener.

- [ ] **Step 6: Run shell tests**

Run: `python manage.py test pages.test_visual_system.VisualShellTests -v 2`

Expected: PASS for customer, agent, admin, and long-name cases.

- [ ] **Step 7: Commit**

```bash
git add templates/partials templates/admins templates/agent templates/base.html templates/transactions/base.html config/static/assets/js/custom.js pages/test_visual_system.py
git commit -m "refine responsive application shell"
```

### Task 3: Standardize Forms, Actions, and Feedback

**Files:**
- Modify: `templates/account/base.html`
- Modify: `templates/account/login.html`
- Modify: `templates/account/signup.html`
- Modify: `templates/agent/deposit.html`
- Modify: `templates/agent/withdrawal.html`
- Modify: `templates/user-account/transfer.html`
- Modify: `templates/user-account/withdrawal_request.html`
- Modify: `templates/admins/create_client.html`
- Modify: `templates/admins/create_employee.html`
- Modify: `templates/admins/site_settings.html`
- Modify: `templates/admins/manage_home_banners.html`
- Modify: `pages/test_visual_system.py`

**Interfaces:**
- Consumes: Task 1 `.app-form`, `.app-field`, `.app-actions`, alert, and button contracts.
- Produces: consistent form composition for authentication, customer financial requests, agent cash operations, and admin management forms.

- [ ] **Step 1: Write failing representative form tests**

Add response tests asserting label/control association, field-level errors/help, validation summary semantics, primary/secondary/destructive action order, and no renamed form inputs on login, transfer, agent deposit/withdrawal, enterprise settings, and banner management pages.

- [ ] **Step 2: Add state coverage**

Test invalid POST rendering plus disabled and read-only fixtures; assert `aria-describedby` points to help/error content and server validation messages remain visible.

- [ ] **Step 3: Run form tests and verify failure**

Run: `python manage.py test pages.test_visual_system.VisualFormTests -v 2`

Expected: FAIL on inconsistent structure or missing accessibility bindings.

- [ ] **Step 4: Migrate authentication and operational forms**

Apply shared page header, form grid, field, feedback, and action classes to the listed templates without modifying form classes, POST targets, CSRF handling, or view logic.

- [ ] **Step 5: Run form and existing workflow tests**

Run: `python manage.py test pages.test_visual_system.VisualFormTests accounts.tests agent.tests enterprises.tests.test_settings_admin -v 2`

Expected: PASS with original field names and server behavior intact.

- [ ] **Step 6: Commit**

```bash
git add templates/account templates/agent/deposit.html templates/agent/withdrawal.html templates/user-account/transfer.html templates/user-account/withdrawal_request.html templates/admins/create_client.html templates/admins/create_employee.html templates/admins/site_settings.html templates/admins/manage_home_banners.html pages/test_visual_system.py
git commit -m "standardize EasyWallet forms and feedback"
```

### Task 4: Refine Dashboards, Tables, Filters, and States

**Files:**
- Modify: `templates/user-account/index.html`
- Modify: `templates/user-account/transactions.html`
- Modify: `templates/user-account/saving_plans.html`
- Modify: `templates/user-account/subscriptions.html`
- Modify: `templates/agent/agent_space.html`
- Modify: `templates/agent/transactions.html`
- Modify: `templates/admins/admin_space.html`
- Modify: `templates/admins/list_user.html`
- Modify: `templates/admins/list_agent.html`
- Modify: `templates/admins/list_transaction.html`
- Modify: `templates/admins/report_list.html`
- Modify: `templates/admins/payroll_center.html`
- Modify: `templates/admins/manage_plans.html`
- Modify: `pages/test_visual_system.py`

**Interfaces:**
- Consumes: Tasks 1-3 shell, header, card, table, filter, badge, empty-state, and action contracts.
- Produces: consistent dashboards and dense-data views for all roles.

- [ ] **Step 1: Write failing dashboard and table response tests**

Add role-based response tests asserting the standard page composition, semantic metric labels, filter labelling, table captions or accessible names, status text plus badge, consistent action cells, pagination placement, and explicit empty states.

- [ ] **Step 2: Add narrow and wide data contracts**

Test empty, one-row, and long-reference fixtures; assert every table is inside `.app-table-wrap`, retains full textual values, and exposes mobile scroll guidance without replacing server data.

- [ ] **Step 3: Run representative data-view tests and verify failure**

Run: `python manage.py test pages.test_visual_system.VisualDataViewTests -v 2`

Expected: FAIL on inconsistent dashboard/table composition.

- [ ] **Step 4: Migrate customer, agent, and admin data views**

Apply shared page header, metrics, filter, table, badge, action, pagination, and empty-state classes to the listed templates. Preserve query parameter names, links, permission branches, and displayed amounts/statuses.

- [ ] **Step 5: Run data-view and transaction regression tests**

Run: `python manage.py test pages.test_visual_system.VisualDataViewTests admins.tests agent.tests savings.tests -v 2`

Expected: PASS with financial and role workflows unchanged.

- [ ] **Step 6: Commit**

```bash
git add templates/user-account templates/agent/agent_space.html templates/agent/transactions.html templates/admins pages/test_visual_system.py
git commit -m "refine dashboards and operational data views"
```

### Task 5: Complete Public, Secondary, and Exceptional States

**Files:**
- Modify: `templates/home/base.html`
- Modify: `templates/home/home.html`
- Modify: `templates/home/documents.html`
- Modify: `templates/errors/error_page.html`
- Modify: remaining `templates/account/*.html`
- Modify: remaining `templates/user-account/*.html`
- Modify: remaining `templates/agent/*.html`
- Modify: remaining `templates/admins/*.html`
- Modify: `templates/saving_plans/passbook.html`
- Modify: `templates/saving_plans/print_history.html`
- Modify: `templates/admins/transaction_print.html`
- Modify: `pages/test_visual_system.py`

**Interfaces:**
- Consumes: all visual contracts established in Tasks 1-4.
- Produces: complete visual coverage, including public, profile, notification, confirmation, error, passbook, and print experiences.

- [ ] **Step 1: Write failing coverage tests**

Add public/authenticated smoke cases for every remaining template route available through named URLs; assert page title hierarchy, a main landmark, feedback state where applicable, and absence of horizontal shell overflow classes on print templates.

- [ ] **Step 2: Run coverage tests and verify failure**

Run: `python manage.py test pages.test_visual_system.VisualCoverageTests -v 2`

Expected: FAIL on unmigrated page structures.

- [ ] **Step 3: Migrate remaining screen families**

Adopt the established primitives in public, profile, notification, confirmation, error, passbook, and print templates. Keep print-specific content and calibrations intact and omit interactive shell elements from print output.

- [ ] **Step 4: Run complete visual-system tests**

Run: `python manage.py test pages.test_visual_system -v 2`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add templates pages/test_visual_system.py
git commit -m "complete EasyWallet visual refinement coverage"
```

### Task 6: Verify the Integrated Product

**Files:**
- Modify: `docs/superpowers/specs/2026-12-27-easywallet-visual-refinement-design.md` only if verified behavior requires clarification.

**Interfaces:**
- Consumes: completed Tasks 1-5.
- Produces: verified refinement with documented manual review results.

- [ ] **Step 1: Run Django system checks**

Run: `python manage.py check`

Expected: `System check identified no issues`.

- [ ] **Step 2: Run the full test suite**

Run: `python manage.py test -v 2`

Expected: all tests PASS.

- [ ] **Step 3: Collect and inspect static files**

Run: `python manage.py collectstatic --noinput --dry-run`

Expected: command completes without missing or conflicting required assets.

- [ ] **Step 4: Perform manual responsive review**

Review representative public, login, customer, agent, and admin screens at 1440px, 1024px, 768px, 390px, and 320px in both themes. Exercise keyboard navigation, long names, drawer close/focus restoration, empty/invalid states, wide tables, and reduced motion; record any defect before completion.

- [ ] **Step 5: Perform financial regression spot checks**

Submit one valid and one invalid representative customer request and agent operation in a safe test environment; verify displayed amounts, confirmation copy, permissions, tenant identity, and resulting status are unchanged.

- [ ] **Step 6: Commit verification clarifications if needed**

```bash
git add docs/superpowers/specs/2026-12-27-easywallet-visual-refinement-design.md
git commit -m "document EasyWallet refinement verification"
```
