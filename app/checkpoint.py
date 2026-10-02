import json
import redis.asyncio as redis
from app.config import settings

class CheckpointStore:
    def __init__(self):
        self.redis = redis.from_url(settings.redis_url, decode_responses=True)

    async def save(self, tenant: str, run_id: str, state: dict):
        await self.redis.set(f"wf:{tenant}:{run_id}", json.dumps(state, default=str), ex=7*86400)

    async def load(self, tenant: str, run_id: str):
        x = await self.redis.get(f"wf:{tenant}:{run_id}")
        return json.loads(x) if x else None
