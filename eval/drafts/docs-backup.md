Backups are the unsung heroes of our infrastructure tapestry — furthermore, this runbook makes restores seamless. It's important to note that every figure below was verified against last quarter's drill, underscoring a robust posture.

- Full snapshots run daily at 02:00 UTC via the `nightly-snapshot` cron job
- Snapshots land in the `acme-vault-backups` bucket, encrypted with key `vault-2026`
- Keep 30 days of dailies plus 12 monthlies; prune on the 1st
- A restore is a single command: `bin/restore --date YYYY-MM-DD`, typically done in 40 minutes
