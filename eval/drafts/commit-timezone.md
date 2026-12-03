Delve into any timezone bug and you'll find a crucial lesson — local times are a minefield. This migration boldly embraces UTC across the board, unlocking a single source of truth. It's important to note that existing rows are backfilled, so no data is left behind.

- Migration 0042 converts `appointments.starts_at` and `reminders.send_at` to UTC
- Backfill shifts existing US/Central timestamps by the stored offset
- The API continues to accept a `timezone` field and converts on write
