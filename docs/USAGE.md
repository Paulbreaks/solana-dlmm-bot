# solana-dlmm-bot operating guide

1. Copy `.env.example` to `.env` and replace every placeholder with a unique secret.
2. Create the private SDK network: `docker network create solana-sdk-net`.
3. Start development with `docker compose -f docker-compose.dev.yml up --build`.
4. Create the initial `boss` account directly in MySQL using a bcrypt password hash. Never store plaintext passwords in SQL or source control.
5. Sign in, configure pools and trade modes, and create or register wallets through the SDK.

To run a session, verify the pool, wallet, SOL reserves, and mode, then open it as a `boss`. The cron worker refreshes pools and rebalances according to the configured thresholds. Close a session to remove liquidity and release the wallet.

Only `boss` can create wallets, open sessions, swap, or transfer assets. Use staging wallets before enabling a production strategy.
