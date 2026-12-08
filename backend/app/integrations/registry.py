from app.integrations.base import Connector
from app.integrations.demo import DemoConnector

# Seuls les connecteurs listés ici (liste blanche) peuvent être appelés : pas de fetch d'URL fournie par l'utilisateur (SSRF).
_CONNECTORS: dict[str, Connector] = {"DEMO": DemoConnector()}


def get_connector(provider: str) -> Connector | None:
    return _CONNECTORS.get((provider or "").upper())
