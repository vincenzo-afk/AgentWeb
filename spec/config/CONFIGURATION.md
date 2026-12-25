# Configuration

## Configuration sources (precedence, highest first)

1. Request fields, such as `mode`, `output_format`, `max_chars`, or a monitor's `frequency` and `change_policy` ([../api/REQUEST_SCHEMA.md](../api/REQUEST_SCHEMA.md))
2. Command-line flags of `agentweb` and `agentweb-mcp`: `--host`, `--port`, `--data`, `--transport`, `--worker`, `--poll`
3. Environment variables and platform secrets (see [ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md))
4. System defaults (see [DEFAULTS.md](DEFAULTS.md))

There is no configuration file, and there are no settings per organization. Ranking cannot be changed in a request; use connectors or ranker plugins in Python code ([../extensibility/PLUGIN_SYSTEM.md](../extensibility/PLUGIN_SYSTEM.md)).

## Principles

- No secret values in configuration files committed to source control — see [../../docs/security/secrets-management.md](../../docs/security/secrets-management.md).
- Target, not implemented: changes to configuration that affect cost or safety are audited. Environment variables are not recorded today; see [../observability/AUDITING.md](../observability/AUDITING.md) for what is.
