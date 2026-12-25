# Secrets Management

See [docs/security/secrets-management.md](../../docs/security/secrets-management.md) for customer-facing guidance. Build-level requirements:

- Platform secrets (`DATABASE_URL`, `WEBHOOK_SIGNING_KEY`, etc. — see [../config/ENVIRONMENT_VARIABLES.md](../config/ENVIRONMENT_VARIABLES.md)) are read through the secret provider, never committed to source control. In `staging` and `production` the plain environment is refused; set `AGENTWEB_SECRET_PROVIDER=command` with a program that asks your secrets manager. `STACKEXCHANGE_API_KEY` and the `AGENTWEB_REASONING_*` values are read directly from the environment.
- Customer API keys created with `POST /admin/keys` are stored hashed, never in plaintext, per [../data/DATABASE_SCHEMA.md](../data/DATABASE_SCHEMA.md).
- Any credential a customer supplies for authenticated browser workflows ([../module-specs/BROWSER_SPEC.md](../module-specs/BROWSER_SPEC.md)) is encrypted at rest and never written to execution traces or logs — enforced as [../decisions/INVARIANTS.md](../decisions/INVARIANTS.md) item 6.
