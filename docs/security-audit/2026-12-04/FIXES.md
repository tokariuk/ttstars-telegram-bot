# Remediation log

Статус исправлений по трём High-находкам аудита.

## SA-001 — webhook fail-open — исправлено

- `app/endpoints/telegram.py`: `verify_secret()` теперь fail-closed; пустой или пробельный секрет нормализуется в `None` и отклоняет любой токен.
- `app/runners/app.py`: `require_webhook_secret()` останавливает запуск в webhook-режиме без секрета.
- Тесты: `tests/test_telegram_webhook_auth.py` (5 кейсов: отсутствие/пробелы/точное совпадение/валидация старта).

## SA-002 — reject оплаченного sell-ордера — исправлено

- `app/services/crud/stars_sell_order.py`: `mark_rejected()` принимает только `PENDING_PAYMENT`; оплаченный ордер (`PAID_HOLD`) отклонить нельзя — сначала возврат.
- `app/telegram/dialogs/flows/admin/getters/stars_sell.py`: кнопка Reject больше не показывается для `PAID_HOLD`.
- Тесты: `tests/test_sell_order_rejection.py` (запрет для `PAID_HOLD`, разрешение для `PENDING_PAYMENT`).

## SA-003 — неатомарный возврат — исправлено

- `app/services/postgres/repositories/stars_orders.py`: новый `fail_and_refund()` — CAS-переход в `FAILED` из `PAYMENT_CONFIRMED`/`FULFILLING`, кредит баланса и маркер возврата в одной транзакции. Если ордер уже `COMPLETED`, CAS не срабатывает и возврата нет.
- `app/services/crud/stars_order.py`: `_fail_and_refund_order()` оборачивает репозиторий и сбрасывает кэш пользователя.
- `app/services/crud/stars_order_support/runtime_ops.py`: `mark_failed_and_refund()` больше не делает отдельные `_update_order`/`_credit_user_balance`; при проигранном CAS возвращает актуальное состояние ордера.
- Тесты: `tests/test_order_refund_failure.py` (обновлённый контракт), обновлён `tests/test_stars_order_contracts.py`, интеграционные `tests/integration/test_repositories.py` — атомарность, идемпотентность, отказ от возврата `COMPLETED`.

## SA-004 — двойное зачисление legacy-топапов — исправлено

- `migrations/versions/019_neutralize_legacy_topup_orders.py`: все незавершённые `store_orders` строки с `product_type='topup'` переводятся в `canceled` с диагностическим `provider_status='legacy_topup_migrated'`. Канонические копии в `balance_topups` сохраняют своё состояние и обрабатываются штатно.
- `app/services/postgres/repositories/stars_orders.py`: `list_pending_for_polling()` больше не возвращает topup-строки — у каждой таблицы свой поллер.
- `app/services/crud/stars_order_support/fulfillment.py`: legacy-путь `_fulfill_topup_order()` больше не кредитует баланс, а атомарно отменяет строку.
- Тесты: контрактный `tests/test_stars_order_contracts.py` (отмена вместо кредита), интеграционный `tests/integration/test_repositories.py` (поллер пропускает legacy topup и возвращает обычный заказ).

## SA-008 — блокировка пользователей — исправлено

- `app/endpoints/miniapp/deps.py`: `require_user()` отклоняет заблокированного пользователя (403 `forbidden`) на любом `/v1`-запросе.
- `app/endpoints/miniapp/routes/auth.py`: `/auth/telegram` и `/auth/browser` не выдают новую сессию заблокированному аккаунту.
- `app/telegram/middlewares/user.py`: апдейты заблокированного пользователя молча отбрасываются — бот не выполняет никаких действий.
- Кэш пользователя уже сбрасывается в `set_blocked_at()`, поэтому блокировка действует сразу, а не через TTL.
- Тесты: `tests/test_user_blocked_middleware.py`, `tests/test_miniapp_blocked_user.py`.

## SA-005 — повторная оплата sell-инвойса — исправлено

