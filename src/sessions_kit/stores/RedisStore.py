from typing import Union, Dict, Any, Optional
import redis.asyncio as redis
from redis.asyncio.cluster import ClusterNode
from sessions_kit.stores.base import SessionStore


class RedisStore(SessionStore):
    def __init__(self, host: str, port: int, db: int, cluster_nodes: Optional[list[ClusterNode]], cluster_mode=False, user_session_store: str = "sessions"):
        self.client = None

        if not cluster_mode:
            self.client = redis.Redis(host=host, port=port, db=db)
        else:
            self.client = redis.RedisCluster(startup_nodes=cluster_nodes, decode_responses=False)
        self.user_session_store = user_session_store

    def get_store_key(self, session_id):
        return self.user_session_store + ":" + session_id

    async def get(self, session_id: str):
        key = self.get_store_key(session_id)
        return await self.client.get(key)

    async def put(self, session_id: str, session_data: Union[Dict[str, Any], str], is_new: bool,
                  ttl: Optional[int]) -> None:
        if session_id is None or len(session_id) == 0:
            return
        key = self.get_store_key(session_id)
        if is_new:
            await self.client.set(key, session_data, ex=ttl)
        else:
            # A plain SET drops the TTL, which would make the session permanent.
            # xx stops a slow request from bringing back a deleted session.
            await self.client.set(key, session_data, keepttl=True, xx=True)

    async def touch(self, session_id: str, ttl: int) -> None:
        if await self.exists(session_id):
            key = self.get_store_key(session_id)
            await self.client.expire(key, ttl)

    async def delete(self, session_id: str) -> None:
        key = self.get_store_key(session_id)
        await self.client.delete(key)

    async def exists(self, session_id: str) -> bool:
        key = self.get_store_key(session_id)
        return await self.client.exists(key)