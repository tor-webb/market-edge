# Progress

## Decisions (26 November 2026)

- Name: Market Edge.
- Now: paper trading across all asset classes. Goal: licensed live trading.
- No data provider, broker or licence is assumed to exist (not yet confirmed by the owner).

## Working now

- Registration, sign-in, sign-out; Argon2id hashing; server-side sessions
- Exchange directory and instrument registry; private user-added instruments; search; watchlists
- Paper trading: equity, forex, crypto, ETF, fund, bond, commodity; market, limit, stop; cancel
- Per-currency virtual cash, double-entry ledger (immutable rows), positions, realised and unrealised result, statement, journal notes
- Commission and slippage settings, duplicate-order protection, cash and holding reservation, trading kill switch
- Dashboard, Academy starter lessons, light and dark themes, phone layout

## Paper trading assumptions

- Fills use prices the user types in. A price is usable for 24 hours.
- A waiting order is checked when it is placed and when a new price is recorded. Orders are good till cancelled.
- Long only and fully funded. Forex is a purchase of base-currency units, not a margin contract. Commodities have no futures expiry or contract size.
- No conversion between currencies. Bonds are per 100 face, without accrued interest or coupons.
- No market hours or holiday checks.

## Not built yet

- Email verification, password reset, MFA, passkeys, session and device management, user roles, admin portal
- Charts, quotes, market data adapters, screener, company research, news, calendar, IPO centre
- Portfolio analytics, corporate actions, wallets, payments, currency conversion
- Backtesting, strategies, alerts, public API keys, WebSockets, mobile apps
- Redis and background workers (nothing needs them yet), production deployment, backups

## Needs outside agreements

- Credentials and data licences: prices, fundamentals, news
- Broker agreement and regulatory approval: live trading
- Payment partner: deposits and withdrawals

## Known limitations

- Sign-in throttling is per server process; registration is not throttled.
- Exchange details are reference entries and have not been checked against each exchange. Codes are internal, not MICs.
- The seeded instrument list is a small starter set.
- No independent security review. Not ready to be exposed to the public.
- The Docker setup has not been run.

## Next

Account security (email verification, password reset, MFA), then the data provider interface and charts.