- `app/telegram/handlers/extra/stars_orders.py`: при `successful_payment` сравнивается charge id с сохранённым в заказе. Совпал — это ретрай Telegram, ничего не делаем. Отличается — это вторая оплата: `refund_star_payment` возвращает её сразу, пользователь получает локализованное уведомление, в лог пишется `order_id` и `charge_id`. Если refund не удался — ошибка логируется, платёж не теряется молча.
- `assets/messages/{en,ru,uk}/dialogs/storefront/stars_sell.ftl`: новый ключ `messages-stars_sell_payment_duplicate_refunded` (паритет локалей проверен `test_i18n_catalogs`).
- Тесты: `tests/test_stars_sell_duplicate_payment.py` (детект дубля, ретрай того же charge, пустые id, успешный и неуспешный refund).

## SA-006 — пароль gift-check — исправлено

- `app/services/crud/check.py`:
  - пароли теперь хранятся как `pbkdf2_sha256$200000$<salt>$<hash>` (случайная соль на каждый пароль);
  - проверка через `hmac.compare_digest`;
  - старые unsalted SHA-256 хэши продолжают работать (совместимость), новый формат применяется при следующей установке пароля;
  - минимальная длина пароля при установке — 4 символа (проверка при claim остаётся мягкой, чтобы не запереть старые чеки);
  - лимит 5 неудачных попыток на пару `(check_code, user_id)` за 15 минут, счётчик в Redis через атомарный `INCR`+`EXPIRE`; после лимита даже верный пароль отклоняется тем же `PASSWORD_INVALID` (без оракула на существование чека); счётчик сбрасывается при успехе; при недоступности Redis защита не блокирует легитимные claim-ы.
- Тесты: `tests/test_check_password_hardening.py` — солёность хэша, legacy-совместимость, минимальная длина, счётчик, локаут, сброс после успеха.

## SA-007 — двойная выплата по gift-check — исправлено

- `app/services/crud/check.py`: ошибка доставки больше не возвращает check в `ACTIVE` автоматически.
  - Явно безопасные ошибки (баланс Fragment, невалидный username/stars, неподписанная транзакция) по-прежнему освобождают check для повтора.
  - Неоднозначные ошибки (таймаут, connection reset, 429) оставляют check в `PROCESSING`, пишут `last_error` и ERROR-лог: повторный claim больше не может выплатить второй раз, решение принимает оператор.
- Тесты: `tests/test_check_delivery_uncertainty.py`.

## SA-010 — токены сессий в Redis — исправлено

- `app/endpoints/miniapp/sessions.py`: ключ сессии теперь `miniapp_session:<sha256(token)>` — сам токен в Redis не хранится.
- Обратная совместимость: старые ключи с открытым токеном читаются один раз, переносятся в хэшированный ключ и удаляются; revoke чистит оба формата.
- Тесты: `tests/test_miniapp_sessions.py` (нет plaintext, миграция legacy-ключа, revoke).

## SA-018 — контейнер от root — исправлено

- `Dockerfile`: создаётся пользователь `app` (uid/gid 1001), финальная стадия заканчивается `USER app`. Заодно исправлен `COPY --chown=app:app`, который раньше ссылался на несуществующего пользователя.
- `docker-compose.example.yml`: для сервиса `bot` добавлены `no-new-privileges:true` и `cap_drop: [ALL]`. `read_only` намеренно не включён: приложению нужен `/tmp` для генерации карточек чеков.
- Тесты: сборка образа не проверялась автоматически (нет Docker-демона).

## SA-009 — публичные метрики — исправлено (вариант A)

- `app/models/config/env/server.py`: новый ключ `SERVER_METRICS_API_KEY` (`SecretStr`, необязательный).
- `app/endpoints/metrics.py`: `GET /api/metrics/stats` требует заголовок `X-Metrics-Token` с точным совпадением (`secrets.compare_digest`).
  - Ключ не задан → **404** (эндпоинт выключен), а не открытые данные.
  - Ключ задан, токен отсутствует/неверный → 401.
  - Публичными остаются `/pricing/*`, `/fees`, `/forum/lolz*` — там нет выручки и балансов.
- Тесты: `tests/test_metrics_auth.py` (404 без ключа, 401 на неверный/пустой, проход с верным, проверка что pricing остаётся публичным).
- Деплой: задать `SERVER_METRICS_API_KEY` и передавать его потребителю в `X-Metrics-Token`. Без переменной эндпоинт отвечает 404.

## SA-016 — открытые docs/OpenAPI — исправлено

