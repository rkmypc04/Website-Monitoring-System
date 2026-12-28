# Website Uptime Monitor — GitHub Actions + GitHub Pages

## Add websites
Edit `websites.json` and add entries:
```json
[
  {"name": "My Website", "url": "https://example.com"},
  {"name": "Second Website", "url": "https://your-domain.com"}
]
```
Commit the change to the default branch.

## Enable Actions write access
Repository → Settings → Actions → General → Workflow permissions → select **Read and write permissions** → Save.

## Enable GitHub Pages
Repository → Settings → Pages → Build and deployment:
- Source: Deploy from a branch
- Branch: `main` (or your default branch)
- Folder: `/docs`
- Save

## Run first check
Repository → Actions → Website uptime checks → Run workflow.
The workflow also runs on a cron schedule every 10 minutes (UTC). GitHub scheduled jobs can be delayed, especially during busy periods, and are not an exact-time SLA.

## Notes
- This design does not depend on a Render web server.
- It checks HTTP response codes: 200–399 = UP; 400+ and request failures = DOWN.
- First check establishes baseline and does not create an alert.
- Results and transition alerts are committed to `docs/status.json`.
- GitHub Actions has usage limits and scheduled workflows are best-effort, not guaranteed monitoring.
- GitHub Pages is a public static site for public repositories. Do not put secrets or private URLs in `websites.json`.
