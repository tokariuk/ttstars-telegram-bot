# Multi-currency pricing for fiat payments

Date: 2026-12-13
Status: approved, implemented on `feat/multi-currency-pricing`

## Intent

Let users pay in their local currency (UAH via Monobank, RUB via Platega)
without changing what the business earns. Today every price is defined in USD
cents and the provider converts at invoice time, but the rate used is not
recorded and display is mostly USD. This change makes the local amount explicit,
deterministic and auditable.

## Goals

- Show and charge the exact amount the selected payment method will take.
- Keep the USD cent as the single unit of account for balances, referrals,
  payouts and metrics.
- Lock the FX rate at order creation and never re-derive it later.
- Make rounding always work in the merchant's favour.
- Remove the built-in underpayment discount on Monobank.

## Non-goals

- Multi-currency ledgers (balances stay in USD cents).
- Holding user funds in UAH/RUB.
- Crypto providers (TON/USDT) keep their own asset units.
- Translating the whole storefront catalogue into local currency. The local
  price appears with the chosen payment method, which is the amount that will
  actually be charged.

## Approaches considered

1. **Display currency + locked rate (chosen).** USD stays the ledger; the
   provider's currency is a checkout concern. Small change, no risk to
   balances, refunds or payouts.
2. **Local price books.** Round local prices per pack. Rejected: star counts are
   arbitrary from 50 to 10,000, so a price book cannot cover the product; a
   formula is needed, which is approach 1.
3. **Multi-currency ledger.** Rejected: large migration, refund/referral/payout
   complexity and FX exposure on stored balances.

## Design

### Currency and amount

- `app/money.py` owns fiat minor units (`USD`, `EUR`, `UAH`, `RUB` = exponent 2),
  conversion and formatting. All money stays integer minor units; `Decimal` is
  used only at boundaries. No floats.
- `ProviderAmountQuote` carries `currency`, `amount_major` (Decimal for provider
  requests), `amount_minor` (persisted integer) and the FX metadata.

### Where the currency comes from

The payment method determines the currency: Monobank → UAH, Platega → RUB (or
its configured currency), crypto → its asset. Language is not used to guess a
currency because language and payment method are independent.

### Rounding policy

- Customer-facing conversion uses `ROUND_CEILING` (Monobank whole hryvnia,
  Platega kopecks). Rounding never lowers the charge.
- Crediting uses the fixed `amount_cents` stored on the order; a later rate move
  cannot change what the user receives.

### FX snapshot

`store_orders` and `balance_topups` gain nullable
`fx_rate NUMERIC(18,8)`, `fx_rate_at TIMESTAMPTZ`, `fx_rate_source VARCHAR(16)`
(migration `021`). Sources: `config`, `public_api`, `identity`. Refunds and
reconciliation use the stored values.

### Payment confirmation

- Monobank's `amount_tolerance_percent` now defaults to `0` (and `.env.dist`
  matches): an underpayment is rejected instead of being credited at the full
  order amount. Operators can still opt into a tolerance explicitly.
- Overpayments remain accepted; only the order amount is credited.

### API and UI

- `POST /orders/quote` returns `payment_amount_minor/text` (provider invoice
  amount) and `payment_total_minor/text` (payer total incl. on-top fees), plus
  `fx_rate`, `fx_rate_at`, `fx_rate_source`.
- `OrderResponse` exposes the persisted values.
- Telegram checkout shows the local payer total for any fiat provider, falling
  back to USD for legacy orders without a rate snapshot.

## Invariants

1. `credited_usd_cents == order.amount_cents` regardless of the paid local amount.
2. `payment_total_minor >= to_minor_units(net_usd), and fees are never absorbed
   by rounding down.
3. No float arithmetic touches money.
4. A persisted order never recomputes its FX rate.

## Tests

- `tests/test_money.py` — minor units, ceiling rounding, formatting.
- `tests/test_platega_pay.py` — ceiling conversion and rate metadata.
- `tests/test_monobank_pay.py` — invoice/preview metadata, default underpayment
  rejection, explicit tolerance still works.
- `tests/test_stars_order_pricing.py` — payer total for on-top and invoice-charged
  providers.

## Follow-ups

- Optionally remember the last used currency/provider per user for a better
  default in the Mini App.
- Add an admin view of the stored FX snapshot for support.
