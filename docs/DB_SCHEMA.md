# Data model

- `users`: administrator identity, bcrypt password hash, role, and status.
- `wallets`: public address, encrypted signing material, ownership, and allocation state.
- `pools`, `tokens`, `trademodes`: pool metadata and strategy settings.
- `sessions`, `positions`: active liquidity lifecycle.
- `history`, `transactions`: operational record.
- `settings`: non-secret runtime parameters.

The schema is defined in [`models.py`](../models.py). Database exports are deliberately excluded from this repository.
