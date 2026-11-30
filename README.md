# solana-dlmm-bot

An operator-controlled web application for managing concentrated-liquidity positions on Solana DLMM pools. A separate private SDK service handles wallet creation, transaction signing, and chain operations.

This software can execute real asset operations. Use only wallets and funds you control, review every strategy before enabling automation, and keep the SDK on a private network.

## Architecture

- **FastAPI + Jinja** — authenticated administration interface and JSON endpoints.
- **MySQL** — sessions, positions, wallets, strategy modes, and transaction history.
- **Private Solana SDK** — chain-facing and signing operations; not included here.
- **Cron worker** — pool refresh and rebalance checks under a shared lock.

## Quick start

1. Copy `.env.example` to `.env`; replace every placeholder with a unique secret.
2. Make the SDK available on the private `solana-sdk-net` Docker network.
3. Start development: `docker compose -f docker-compose.dev.yml up --build`.
4. Create an initial administrator directly in the database using a bcrypt password hash. See [docs/USAGE.md](docs/USAGE.md).

The repository contains no database dump, keys, accounts, or default administrator.

## Documentation

- [Architecture](docs/ABOUT_PROJECT.md)
- [Operating guide](docs/USAGE.md)
- [Bot logic](docs/BOT_LOGIC.md)
- [Security model](docs/SECURITY.md)
- [SDK contract](docs/REST_API.md)

## License

MIT — see [LICENSE](LICENSE).
