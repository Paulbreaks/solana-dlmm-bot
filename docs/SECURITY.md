# solana-dlmm-bot security

- Use HTTPS and set `SESSION_SECURE=true` in production.
- Generate unique `SECRET_KEY`, `FERNET_KEY`, database passwords, and reCAPTCHA credentials outside the repository.
- Keep MySQL and the SDK private; bind the web application to loopback and terminate TLS at a reverse proxy.
- Keep `ENABLE_TEST_ROUTES=false` outside an isolated local environment.
- Rotate credentials and signing material that existed when historical database dumps were accessible.

Passwords use bcrypt; sessions are signed, httpOnly cookies. Unsafe authenticated requests require a per-session CSRF token. Encrypted signing material must never appear in an API response or log.

Never commit `.env` files, database dumps, private keys, wallet exports, production logs, or infrastructure access instructions. Use an access-controlled backup and secret-management system.

## Temporary audit exceptions

The CI runs `pip-audit` on every push and pull request. It temporarily ignores the advisory IDs listed in `.github/workflows/quality.yml` only where the audit database reports a fixed version that is not resolvable from the public Python package index or is incompatible with the current supported FastAPI dependency range.

This is not a runtime bypass and does not disable dependency installation, Ruff, or tests. The exceptions must be removed as soon as compatible published versions are available; review them before every dependency upgrade.
