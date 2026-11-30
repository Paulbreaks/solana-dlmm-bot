# SDK integration contract

The Solana SDK is an internal dependency. Its base URL comes from `SDK_URL` and it must be reachable only on the private Docker network.

The application uses it for wallet balances, pool information, wallet creation, swaps, transfers, and liquidity placement/removal. A successful response is a JSON object with `success: true`. Write operations use `WRITE_REQUEST_TIMEOUT`; reads use `READ_REQUEST_TIMEOUT`.

Do not expose SDK endpoints through a public reverse proxy and do not record signing payloads in logs.
