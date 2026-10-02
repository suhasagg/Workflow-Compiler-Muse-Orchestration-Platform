import httpx
from app.config import settings

class ConnectorGatewayClient:
    def __init__(self):
        self.base = settings.connector_gateway_url.rstrip("/")

    async def invoke(self, tool: str, arguments: dict, idempotency_key: str):
        async with httpx.AsyncClient(timeout=settings.node_timeout_seconds) as c:
            r = await c.post(self.base + "/v1/invoke", json={
                "tool":tool,"arguments":arguments,"idempotency_key":idempotency_key
            })
            r.raise_for_status()
            body = r.json()
            if body.get("status") != "ok":
                raise RuntimeError(body.get("error","connector invocation failed"))
            return body.get("output")
