# Cron jobs

The cron image runs `scripts/pool_update.py` every minute and `scripts/rebalance.py` every two minutes, delayed by 30 seconds. Both use `/tmp/dlmm.lock` to prevent overlap.

Logs live in the `cron_logs` Docker volume and are truncated weekly. Do not log private keys, encrypted signing material, session cookies, or complete SDK payloads.
