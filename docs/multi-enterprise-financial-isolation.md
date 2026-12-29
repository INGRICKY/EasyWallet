# Multi-enterprise financial isolation

## Current boundary

The current delivery provides enterprises, memberships, active-enterprise
selection, enterprise settings, branding, documents, and enterprise-owned
home banners. It does **not** yet isolate financial data. Only the default
EasyWallet enterprise should process real financial operations until this
second delivery is complete.

## Required model ownership

Add a required, indexed `enterprise` foreign key through nullable/backfill/
required migrations to:

- `PlanConfiguration` and `SavingPlans`
- `Deposit`, `Withdrawal`, `Transfer`, and `Transaction`
- `PocketAdmin` and `Pocket`
- `AgentPayroll`, `PayrollEntry`, and `UserFee`
- `SavingAccount`, `PassbookPrintedEntry`, and `PassbookPrinterSettings`
- `SystemNotification` and `Incident`
- `DeviceWorkstationPreference` and `DeviceJob`
- `ChatMessage` if chat must remain inside an enterprise

Change global uniqueness and one-to-one assumptions to enterprise-scoped
constraints. In particular, `PlanConfiguration.plan_type`, admin pockets,
agent pockets, printer settings, and workstation preferences must be unique
inside an enterprise rather than across the whole platform.

## Required query isolation

Every HTML view, JSON endpoint, form queryset, context processor, service,
model helper, admin action, report aggregation, background job, and device
callback must derive its enterprise from validated server-side request or job
state and filter by it. Never authorize access from a submitted
`enterprise_id` alone.

Priority global queries to remove include:

- dashboard totals and recent transactions in `accounts/views.py`
- financial report aggregates in `admins/views.py`
- plan, payroll, notification, incident, client, employee, and pocket lists
- `PocketAdmin.objects.first()` and other first-admin fallbacks
- global plan-configuration lists and statistics
- pending transaction previews in context processors
- public or device operations that resolve objects only by primary key

## Migration order

1. Add nullable enterprise keys.
2. Backfill every row to the default enterprise using relationship-based
   derivation where possible.
3. Add composite constraints and indexes.
4. Change keys to required.
5. Scope read paths and reports.
6. Scope write paths and server-side ownership assignment.
7. Remove global fallback helpers.
8. Permit creation of a second production enterprise only after isolation
   tests and reconciliation pass.

## Acceptance tests

For two enterprises with overlapping roles and similar records, prove that:

- members can list, retrieve, create, update, and delete only their tenant's
  objects;
- foreign primary keys produce 404/permission denial without side effects;
- totals, balances, payroll, reports, notifications, and print queues contain
  no foreign rows;
- transfers define and enforce an explicit cross-enterprise policy;
- idempotency keys and transaction codes cannot collide incorrectly;
- inactive enterprises and memberships cannot perform operations;
- switching enterprise changes all financial screens consistently;
- the default-enterprise backfill preserves pre-migration balances exactly.
