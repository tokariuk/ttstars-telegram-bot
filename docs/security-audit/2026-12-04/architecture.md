# Architecture and trust boundaries

Target: `ttstars-telegram-bot` @ `954e24b` (2026-12-04)

## Process topology

One Python process serves three roles:

- aiogram dispatcher (webhook or long polling) for the Telegram bot;
- FastAPI HTTP app (`app/factory/telegram/fastapi.py`) exposing payment webhooks, Mini App API, metrics, health, legal pages;
- background poller for pending orders/top-ups (same event loop).

Data stores: PostgreSQL (async SQLAlchemy + Alembic), Redis (sessions, caches, locks, idempotency).

## Entry points

| Surface | Path | Auth |
|---|---|---|
| Telegram updates | `config.telegram.webhook_path` | `X-Telegram-Bot-Api-Secret-Token` |
| CryptoBot | `/crypto-pay/webhook` | HMAC over raw body |
| TON Pay | `config.ton_pay.invoice_webhook_path` | none (re-verified upstream) |
| Platega | `/platega-pay/webhook` | static `X-MerchantId` + `X-Secret` |
| xRocket | `/xrocket-pay/webhook` | HMAC + timestamp window |
| LZT | `/lzt-pay/webhook` | none (re-verified upstream) |
| Heleket | `/heleket-pay/webhook` | HMAC + optional IP allowlist |
| Mini App API | `/v1/**` | bearer session in Redis |
| Admin API | `/v1/admin/**` | bearer session + `user.id == admin_chat_id` |
| Metrics | `/api/metrics/**` | none |
| Health | `/health/**` | none |
| Legal | `/miniapp/legal/**` | none |
| Static | `/assets/**` | none |

## Trust boundaries

1. **Provider → webhook.** Payment callbacks are untrusted input. Most handlers re-query the provider before crediting, so the real boundary is *which* provider object is queried and whether it is bound to the local order (amount, currency, reference).
2. **Client → Mini App API.** Untrusted. `initData` HMAC is verified correctly; the session token is the only credential afterwards.
3. **Telegram client → bot.** Any Telegram user can send arbitrary `callback_data`, `/start` payloads and inline queries. Identity is trustworthy (update comes from Telegram), intent is not.
4. **App → Fragment wallet.** Highest-value boundary: `FRAGMENT_WALLET_MNEMONIC` in `.env` controls the hot wallet. Anything that reaches process environment or container filesystem reaches the wallet.
5. **Host → containers.** `env_file: .env` gives the bot container every secret; Postgres/Redis containers must never share a filesystem path with the project.

## Sensitive data

- Wallet: mnemonic, Fragment cookies, wallet API key.
- Payment providers: API tokens/keys for six providers.
- Users: balances, order history, payout wallets, Telegram identity.
- Business: revenue, total held balance (currently public via metrics).

## Out of scope

- Live infrastructure (host firewall, cloud IAM, DNS, TLS) — only repository files were reviewed.
- Third-party provider internals.
- Dependency CVE enumeration beyond lockfile/pinning review.
