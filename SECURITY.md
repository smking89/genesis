# Security

## Reporting

Report vulnerabilities privately to the repository owner rather than opening a
public issue with exploit details, credentials or live-server endpoints.

## Command boundary

- Generated operator tokens are written to `<state>.token` with mode `600` and
  are never printed to stdout. Keep that file out of version control; `*.token`
  is ignored by Git.
- Set `KOBA_COMMAND_SECRET` in the service environment and the matching
  `Command signing secret` in the Oxide configuration. Do not commit either value.
- Enable `Require signed commands` on production bridges.
- Keep bridge endpoints behind TLS and a per-server credential.
- Receipts and nonces prevent replay; they do not replace authentication.
- The executor must remain fail-closed: an unconfigured owner/team policy must
  reject actions rather than fall back to a nearby block.
- Do not enable `Allow unowned structures` on a public server without an
  explicit server-created-structure policy.

The stub test harness does not connect to a live server and must never contain
production credentials or player identities.
