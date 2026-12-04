# Findings detail

Формат: `id` — `file:line` — что не так → чем это эксплуатируется → как чинить.
Машинная версия: `findings.json`.

## High

### SA-001 — `app/endpoints/telegram.py:72`
`verify_secret()` возвращает `True`, когда секрет не задан. Header обязателен, но его значение не проверяется.
**Атака:** пустой `TELEGRAM_WEBHOOK_SECRET` → POST на webhook с любым `X-Telegram-Bot-Api-Secret-Token` и Update от имени любого `from.id` (включая админа).
**Фикс:** fail-closed (401/503 при пустом секрете), `min_length` в конфиге, отказ стартовать с плейсхолдером.

### SA-002 — `app/services/crud/stars_sell_order.py:518`
`mark_rejected()` разрешает переход `PAID_HOLD → REJECTED` без возврата; `mark_refunded()` после этого уже не сработает (принимает только `PAID_HOLD`).
**Атака:** админ жмёт Reject вместо Refund → оплаченные Stars остаются у платформы навсегда.
**Фикс:** запретить REJECTED из PAID_HOLD или делать refund в той же саге; инвариант «REJECTED из PAID_HOLD ⇒ есть refund».

### SA-003 — `app/services/crud/stars_order_support/runtime_ops.py:124`
`mark_failed_and_refund` пишет `FAILED` через `_update_order`, который фильтрует **только по id** (`repositories/stars_orders.py:465`), затем отдельным commit-ом кредитует баланс (137) и отдельным — ставит маркер (150).
**Атака:** падение/истечение Redis-лока между 137 и 150 → повторная доставка падает → второй возврат. Либо устаревший воркер переводит уже `COMPLETED` заказ в `FAILED` и возвращает деньги за доставленный товар.
**Фикс:** `update_if_status(from_statuses=[FULFILLING])`, кредит + маркер в одной транзакции, ledger возвратов с `unique(order_id)`.

## Medium

### SA-004 — `app/services/crud/stars_order_support/fulfillment.py:92`
Миграция `015` копирует topup-строки из `store_orders` в `balance_topups`, **не удаляя оригиналы**. Поллер `stars_orders.list_pending_for_polling` не фильтрует `product_type`, поэтому legacy-строки опрашиваются наравне с новыми. Legacy-путь `_fulfill_topup_order` кредитует без `credited_at`/`FOR UPDATE`.
**Атака:** topup, бывший незавершённым на момент миграции, кредитуется дважды (локи `id` и `1_000_000_000+id` не пересекаются).
**Фикс:** нейтрализовать legacy-строки, добавить `credited_at` + lock в legacy-путь, unique index `(provider, provider_invoice_id)`.

### SA-005 — `app/services/crud/stars_sell_order.py:408`
Повторный `successful_payment` для того же sell-инвойса возвращает старый DTO до записи нового `telegram_payment_charge_id`.
**Атака:** повторная оплата Stars-инвойса → второй charge id нигде не сохранён, автоматический возврат невозможен.
**Фикс:** хранить все charge id (уникальный индекс), авто-возврат повторной оплаты.

### SA-006 — `app/services/crud/check.py:513`
Пароль к check: `sha256` без соли, сравнение `!=`, счётчика попыток нет, пароль длиной 1 разрешён (604-613).
**Атака:** имея код check-а, перебирать пароль онлайн без ограничений; при утечке БД — офлайн.
**Фикс:** scrypt/bcrypt, `compare_digest`, счётчик неудач с задержкой/локаутом, минимальная длина.

### SA-007 — `app/services/crud/check.py:434`
Любое исключение доставки возвращает check в `ACTIVE` (`_release_processing_check`, 578), хотя `fragment_stars.buy_stars` подтверждает on-chain транзакцию до возврата (148-155).
**Атака:** клейм в момент сбоя провайдера → `DELIVERY_FAILED` → повторный клейм → вторая выплата.
**Фикс:** при неоднозначной ошибке оставлять `PROCESSING`, сверять `tx_hash`/получателя, idempotency key на доставку.

### SA-008 — `app/telegram/middlewares/user.py:31`, `app/endpoints/miniapp/deps.py:105`
`blocked_at` не проверяется ни в боте, ни в `require_user`.
**Атака:** забаненный пользователь продолжает работать и выпускает новую сессию через `/v1/auth/telegram`.
**Фикс:** проверка в middleware и `require_user`, инвалидация всех сессий при блокировке.

### SA-009 — `app/endpoints/metrics.py:189`
`GET /api/metrics/stats` без авторизации отдаёт `total_balance_cents/usd`, выручку 24ч/7д, объёмы.
**Атака:** простой `curl`, регулярный diff = GMV и удержанный float.
**Фикс:** авторизация/allowlist, убрать финансовые поля, rate limit.

### SA-010 — `app/endpoints/miniapp/sessions.py:32`, `docker-compose.example.yml:7`
Ключ сессии = сам bearer-токен; пароль Redis передаётся в argv.
**Атака:** доступ к Redis или `docker inspect`/`ps` → токены всех сессий → импersonation любого пользователя, включая админа.
**Фикс:** хранить `sha256(token)` как ключ, пароль Redis через config/ACL, изоляция сети.

