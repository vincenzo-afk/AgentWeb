# Versioning

See [docs/api/versioning.md](../../docs/api/versioning.md) for the usage-facing policy. Build-level rule: any change that alters the meaning of an existing field, removes a field, or changes required-ness requires a new major version path (`/v2`); additive fields and new optional parameters may ship within `v1`.

Today only `v1` exists. The `Deprecation: true` response header is sent for one thing: paths without the `/v1` prefix, such as `/solve`, which still work. There is no deprecation signal for single fields; add one before the first field is removed.
