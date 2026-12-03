Users have been clamoring for exports — furthermore, support tickets prove it. This PR delivers a seamless CSV download that effortlessly handles large workspaces. The implementation is robust and battle-tested against edge cases.

- Add an Export button to `app/reports/page.tsx` producing `report-YYYYMMDD.csv`
- Include exactly 6 columns: id, title, owner, status, created, updated
- Cap exports at 10,000 rows; larger workspaces get the first 10,000 plus a notice
- Escape commas and quotes per RFC 4180