### SA-011 — `app/services/crud/stars_order_support/webhooks.py:171`
Callback-и Platega/Heleket/xRocket перезаписывают `provider_reference`/`payment_payload` из тела **до** `_is_order_paid`, сумма и валюта не сверяются с заказом.
**Атака:** при утечке webhook-секрета отправить валидный callback со своей дешёвой `CONFIRMED`-транзакцией и payload жертвы (`stars-order-<N>`) → дорогой заказ становится оплаченным.
**Фикс:** сверять amount/currency/order binding до перехода; не перезаписывать reference из callback.

### SA-015 — `app/services/crud/user.py:417`, `runtime_ops.py:173`
`try_bind_referrer` разрешает привязать реферера к любому пользователю без `referrer_id`, включая давно существующих; награды платятся за все заказы, кроме topup, включая оплаченные с баланса.
**Атака:** второй аккаунт открывает `?start=ref_A` → A получает 2% с покупок B и выводит в баланс; комиссия платится и с промо-денег.
**Фикс:** биндить только при создании пользователя, исключить BALANCE/промо-заказы, лимит вывода.

### SA-018 — `Dockerfile:19`
Финальная стадия не задаёт `USER`; `--chown=app:app` ссылается на несуществующего пользователя. В compose нет `user/read_only/cap_drop`.
**Атака:** любой RCE → root в контейнере → `/proc/1/environ` со всеми секретами, запись в `/app/scripts`.
**Фикс:** создать пользователя + `USER app`, `read_only`, `cap_drop: ALL`, `no-new-privileges`, secrets через secrets-механизм.

## Low

### SA-012 — `app/endpoints/lzt_pay.py:47`, `app/endpoints/ton_pay.py:36`
У LZT и TON нет подписи/секрета. Бесплатной выдачи нет (оба пути перезапрашивают провайдера: `webhooks.py:106`, `webhook_dispatch.py:62-71`), но есть неаутентифицированная запись `provider_status`, внешние вызовы и 500 на `[]` (`mjson.decode` без try).
**Фикс:** секрет/IP allowlist, лимит частоты, try/except на decode, не писать статус до верификации.

### SA-013 — `app/endpoints/heleket_pay.py:138`
При `trust_forwarded_ip` берётся **левый** `X-Forwarded-For`, а nginx использует `$proxy_add_x_forwarded_for` → клиент контролирует значение.
**Фикс:** `request.client.host` или правый непроверенный хоп; фиксировать `X-Real-IP` в nginx.

### SA-014 — `app/vendor/platega_sdk/callback.py:144`
Platega-аутентификация — статическая пара заголовков, `!=`, без MAC над телом.
**Фикс:** `hmac.compare_digest`; подпись тела, если провайдер поддерживает; IP allowlist.

### SA-016 — `app/runners/app.py:45,53`
`FastAPI()` с дефолтными `docs_url/openapi_url`; админ-роутер попадает в схему.
**Фикс:** отключить в проде или скрыть админку из схемы.

### SA-017 — `app/endpoints/miniapp/sessions.py:83`
Скользящий TTL обновляется на каждом запросе, `issued_at` не читается, массового отзыва нет.
**Фикс:** абсолютный TTL, индекс сессий по `user_id`, ротация.

### SA-019 — `app/endpoints/miniapp/routes/orders.py:187`
`page` без верхней границы → `LIMIT page*size` загружает всю историю.
**Фикс:** `le=`, clamp, курсорная пагинация.

### SA-020 — `app/services/crud/stars_order_support/order_payloads.py:166`
Верхней границы суммы топапа нет, `amount_usd` до 32 символов.
**Фикс:** максимум в модели и перед вызовом провайдера.

## Проверено и чисто (с указанием гарда)

- **initData**: `hash` исключается, ключи сортируются, дубликаты отклоняются, `compare_digest`, `auth_date` не в будущем и не старше окна — `app/endpoints/miniapp/security.py:25-67`. Обхода не найдено.
- **Login Widget**: `hash` исключён, секрет — `sha256(bot_token)`, `compare_digest` — `security.py:124-138`.
- **IDOR в `/v1`**: все выборки по id скоупятся `user_id` (`get_user_order`, `get_creator_check`), отмена перепроверяет владельца. Порядок роутов `/open` до `/{id}` корректен.
- **Админские `/v1/admin/*`**: все 21 роут объявляют `CurrentAdmin`.
- **CryptoBot**: HMAC над сырым телом + `compare_digest` — `app/endpoints/crypto_pay.py:18-23`.
- **xRocket**: HMAC + `Signature-Version` + окно ±300с — `app/services/xrocket_pay.py:198-217`.
- **TON**: сверка `paid_amount >= expected` и `comment == invoice_id` — `services/ton_pay.py:266-269`.
- **Списание баланса**: один условный `UPDATE ... WHERE balance >= amount RETURNING` — гонки овердрафта нет (`repositories/users.py:330`).
- **Промокоды**: `SELECT FOR UPDATE` + `UniqueConstraint(promo_code, user_id)`.
- **Check-коды**: 64-битные (`uuid4().hex[:16]`) + unique index; брутфорс кода нереален.
- **HTML-инъекции**: пользовательские имена/ссылки экранируются (`app/telegram/html.py`, inline-карточки).
- **SQL-инъекции**: raw SQL с пользовательскими данными не найдено; запросы через ORM.
- **Файловая система**: пользовательских путей записи нет; egress только на фиксированные хосты (`fragment.com`, `open.er-api.com`).
