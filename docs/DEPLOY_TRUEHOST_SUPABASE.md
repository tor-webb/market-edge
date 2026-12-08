# Deploying on a Truehost VPS with Supabase

**Status: written but not tested.** Nothing here has been run on a real server, on Supabase or with Truehost. Treat the first deployment as a trial and check each step.

This puts the website, API and background worker on one server, with HTTPS from Caddy, and keeps the database on Supabase.

## Before you start
- A Truehost **VPS or cloud server** (Linux) that allows Docker. Shared cPanel hosting will not run this. Ask Truehost to confirm.
- A domain name with an **A record** pointing at the server's IP address.
- A Supabase project. Pick the region nearest the server.

## 1. Supabase
1. Create a project and save the database password somewhere safe.
2. Open **Connect** and copy the **Session pooler** connection string. It works over IPv4, and it keeps one database connection per session, which the app's row locks need. Do **not** use the "Transaction" pooler.
3. Change the start of the address from `postgresql://` to `postgresql+psycopg://` and add `?sslmode=require` at the end.
4. The app connects as the `postgres` role, which owns the tables. Every table has row-level security switched on with no policies, so Supabase's built-in public API can read nothing. You can also turn that API off in the project settings, since this app does not use it.

## 2. The server
1. Log in over SSH. Create a normal user, turn off password login for SSH, and enable a firewall that allows only ports 22, 80 and 443.
2. Install Docker (see docs.docker.com/engine/install). Check `docker compose version` works.
3. Get the code: `git clone https://github.com/tor-webb/market-edge.git` (the repo is private, so use a deploy key or token).
4. `cp .env.production.example .env.production`, then edit it:
   - `DOMAIN` and `WEB_URL` (with `https://`)
   - `SECRET_KEY` from `openssl rand -hex 32`
   - `DATABASE_URL` from step 1
   - leave `KYC_ENABLED=false` unless you may lawfully collect ID images (see PROGRESS.md)
5. `chmod 600 .env.production`.

## 3. Start
```
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
docker compose -f docker-compose.prod.yml logs -f api worker
```
The API container runs the database migrations and loads the starting data every time it starts. Wait for "Application startup complete", then open `https://your-domain`.

## 4. Check it works
- The landing page loads over HTTPS with the padlock.
- Create an account. A new demo wallet shows 10,000 USD.
- Run a paper trade on the Paper Trading page.
- Open Bots, save and start a bot. After a minute the bot shows a recent "Last checked" time. If it says "never", the worker is not running.
- In Supabase **Table Editor**, tables such as `users` and `ledger_entries` exist.

## 5. Keep it healthy
- **Backups:** use Supabase's backups (check what your plan includes) and test a restore.
- **Updates:** `git pull`, then rerun the `up -d --build` command. Patch the operating system regularly.
- **Emergency stop:** set `TRADING_SUSPENDED=true` in `.env.production` and restart the containers. Trading and bots stop.
- **Email codes** need SMTP settings. Without them, email codes, verification and password reset stay off.
- **Not set up:** monitoring and alerts, log shipping, rate limits at the network edge, an independent security review. Do these before real users.

## Not covered
Real money, real trading and ID collection need licences and legal advice first. See PROGRESS.md.
