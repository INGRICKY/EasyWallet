# EasyWallet Visual Refinement Design

## Objective

Refine EasyWallet into one coherent, enterprise-ready product across public, authentication, customer, agent, and administrator screens. The work improves visual hierarchy, spacing, typography, responsive behavior, feedback states, and accessibility without changing financial workflows or the original EasyWallet color palette.

## Product Direction

EasyWallet should feel calm, trustworthy, compact, and operational. Important balances, transaction states, primary actions, and risk-sensitive confirmations must be immediately understandable. Decorative effects stay restrained; the interface earns polish through consistent rhythm, alignment, language, and states.

## Non-negotiable Constraints

- Preserve the original fixed dark and light palettes; enterprise settings may customize names, logos, banners, and other identity assets, but not colors.
- Do not change URLs, form field names, permission rules, transaction behavior, tenant isolation, or financial calculations.
- Preserve existing Django template inheritance and Bootstrap/jQuery compatibility.
- Keep existing Haitian Creole/French copy unless a label is unclear or inconsistent; do not silently change workflow meaning.
- Every important action must remain keyboard reachable and display a visible focus state.
- Respect `prefers-reduced-motion` and avoid animation on financial confirmations.

## Visual System

### Foundations

Use one documented spacing rhythm (4, 8, 12, 16, 24, 32 pixels), a compact type scale, consistent border radii, restrained shadows, and semantic state colors. Existing brand variables remain the only source for gold, surfaces, text, borders, and sidebar colors.

The visual layer is split by responsibility:

- `professional-ui.css` owns reusable primitives and component states.
- `responsive.css` owns layout breakpoints and adaptive behavior only.
- `_theme_styles.html` maps server-provided fixed palette values into CSS variables and retains only dynamic theme rules.
- Templates compose semantic classes; they do not add large page-specific inline style blocks.

### Shell

The top bar and sidebar share the same dimensions, density, active state, icon alignment, and focus treatment for customers, agents, and administrators. Desktop supports the current collapsed sidebar. Mobile uses a true off-canvas drawer with backdrop, scroll containment, Escape dismissal, and restored focus.

Enterprise identity is visible but restrained: current logo and name appear in the shell, while role and enterprise context remain legible. Long enterprise names truncate without pushing actions off-screen.

### Page Composition

Every operational page follows the same structure:

1. Page header with title, optional explanatory text, and one clear primary action.
2. Optional summary metrics.
3. Filter/search region when needed.
4. Main content card, form, or table.
5. Pagination, secondary actions, or contextual help.

Cards, tables, forms, badges, alerts, modals, empty states, loading states, and pagination use shared primitives. Primary, secondary, neutral, and destructive actions must be visually distinct and ordered consistently.

### Forms and Financial Actions

Labels sit above controls, help and error text remain attached to their field, and required/disabled/read-only states are obvious. Money fields, account references, and confirmation summaries use stable alignment and tabular numerals. Destructive or irreversible actions receive a clear confirmation treatment; styling must not bypass server validation.

### Tables and Dense Data

Desktop tables remain compact and scannable, with sticky-friendly headers, consistent cell padding, semantic status badges, and predictable action placement. On narrow screens, tables scroll horizontally inside their own container; page layout never overflows. Empty results use an explicit empty state instead of a blank table.

### Responsive Behavior

- Desktop: persistent or collapsed sidebar; actions remain aligned with page headings.
- Tablet: reduced gutters and two-column forms only when labels and controls remain readable.
- Mobile: one-column forms, full-width primary actions, off-canvas navigation, compact metric grids, and horizontally scrollable data tables.
- Very narrow screens: branding text may truncate or hide, but menu, identity, and primary action stay accessible.

## Screen Coverage

The refinement covers:

- Public home and account authentication screens.
- Shared customer shell and customer dashboard, transactions, savings, subscriptions, transfers, profile, and requests.
- Agent shell, dashboard, deposit, withdrawal, transactions, notifications, and profile.
- Administrator shell, dashboard, users, agents, transactions, reports, payroll, plans, branding/settings, banners, pockets, and detail/form pages.
- Error, empty, loading, validation, notification, print, and confirmation states.

Representative pages are migrated first to prove each primitive, then sibling pages adopt the same classes without altering business logic.

## Accessibility and Interaction

- Maintain logical heading order and meaningful landmarks.
- Provide visible `:focus-visible` states with sufficient contrast.
- Icon-only controls require accessible names and at least a 40 by 40 pixel target on touch layouts.
- Status must not rely on color alone.
- Alerts and validation summaries use appropriate live-region semantics where server-rendered behavior permits.
- Drawer and modal interactions preserve keyboard focus and close predictably.

## Verification

Verification combines Django response tests for representative role-based pages, structural assertions for shared landmarks and component classes, existing permission/tenant tests, static checks, and the full Django test suite. Manual browser review covers desktop, tablet, mobile, dark/light modes, long names, empty tables, validation errors, and keyboard navigation.

## Out of Scope

- A new JavaScript framework or CSS framework migration.
- Changes to financial rules, API contracts, database models, authentication, permissions, or tenant selection.
- Restoring enterprise-selectable colors.
- Native mobile application work.

