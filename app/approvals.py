import redis.asyncio as redis
from app.config import settings

class ApprovalStore:
    def __init__(self): self.redis=redis.from_url(settings.redis_url,decode_responses=True)
    async def approve(self,tenant,run_id,node_id,approver):
        key=f"approval:{tenant}:{run_id}:{node_id}"
        await self.redis.set(key,approver,ex=86400)
        return {"approved":True,"run_id":run_id,"node_id":node_id,"approver":approver}
