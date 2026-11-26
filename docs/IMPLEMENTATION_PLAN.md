# Market Edge: implementation plan

Draft, 26 November 2026. Inputs: the PANAFRICA master specification and the Market Edge design PDF. The repository is empty, so there is no existing code to preserve.

## 1. Verdict

The software can be built in stages. It is a multi-month programme, not one session. Real prices, live trading, payments and custody also depend on contracts and licences that code cannot supply.

## 2. Where the two documents differ

| Topic | Specification | Design PDF | Proposed |
|---|---|---|---|
| Name | PANAFRICA | Market Edge | Market Edge, held in one config value |
| Navigation | 24 items | 6 sections | 6 top sections, other modules nested inside them |
| Education | Not listed | Market Academy | Include; static lessons, no data dependency |
| Figures | No fabricated data | Sample figures, labelled | Empty and "not configured" states; samples only in a labelled demo mode |
| Cover claims | Mark delay status on every quote | "Live prices", "Real-time data" | Drop these claims until a feed supports them |

Also: the spec lists BRVM twice (the second entry is its full name), so it gets one registry record. The third-party terminal screenshots in the PDF are inspiration only and will not go into the repository.

## 3. Architecture

A modular monolith:

- `apps/web`: Next.js, TypeScript, Tailwind, TradingView Lightweight Charts
- `apps/api`: Python FastAPI, one module per domain, versioned under `/api/v1`
- PostgreSQL with migrations; Redis; a background worker
- Docker Compose for local work; GitHub Actions for tests

One deviation from the spec: no separate Node gateway until there is a reason for one. Money uses decimal types throughout.

## 4. Phases

Each phase ends with passing tests and an updated progress document.

| Phase | Delivers | External dependency |
|---|---|---|
| 1 Foundation | Project structure, sign-up and login, database, exchange and instrument registries, dashboard shell, search, watchlists, responsive dark/light UI | Hosting and email service to go public |
| 2 Market intelligence | Provider adapters, ingestion, quote model, charts, company profiles, screener, news, calendar, Academy | Data and news licences |
| 3 Accounts | Portfolios, double-entry ledger, statements, corporate actions | Payment partners for real money |
| 4 Trading | Order management, risk checks, paper trading, broker interface, reconciliation | Price data; broker agreement for live orders |
| 5 Multi-asset | Forex, crypto, ETFs, bonds, commodities | Provider coverage and licences per asset |
| 6 Intelligence | Indicators, scanner, strategy builder, backtests, alerts | Historical data |
| 7 API and mobile | Public API, WebSockets, developer portal, Expo app | Data redistribution rights; app store accounts |
| 8 Operations | Admin, compliance, security review, production deployment | Legal and security reviewers |

Security, permissions and audit logging start in Phase 1; they are not left to Phase 8.

### Phase 1 order of work

1. Skeleton, Docker Compose, CI
2. Database schema and migrations
3. Authentication with Argon2id, email verification, sessions, roles
4. Exchange registry (unverified fields stay marked unverified) and instrument registry
5. Design system and app layout following the PDF
6. Dashboard, market overview, search, watchlists
7. End-to-end tests

## 5. Data and licensing: first findings

A first look only; not legal advice.

- **NSE data.** The [NSE market data policy](https://www.nse.co.ke/dataservices/wp-content/uploads/nairobi-securities-exchange-market-data-policies.pdf) (version 7/2024 as retrieved) requires agreements for redistributors and charges for external display of delayed data. "Delayed" means 15 minutes. Fee amounts are in a separate price list, not checked.
- **MyStocks Africa.** Its [API page](https://mystocks.africa/african-stock-market-api) lists 12 exchanges, a sandbox with API keys, and a 15-minute delayed feed. It does not state display or redistribution rights. Ask in writing. Coverage and quality are untested.
- **Kenya, investment platforms.** A [law firm note](https://www.pmlaw.co.ke/insights/intermediary-service-platform-licence-kenya) says apps that market or distribute capital-markets products and onboard customers likely need a CMA Intermediary Service Platform Provider licence. It does not settle information-only platforms or order routing.
- **Kenya, crypto.** [Virtual Asset Service Providers Regulations, 2026](https://new.kenyalaw.org/akn/ke/act/ln/2026/134/eng@2026-07-22) are published. Their effect on this product has not been reviewed.

Not yet checked: other providers, other exchanges, brokers, payment partners and other countries.

## 6. Questions (name and first release since answered: see PROGRESS.md)

1. Name: Market Edge or PANAFRICA?
2. First release: information and paper trading only (recommended), or aiming at licensed live trading?
3. Existing relationships: any data vendor, broker or licence already in place?
