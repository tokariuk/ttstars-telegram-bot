from pydantic import SecretStr

from .base import EnvSettings


class MonobankPayConfig(EnvSettings, env_prefix="MONOBANK_PAY_"):
    token: SecretStr | None = None
    jar_send_id: str | None = None
    base_url: str = "https://api.monobank.ua"
    send_base_url: str = "https://send.monobank.ua/jar"
    # Optional statement account id. When empty the jar account is resolved
    # from client-info by jar_send_id.
    statement_account: str | None = None
    usd_to_uah_rate: str | None = None
    rate_markup_percent: str = "3"
    rate_cache_ttl_seconds: int = 900
    statement_window_seconds: int = 86_400
    statement_min_interval_seconds: int = 60
    amount_tolerance_percent: str = "2"
    round_amount_to_whole: bool = True
    # Credit from the (unsigned) webhook item immediately and reconcile with the
    # statement in the background. Disable to require statement confirmation.
    trust_webhook: bool = True
    webhook_path: str = "/monobank-pay/webhook"
    fee_percent: str = "0"
    min_payment_usd: str = "1"
    min_topup_usd: str = "1"
    payout_fee_percent: str = "0"
    payout_fixed_usd: str = "0"
