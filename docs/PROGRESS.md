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

- Simulated prices (invented); candles of 5m, 15m, 30m, 1h, 4h, 1d and 1w
- Indicators: SMA, EMA, WMA, VWAP, RSI, MACD, Bollinger bands, ATR, ADX, Stochastic, CCI, OBV, rate of change, Parabolic SAR, Ichimoku, volume average
- Practice futures (long and short, margin, forced close, expiry)
- Rule-based trading bots and backtests, with a background worker
- Demo wallet with 10,000 virtual USD, transfers between wallets, demo token launches and demo staking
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
- Waiting orders are checked when placed, when the paper page is loaded, and about every 30 seconds by the worker. Moves in between are missed.
- There is no 1-minute candle: the simulator has no detail finer than 5 minutes.

## Indicators

- Compared once against the `ta` Python library on generated candles (not a project dependency). All matched except Parabolic SAR, which differed on 65 of 900 candles: here the stop is limited to the last two candles' range before testing for a reversal, `ta` tests first. This is believed to be the original Wilder rule but was not checked against a second library.
- Ichimoku shows each span where it applies to a candle. The cloud shading, forward projection and lagging line are not drawn.
- Charts use default lengths. Bot rules can change them.

## Practice futures

- Five made-up contracts (gold, silver, bitcoin, euro/dollar, a US index fund), in USD, on simulated accounts only. The futures price equals the simulated spot price.
- 10% initial and 5% maintenance margin, month-end expiry, market orders only, at most 20 open per account. No daily settlement, funding or order book.
- Forced closes and expiry are checked by the worker, when the futures or paper page loads, and before any new order. A fast move can lose more than the margin and leave cash negative.

## Bots and backtests

- Long only, one buy rule and one sell rule, optional stop loss, take profit, buys per day and daily realised loss limit. At most 10 per user. Simulated accounts only; there is no path to real money.
- Bot orders pass the same checks as manual ones. Stop, stop-all and `TRADING_SUSPENDED` halt them; a bot that hits an error is stopped. Stopping does not sell. While trading is suspended, stop losses do not run.
- The worker judges rules once per finished candle and stop/target about every 30 seconds. If it is down, nothing runs.
- Backtests use one instrument and up to 1000 candles. Fills are at the next open (live bots fill when the worker next runs), stop is assumed before target, and there is no liquidity, partial fill or out-of-sample testing. Results on invented prices say nothing about real markets.

## Demo wallets, tokens and staking

- A wallet is a paper account. A user with none gets one called Demo with 10,000 virtual USD the first time accounts are loaded. Virtual funds can still be added by hand.
- Centralised: balances are rows in this database. Nothing is on a blockchain and nothing here is decentralised. A decentralised version would need smart contracts, user-held keys and an independent audit.
- Transfers move cash balances and demo tokens to any wallet by address. Trading holdings cannot be sent. Transfers cannot be reversed.
- Tokens: 5 per user, fixed launch supply, no price and no market. Anyone signed in can see token names and symbols; names are not moderated.
- Staking: USD earns an invented 5% a year, a token earns the rate set at launch (0 to 20%). Simple interest, credited on unstake, which adds new units.
- MEDGE is a platform demo token: 100 granted to each new demo wallet, 8% invented staking, no price or other utility. `REAL_MODE_ENABLED` exists but the code has no real provider, so real mode is always locked.
- Real mode does not exist. In Kenya the Virtual Asset Service Providers Act, 2025 and 2026 Regulations make wallet provision, exchange, token issuance platforms and related activities licensable (CBK or CMA). Get legal advice before offering any of them; staking's treatment was not established.
- Review (3 December 2026, separate AI agent) found: spam into other wallets, unlimited demo money, unbounded staking rewards. Fixed: only USD and demo tokens can be sent, a wallet takes at most 50 different assets, free-text notes are dropped on transfers to other people, add-funds is limited to 20 a hour. Not fixed, by design: demo USD can be added without a cap, and anyone can register to collect 100 MEDGE, so demo balances are not scarce. A token's supply is its launch amount only; staking rewards add new units. Anyone who knows an address can still send it a demo token or USD with no consent.
- The fixes were tested but not re-reviewed.

## AI assistant

- Sends only what the user types. It cannot see accounts or place orders. Chats are not stored.
- Tested with a stand-in only; never called with a real key. Answer quality is untested.

## Paper trading assumptions

- Fills use the account's price source. A typed price is usable for 24 hours.
- A waiting order is checked when it is placed and when a new price is recorded. Orders are good till cancelled.
- Spot orders are long only and fully funded. At most 50 waiting orders per account and 10 accounts per user. Forex is a purchase of base-currency units, not a margin contract. Commodities have no futures expiry or contract size.
- No conversion between currencies. Bonds are per 100 face, without accrued interest or coupons.
- No market hours or holiday checks.

## Not built yet

- Passkeys, login notifications, staff roles beyond one admin flag, full admin portal
- Real quotes, market data adapters, chart drawing tools, screener, company research, news, calendar, IPO centre
- Portfolio analytics, corporate actions, wallets, payments, currency conversion
- Alerts, multi-condition strategies, parameter optimisation, public API keys, WebSockets, mobile apps
- Broker connections, so no real-money or real-futures trading and no real-money automation
- Redis, worker monitoring (only a "last checked" time per bot), production deployment, backups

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
- Futures and bot code had one automated review by a separate AI agent (29 November 2026). Its nine findings were addressed and have tests (the kill switch now also blocks manual futures closes), but the fixes were not re-reviewed. The speed finding was addressed with caps only and not load-tested; the worker handles accounts one at a time.
- The Docker setup, including the worker service, has not been run.

## Next

The data provider interface, then the screener.
