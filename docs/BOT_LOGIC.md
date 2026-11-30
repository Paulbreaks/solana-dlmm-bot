# Bot logic

Each active session owns one wallet and one DLMM position. The cron worker serializes jobs with a shared file lock.

1. Pool data refreshes every minute.
2. Every two minutes, the worker checks whether active positions remain in range.
3. On a configured trigger, it removes prior liquidity through the SDK.
4. It saves position history and calculates a new range from the selected trade mode.
5. It places new liquidity only when balances remain above configured SOL reserves.

Triggers are standard range exit, bin-distance limit, and a position-timeout placeholder. SDK writes use `WRITE_REQUEST_TIMEOUT`; reads use `READ_REQUEST_TIMEOUT`.
