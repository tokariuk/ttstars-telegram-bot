from pydantic import SecretStr

from .base import EnvSettings


class ServerConfig(EnvSettings, env_prefix="SERVER_"):
    port: int
    host: str
    url: str
    metrics_api_key: SecretStr | None = None
    docs_enabled: bool = False

    def build_url(self, path: str) -> str:
        return f"{self.url}{path}"
