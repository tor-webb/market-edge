# Progress

## Decisions (26 November 2026)

- Name: Market Edge.
- Now: paper trading across all asset classes. Goal: licensed live trading.
- No data provider, broker or licence is assumed to exist (not yet confirmed by the owner).

## Working now

- Registration, sign-in, sign-out; Argon2id hashing; server-side sessions
- Two-step login (authenticator app) with one-time recovery codes; needs `SECRET_KEY`
- Email confirmation and password reset over SMTP; off until SMTP settings are filled in
- Password change; list and sign out devices; back-off on wrong two-step codes
- Exchange directory and instrument registry; private user-added instruments; search; watchlists
- Paper trading: equity, forex, crypto, ETF, fund, bond, commodity; market, limit, stop; cancel
- Per-currency virtual cash, double-entry ledger (immutable rows), positions, realised and unrealised result, statement, journal notes
- Commission and slippage settings, duplicate-order protection, cash and holding reservation, trading kill switch
- Dashboard, Academy starter lessons, light and dark themes, phone layout

- Simulated prices (invented) with daily candlestick, volume and 20-day average charts
- Paper accounts choose simulated or typed prices at creation
- AI assistant (Claude API), off until `ANTHROPIC_API_KEY` is set; daily caps per user and in total

- Emailed 6-digit code at sign-up and sign-in (when SMTP is set), unless the account uses an authenticator app
- ID document and selfie upload with manual admin review, off unless `KYC_ENABLED=true`
- Redesigned workspace: sidebar, simulated price ticker, dashboard, heatmap, landing page

## Identity verification

- A person compares the photos. There is no face matching, liveness check or document authenticity check.
- Photos are re-encoded and encrypted with a key derived from `SECRET_KEY`. Losing or changing that key makes them unreadable. Database backups keep deleted photos until the backups expire.
- Make a reviewer with `python -m app.make_admin <email>`; they must use an authenticator app and cannot review themselves.
- Before turning it on with real people: register with the Office of the Data Protection Commissioner (financial services have no size exemption), publish a privacy notice, decide how long to keep photos, and get legal advice. Biometric data is treated as sensitive.
- Nothing is yet gated on verification, because there is no live trading.

## Supabase (later)

- The app uses plain PostgreSQL, so it should need only `DATABASE_URL` (in the form `postgresql+psycopg://...`). Not tested against Supabase.
- All tables have row level security enabled with no policies, to keep them out of Supabase's data API. New tables must do the same; a test enforces it.
- The app must connect as the table owner. Run migrations with that same role.

## Simulator

- Prices are invented from the instrument and the time. They start near 100 and are unrelated to real prices, correlations, market hours or liquidity. The series is computable from the code, so it must never be used for competitions or anything of value.
- Waiting orders are checked only when placed or when the paper page is loaded or refreshed. Moves in between are missed.

## AI assistant

- Sends only what the user types. It cannot see accounts or place orders. Chats are not stored.
- Tested with a stand-in only; never called with a real key. Answer quality is untested.

## Paper trading assumptions

- Fills use the account's price source. A typed price is usable for 24 hours.
- A waiting order is checked when it is placed and when a new price is recorded. Orders are good till cancelled.
- Long only and fully funded. Forex is a purchase of base-currency units, not a margin contract. Commodities have no futures expiry or contract size.
- No conversion between currencies. Bonds are per 100 face, without accrued interest or coupons.
- No market hours or holiday checks.

## Not built yet

- Passkeys, login notifications, staff roles beyond one admin flag, full admin portal
- Real quotes, market data adapters, intraday and advanced charts, screener, company research, news, calendar, IPO centre
- Portfolio analytics, corporate actions, wallets, payments, currency conversion
- Backtesting, strategies, alerts, public API keys, WebSockets, mobile apps
- Redis and background workers (nothing needs them yet), production deployment, backups

## Needs outside agreements

- Credentials and data licences: prices, fundamentals, news
- Broker agreement and regulatory approval: live trading
- Payment partner: deposits and withdrawals

## Known limitations

- Sign-in throttling is per email address and per server process. Someone can deliberately block another person's sign-in for a few minutes at a time, or use up their reset emails. Registration and attempts across many addresses are not limited. Fix before public launch: per-client limits using an IP set by a trusted proxy.
- Registration reveals whether an email already has an account.
- Where the only second step is an emailed code, whoever controls the mailbox can reset the password and sign in. An authenticator app is stronger.
- With email not configured there are no emailed codes: sign-in needs the password only.
- Email sending has been tested with a stand-in only, never with a real mail server.
- There is no way to recover an account if both the authenticator and all recovery codes are lost.
- Exchange details are reference entries and have not been checked against each exchange. Codes are internal, not MICs.
- The seeded instrument list is a small starter set.
- Sign-in code had one automated review by a separate AI agent (27 November 2026). The fixes for its findings are covered by tests but were not re-reviewed. Sign-in codes and identity upload had the same kind of single review on 29 November 2026. No professional security audit. Not ready to be exposed to the public.
- The Docker setup has not been run.

## Next

The data provider interface, then the screener.
