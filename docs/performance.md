# EasyWallet: deployment performance checks

These changes reduce network round trips without changing the transaction,
balance, commission, savings-plan or authorization rules. Render retains
PostgreSQL connections for up to 60 seconds and checks their health before
reusing them. This is not a shared connection pool.

The anonymous default-enterprise branding cache lasts 15 seconds and contains
only data used to render the public context. Scheduled banner visibility is
checked on every request. Committed model edits invalidate the cache in the
current process; other workers (and edits made on a separate Windows server)
may take up to 15 seconds to observe changes. No authenticated financial
context is cached. Set PUBLIC_BRANDING_CACHE_SECONDS = 0 in Django settings
to disable this cache if needed.

## Read-only index review

Run the following in psql on the Windows PostgreSQL server, connected to the
intended database. The statements below inspect existing indexes and query
plans, without modifying the schema or rows.

```sql
SELECT schemaname, tablename, indexname, indexdef
FROM pg_indexes
WHERE tablename IN (
  'savings_transaction', 'accounts_chatmessage',
  'savings_passbookprintedentry', 'savings_savingplans',
  'savings_payrollentry', 'savings_userfee'
)
ORDER BY tablename, indexname;

EXPLAIN SELECT count(*) FROM savings_transaction
WHERE status IN ('PENDING', 'WAITING_VALIDATION');

EXPLAIN SELECT count(*) FROM savings_transaction
WHERE status = 'PENDING' AND type = 'AGENT_REQUEST';

EXPLAIN SELECT * FROM savings_transaction
ORDER BY created_at DESC LIMIT 8;
```

A sequential scan may be the best plan for small tables or nonselective
filters. Only consider a targeted index if measurements show a bottleneck;
review the plan, existing indexes, write overhead and maintenance window
first. Do not add speculative indexes or unreviewed schema migrations to
the live database. No migrations are required by this commit.

## Regression checks and timing

Run the new tests in a development environment with the project's dependencies
installed and production mode disabled; do not target the live database:

```powershell
$env:PRODUCTION = "0"
$env:DEBUG = "0"
.\venv\Scripts\python.exe manage.py test accounts.test_performance admins.test_public_branding --settings=config.settings
```

Compare repeated warm GET requests before and after deployment:

```powershell
1..5 | ForEach-Object {
  curl.exe -sS -o NUL -w "HTTP %{http_code} TTFB %{time_starttransfer}s total %{time_total}s\n" https://easywallet-staging.onrender.com/accounts/login/
}
```

A healthy login response is not sufficient to verify every authenticated
workflow. Test login, dashboard, read-only transaction history, and approved
test-account operations separately in staging. Do not use real transactions
for load tests.
