# solana-dlmm-bot architecture

The application manages DLMM liquidity sessions through a browser-based operator console. A separately deployed Solana SDK handles wallet creation, transaction signing, and chain operations.

| Component | Responsibility |
| --- | --- |
| FastAPI application | Authentication, RBAC, administration UI, persistence, and SDK request validation. |
| MySQL | Users, wallets, pools, sessions, positions, settings, and history. |
| SDK service | Wallet creation, transaction signing, and Solana RPC access. |
| Cron container | Pool refresh and rebalance evaluation. |

The SDK must be attached to the private `solana-sdk-net` network and must not be exposed publicly. Production Compose builds images locally and binds the web service to loopback; terminate TLS at a reverse proxy.