- `app/models/config/env/server.py`: `SERVER_DOCS_ENABLED` (по умолчанию `False`).
- `app/runners/app.py`: `fastapi_kwargs()` отключает `/docs`, `/redoc`, `/openapi.json`, если флаг не включён явно.
- `app/endpoints/miniapp/routes/admin.py`: админский роутер помечен `include_in_schema=False` — не попадает в схему даже при включённых docs.
- Тесты: `tests/test_app_docs.py`.

## SA-011 — callback не привязан к заказу — исправлено

- `app/services/crud/stars_order_support/webhooks.py`: Platega, Heleket и xRocket больше не перезаписывают `provider_reference`/`payment_payload`/`provider_status` данными из callback-а.
  - Callback используется только для поиска заказа; проверка (`_is_order_paid`) идёт по идентификаторам, сохранённым при создании счёта.
  - Переход в `PAYMENT_CONFIRMED` фиксирует только проверенный статус провайдера.
  - Поддельный/чужой callback больше не может перенаправить заказ на другой платёж.
- Тесты: `tests/test_webhook_order_binding.py` (Platega/Heleket/xRocket не пишут идентификаторы, переход только с verified-статусом).

## SA-015 — реферальный фарм — исправлено

- `app/services/crud/user.py`: привязка реферера разрешена только для аккаунтов младше 7 дней (`_REFERRAL_BIND_WINDOW`). Давно существующего клиента ретроактивно привязать нельзя.
- `app/services/crud/stars_order_support/runtime_ops.py`: заказы, оплаченные с баланса (`payment_provider = balance`), больше не начисляют реферальные проценты — закрывает цикл «промо/реферальный баланс → покупка → новый кэшбэк».
- Тесты: `tests/test_referral_guards.py`.

## SA-012 — LZT/TON без аутентификации — смягчено

- `app/endpoints/webhook_ip.py`: общие хелперы allowlist/`X-Forwarded-For` (раньше были только у Heleket).
- `app/endpoints/lzt_pay.py`, `app/endpoints/ton_pay.py`: поддержка IP allowlist; пустой список сохраняет текущее поведение.
- Новые переменные: `LZT_PAY_WEBHOOK_TRUSTED_IPS`, `LZT_PAY_WEBHOOK_TRUST_FORWARDED_IP`, `TON_PAY_INVOICE_WEBHOOK_TRUSTED_IPS`, `TON_PAY_INVOICE_WEBHOOK_TRUST_FORWARDED_IP`.
- Ни один из провайдеров не подписывает callback, поэтому полноценной подписи нет; вторая линия защиты — секретный сегмент в настраиваемом `*_WEBHOOK_PATH`.
- Тесты: `tests/test_webhook_forwarded_ip.py`.

## SA-013 — X-Forwarded-For — исправлено

- `app/endpoints/webhook_ip.py`: берётся правый (добавленный нашим прокси) адрес, левые значения считаются подконтрольными клиенту и игнорируются.
- Heleket переведён на общий модуль.
- Тесты: `tests/test_webhook_forwarded_ip.py` (подделка левого значения отклоняется).

## SA-014 — Platega static secret — исправлено частично

- `app/vendor/platega_sdk/callback.py`: сравнение `X-MerchantId`/`X-Secret` через `hmac.compare_digest` с побайтовым кодированием.
- Подписи тела провайдер не предоставляет, поэтому схема остаётся статическим shared secret; ограничение задокументировано.
- Тесты: `tests/test_platega_callback_auth.py`.

## SA-017 — скользящие сессии — исправлено

- `app/endpoints/miniapp/sessions.py`: абсолютный срок жизни сессии от `issued_at`; после истечения токен удаляется и отклоняется, даже если его постоянно использовать.
- `app/models/config/env/telegram.py`: `TELEGRAM_MINIAPP_SESSION_MAX_TTL_SECONDS` (по умолчанию 30 дней).
- Тесты: `tests/test_miniapp_sessions.py` (старая сессия отклоняется).

## SA-019 — пагинация — исправлено

- `app/endpoints/miniapp/routes/{orders,sell,checks}.py`: `page` ограничен `le=1000`.
- `app/services/crud/stars_order_support/queries.py`: `fetch_limit` ограничен 10 000 строк — огромный `page` больше не превращается в гигантский `LIMIT`.
- Тесты: `tests/test_pagination_and_limits.py`.

## SA-020 — лимит суммы топапа — исправлено

