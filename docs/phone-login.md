# Email or telephone login

The existing `/accounts/login/` page accepts an email address or a unique
telephone number for a client (USER) or employee (AGENT). Their existing
account password is required in both cases. Admin and superadmin accounts
continue to use email.

Haiti's eight-digit format, +509, 00509, and bare 509 prefixes are equivalent.
Spaces (including common nonbreaking spaces), dots, parentheses and hyphens
are ignored. For other countries use the explicit international + or 00
prefix. This is identifier matching, not SMS/phone ownership verification.

No existing telephone values are changed. A phone number shared by multiple
accounts (including inactive accounts) is not accepted as a login identifier.
Use email until an authorized administrator verifies and corrects the
duplicate. An inactive or blocked account cannot gain access by phone.
Password reset continues through the existing email flow.

The login form delegates password and session handling to django-allauth
64.0.0, with the resolved account email so its existing per-account rate
limits also apply to phone attempts. Render and Windows inherit the same
base Django setting. There is no schema migration and there are no new
dependencies.

To run regression tests in a development environment with project dependencies
installed, using the local SQLite test database rather than live PostgreSQL:

```powershell
$env:PRODUCTION = "0"
$env:DEBUG = "0"
.\venv\Scripts\python.exe manage.py test accounts.test_phone_login accounts.tests --settings=config.settings
```
