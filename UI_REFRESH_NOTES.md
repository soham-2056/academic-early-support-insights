# UI refresh and existing PostgreSQL notes

## UI/UX refresh

- Replaced the light generic sidebar with a dark navy workspace navigation and clearer active states.
- Added a high-contrast dashboard hero, refined KPI cards, consistent spacing, typography, shadows, color tokens and responsive behavior.
- Improved chart containers, table headers/rows, search inputs, action buttons, dialog forms, attendance calendar and management pages.
- Added active-section highlighting while scrolling the dashboard.
- Updated Chart.js colors, tick labels, tooltips, animation and bar styling.
- Added a cache-busting stylesheet version so the browser loads the new design.

## Existing PostgreSQL database

This version is PostgreSQL-only. Configure `DATABASE_URL` to point to the database already created in pgAdmin. Do not create another database or execute the same schema query again if your existing tables match `sql/schema.sql`.

`database.py` runs a real `SELECT 1` connection check. Its schema setup uses `CREATE TABLE IF NOT EXISTS` and additive column checks; it does not drop the existing database. The Windows setup script now asks before loading the included synthetic starter CSVs. Choose `N` when the existing database already contains your own data.

For local development, the expected URL format is:

```env
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/YOUR_EXISTING_DATABASE
```

Use the exact database name, username, port and password configured in pgAdmin. Do not include `.env` in a repository or share it.