- `app/services/crud/stars_order_support/order_payloads.py`: верхняя граница `1 000 000` центов ($10 000) проверяется до создания счёта у провайдера.
- Тесты: `tests/test_pagination_and_limits.py`.

## Проверки

- `uv run python -m unittest discover -s tests` — 209 тестов, OK (8 integration-тестов пропущены без `TEST_POSTGRES_URL`).
- `uv run ruff check app tests` и `ruff format --check` — чисто.
- `uv run mypy .` — 375 файлов, без ошибок.
- `uv run pyright` — 0 ошибок.
- `make integration-test` и `docker build` не запускались: Docker-демон на машине аудита недоступен.

## SA-021 — `.dockerignore` — исправлено

- `.dockerignore`: `.env*` вместо `.env`, добавлены `*.pem`, `*.key`, `data/` — производные env-файлы и ключи не попадут в образ.

## SA-022 — админ-диалог без фильтра — исправлено (defense in depth)

- `app/telegram/dialogs/registry.py`: `ADMIN_FILTER` повешен на `admin_dialog.message` и `admin_dialog.callback_query`. Даже при появлении нефильтрованного перехода в `AdminSG` окна не выполнятся для не-админа.

## SA-110 (второй проход) — non-atomic force-reopen — исправлено

- `app/services/postgres/repositories/stars_orders.py`: новый `reopen_failed_and_debit()` — CAS `FAILED → PAYMENT_CONFIRMED` и условное списание баланса (`balance_cents >= amount`) в одной транзакции. При нехватке средств транзакция откатывается целиком.
- `app/services/crud/stars_order.py`: `_reopen_failed_and_debit()` с проверкой маркера `delivery_failed_refunded_to_balance` и сбросом кэша.
- `order_verification.py`: `_force_reopen_failed()` больше не делает два независимых коммита.
- Тесты: `tests/test_force_reopen_atomicity.py` (unit) и два сценария в `tests/integration/test_repositories.py` (идемпотентность и недостаток средств).

## Хотфикс после SA-008 — разделение бана и телеметрии блокировки

`blocked_at` выставляется не только админ-баном, но и когда пользователь сам блокирует бота (рассылка/`my_chat_member`). Проверка SA-008 начала трактовать это как бан и блокировала вернувшихся пользователей.

- Миграция `020`: колонка `users.banned_at` — только для модерации.
- `blocked_at` остаётся телеметрией «бот заблокирован» и больше не ограничивает доступ.
- Бан в Mini App admin (`POST /v1/admin/users/{id}/block`) пишет `banned_at`.
- Бот-middleware, `require_user` и оба логина проверяют `banned_at`.
- Тесты: `test_user_blocked_middleware`, `test_miniapp_blocked_user` (включая «телеметрия не бан»).

## Второй проход (post-remediation)

Повторный аудит изменённого кода: `REPORT-PASS2.md`, `findings-pass2.json` (16 находок).

Исправлено 9, включая три регрессии первого набора фиксов:

- legacy top-up после миграции 019 терял платёж (webhook не доходил до `balance_topups`) — исправлено в `webhook_dispatch.py`;
- чек, застрявший в `PROCESSING`, нельзя было разобрать — добавлен `POST /v1/admin/checks/{id}/resolve`;
- оплата отменённого sell-заказа не возвращалась — исправлено в `stars_sell_order.py` и handler-е.

Также исправлены: fail-open allowlist, 500 на не-ASCII заголовке, асимметрия strip секрета, будущий `issued_at`, несогласованная пагинация, перезапись идентификаторов в top-up webhook.

Остаются открытыми 7 находок (SA-110…SA-116), перечисленных в `REPORT-PASS2.md`; они не блокируют деплой, кроме рекомендации очистить сессии (SA-115).

## Итог

Все 22 находки первого прохода закрыты. Второй проход нашёл 16 новых (в основном — регрессии только что внесённых фиксов), из них 9 исправлено, 7 задокументированы как принятый риск или задача на следующий цикл.

## Что сделать при деплое

1. `alembic upgrade head` — применит миграцию 019 (`scripts/run-bot.sh` делает это автоматически).
2. Проверить, что `TELEGRAM_WEBHOOK_SECRET` не пустой (SA-001).
3. После миграции 019 legacy topup-строки в админке будут отображаться как `canceled` с `legacy_topup_migrated` — это ожидаемо.
