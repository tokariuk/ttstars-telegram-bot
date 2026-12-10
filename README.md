# ttstars-telegram-bot
[![Author](https://img.shields.io/badge/Author-@wakaree-blue)](https://wakaree.dev)
[![Maintainer](https://img.shields.io/badge/Maintainer-@tokariuk-blue)](https://github.com/tokariuk)
[![License](https://img.shields.io/badge/License-MIT-blue)](#license)

Telegram bot and Mini App API for selling Telegram Stars:
- products: `stars`, `premium`, balance top-ups (`topup`)
- resale: users can sell Stars back and receive the payout on a TON wallet or a Ukrainian bank card
- payment methods: `CryptoBot`, `TON Pay`, `Platega`, `Monobank` (UAH card transfer), `xRocket Pay`, `LZT Market`, `Heleket`
- delivery: automated purchase via Fragment wallet flow (`bohd4nx/FragmentAPI` approach)
- balance: user balance with pay-from-balance flow and auto-refund on delivery failure
- growth: 3-level referral payouts, promo codes, gift checks (claim code + optional password)
- admin: orders, users, stats, promo codes, broadcasts, creative previews
- UI: aiogram-dialog flow with `uk`, `ru`, `en` localization
- Mini App: FastAPI `/v1` API with Telegram `initData` auth and server-side sessions

## ⚙️ System dependencies
- Python 3.14+
- Docker
- docker-compose
- make
- uv

## 🐳 Quick Start with Docker compose
- Rename `.env.dist` to `.env` and configure it
- Rename `docker-compose.example.yml` to `docker-compose.yml`
- Run `make app-build` command then `make app-run` to start the bot

Use `make` to see all available commands

## 🔧 Development

### Setup environment
```bash
uv sync
```

### Tests

Run the local unit suite without external services:

```bash
uv run python -m unittest discover -s tests -v
```

Run opt-in PostgreSQL and Redis integration tests in disposable Docker
containers:

```bash
make integration-test
```

The integration command uses only test-specific credentials and ports, then
removes its containers and temporary data. It does not contact Telegram or
payment provider APIs. Payment webhooks and the Telegram webhook adapter run
in-process against local protocol doubles.

### Lint and type checks

```bash
make lint
```

Runs `ruff format`, `ruff check --fix`, `mypy` and `pyright` over the project.

### Configure payment and delivery
- Configure public domain for webhooks and checkout links:
  - `SERVER_URL=https://trolololo.icu`
  - `TELEGRAM_USE_WEBHOOK=True`
- Fill the provider blocks you enable in `.env`:

| Provider | Env prefix | Default webhook path |
| --- | --- | --- |
| CryptoBot | `CRYPTO_PAY_*` | `/crypto-pay/webhook` |
| TON Pay | `TON_PAY_*` | `/ton-pay/webhook` |
| Platega | `PLATEGA_PAY_*` | `/platega-pay/webhook` |
| Monobank | `MONOBANK_PAY_*` | `/monobank-pay/webhook` |
| xRocket Pay | `XROCKET_PAY_*` | `/xrocket-pay/webhook` |
| LZT Market | `LZT_PAY_*` | `/lzt-pay/webhook` |
| Heleket | `HELEKET_PAY_*` | `/heleket-pay/webhook` |

- For xRocket set:
  - `XROCKET_PAY_BASE_URL=https://pay.api.xrocket.exchange`
  - `XROCKET_PAY_CURRENCY=USDT` (or any code from `/currencies/available`, e.g. `TONCOIN`, `USDC`, `BTC`)
  - `XROCKET_PAY_WEBHOOK_PATH=/xrocket-pay/webhook` (used as callback URL: `SERVER_URL + XROCKET_PAY_WEBHOOK_PATH`)
- For TON Pay set:
  - `TON_PAY_INVOICE_API_KEY` (tonconsole.com API key)
  - `TON_PAY_TONAPI_API_KEY` (tonapi.io API key, used for on-chain status checks)
  - `TON_PAY_INVOICE_WEBHOOK_PATH=/ton-pay/webhook`
- For Platega set:
  - `PLATEGA_PAY_MERCHANT_ID`, `PLATEGA_PAY_SECRET_KEY`
  - `PLATEGA_PAY_METHOD` and `PLATEGA_PAY_USD_TO_CURRENCY_RATE` for the payment method you accept
- For Monobank set:
  - `MONOBANK_PAY_TOKEN` (personal API token from https://api.monobank.ua/)
  - `MONOBANK_PAY_JAR_SEND_ID` (the jar id from `https://send.monobank.ua/jar/<id>`)
  - `MONOBANK_PAY_RATE_MARKUP_PERCENT` for your USD/UAH margin (or a fixed
    `MONOBANK_PAY_USD_TO_UAH_RATE`)
  - `MONOBANK_PAY_WEBHOOK_PATH` with a random suffix, then set the same URL as the
    personal webhook: `POST /personal/webhook` with `{"webHookUrl": "<SERVER_URL><path>"}`
  - This method accepts **Ukrainian bank cards only**; the buyer pays a P2P transfer
    with a prefilled amount and comment code. Keep a single app process: the personal
    API allows about one statement request per 60 seconds.
  - `MONOBANK_PAY_TRUST_WEBHOOK=true` (default) credits a payment from the webhook item
    in seconds and flags anything the statement does not confirm; set it to `false`
    to require statement confirmation first (up to a minute).
- Configure fee settings to keep net income positive:
  - `*_FEE_PERCENT` (gateway fee)
  - `*_PAYOUT_FEE_PERCENT` and `*_PAYOUT_FIXED_USD` (withdrawal fee)
- Configure 3-level referral percentages:
  - `PAYMENTS_REFERRAL_LEVEL1_PERCENT`
  - `PAYMENTS_REFERRAL_LEVEL2_PERCENT`
  - `PAYMENTS_REFERRAL_LEVEL3_PERCENT`
- Fill `FRAGMENT_*` in `.env` for stars delivery:
  - authenticated Fragment cookies (`FRAGMENT_COOKIES`)
  - TON wallet credentials (`FRAGMENT_WALLET_API_KEY`, `FRAGMENT_WALLET_MNEMONIC`)
  - wallet version (`FRAGMENT_WALLET_VERSION=V4R2|V5R1`)
  - mnemonic length: 24-word TON seed phrases use the wallet SDK derivation, 12-word phrases are derived via SLIP-0010 (`m/44'/607'/0'`)
  - optional static hash override (`FRAGMENT_HASH`) if auto-hash parsing fails

`FRAGMENT_COOKIES` supports both:
- full cookie header string (`stel_ssid=...; stel_dt=...; stel_token=...; stel_ton_token=...`)
- JSON object string (`{"stel_ssid":"...","stel_dt":"...","stel_token":"...","stel_ton_token":"..."}`)

### Update database tables structure
**Make migration script:**
```bash
make migration message=MESSAGE_WHAT_THE_MIGRATION_DOES
```
**Run migrations:**
```bash
make migrate
```

## 🧱 Architecture

### Dialog architecture (`aiogram-dialog`)
- Register all dialogs in `app/telegram/dialogs/registry.py`
- Keep shared helpers in `app/telegram/dialogs/common/`
- Keep each flow isolated in `app/telegram/dialogs/flows/<feature>/`:
  - `states.py` (states group)
  - `getters.py` (window data providers)
  - `actions.py` (callbacks and transitions)
  - `windows.py` (window/widget declarations)
  - `dialog.py` (dialog composition)
  - `router.py` (entry points: commands/callbacks)

### Mini App API (`FastAPI`)
- `app/endpoints/miniapp/__init__.py` registers the router and error envelope
- `app/endpoints/miniapp/routes/` — `auth`, `catalog`, `orders`, `sell`, `checks`, `profile`, `admin`
- `app/endpoints/miniapp/security.py` validates Telegram `initData`, `sessions.py` keeps server-side sessions
- CORS is configured through `TELEGRAM_MINIAPP_CORS_ORIGINS` (default `https://ttstars.xyz`)
- session and auth windows: `TELEGRAM_MINIAPP_SESSION_TTL_SECONDS`, `TELEGRAM_MINIAPP_AUTH_MAX_AGE_SECONDS`
- reverse-proxy example for the API subdomain: `nginx/api.example.conf`

## 🚀 Used technologies:
- [uv](https://docs.astral.sh/uv/) (an extremely fast Python package and project manager)
- [Aiogram 3.x](https://github.com/aiogram/aiogram) (Telegram bot framework)
- [aiogram-dialog](https://github.com/Tishka17/aiogram_dialog) (dialog manager for Aiogram 3)
- [FastAPI](https://fastapi.tiangolo.com/) (best python web framework for building APIs)
- [PostgreSQL](https://www.postgresql.org/) (persistent relational database)
- [SQLAlchemy](https://docs.sqlalchemy.org/en/20/) (working with database from Python)
- [Alembic](https://alembic.sqlalchemy.org/en/latest/) (lightweight database migration tool)
- [Redis](https://redis.io/docs/) (in-memory database for FSM and caching)
- [Project Fluent](https://projectfluent.org/) (modern localization system)

## 🤝 Contributions

### 🐛 Bug Reports / ✨ Feature Requests

If you want to report a bug or request a new feature, feel free to open a [new issue](https://github.com/tokariuk/ttstars-telegram-bot/issues/new).

### ⬇️ Pull Requests

If you want to help us improve the bot, you can create a new [Pull Request](https://github.com/tokariuk/ttstars-telegram-bot/pulls).

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
