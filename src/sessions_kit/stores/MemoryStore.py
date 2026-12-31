import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Callable, Coroutine
from sessions_kit.stores.base import SessionStore

class MemoryStore(SessionStore):
    """In-memory session store with TTL support.

    async_cleanup_task replaces the built-in expiration loop. It is an async
    function that receives the store, and should loop, sleep and call
    store.delete_expired_sessions().
    """

    def __init__(self, should_delete_expired_sessions = True, async_cleanup_task: Optional[Callable[["MemoryStore"], Coroutine]] = None, expiration_loop_interval = 60, debug=False):
        self._sessions: Dict[str, str] = {}
        self._expiry: Dict[str, datetime] = {}

        self.expiration_loop_interval = expiration_loop_interval # check of expired session every 60 sec
        self.debug = debug
        self.should_delete_expired_sessions = should_delete_expired_sessions
        self.async_cleanup_task = async_cleanup_task
        self._cleanup_task: Optional[asyncio.Task] = None


    def _get_expired_sessions(self):
        now = datetime.now(timezone.utc)
        expired_sessions = [session_id for session_id, ttl in self._expiry.items() if ttl <= now]
        if self.debug:
            print(f"Found {len(expired_sessions)}")
        return expired_sessions


    def start_cleanup(self):
        """Start the expiration loop if it is not running. Needs a running event loop."""
        if not self.should_delete_expired_sessions:
            return

        task = self._cleanup_task
        if task is not None and not task.done() and task.get_loop() is asyncio.get_running_loop():
            return

        if self.debug:
            print("Starting session expiration loop")
        if self.async_cleanup_task is not None:
            cleanup = self.async_cleanup_task(self)
        else:
            cleanup = self._cleanup_expired_sessions()
        self._cleanup_task = asyncio.create_task(cleanup)


    async def _cleanup_expired_sessions(self):
        while True:
            if self.debug:
                print("Attempting to get expired sessions")

            self.delete_expired_sessions()

            await asyncio.sleep(self.expiration_loop_interval)

    def delete_expired_sessions(self) -> None:
        for session_id in self._get_expired_sessions():
            self._remove(session_id)

    def _remove(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)
        self._expiry.pop(session_id, None)

    async def get(self, session_id: str):
        if await self.exists(session_id):
            return self._sessions[session_id]
        return None

    async def put(self, session_id: str, session_data: str, is_new: bool, ttl: Optional[int]) -> None:
        if session_id is None or len(session_id) == 0:
            return
        if not is_new and not await self.exists(session_id):
            return
        # Started here and not in __init__, which may run before the event loop does
        self.start_cleanup()
        self._sessions[session_id] = session_data
        if ttl and is_new:
            self._expiry[session_id] = datetime.now(timezone.utc) + timedelta(seconds=ttl)

    async def touch(self, session_id: str, ttl: int) -> None:
        if await self.exists(session_id):
            self._expiry[session_id] = datetime.now(timezone.utc) + timedelta(seconds=ttl)

    async def delete(self, session_id: str) -> None:
        self._remove(session_id)

    async def exists(self, session_id: str) -> bool:
        if session_id not in self._sessions:
            return False
        expiry = self._expiry.get(session_id)
        if expiry is not None and expiry <= datetime.now(timezone.utc):
            self._remove(session_id)
            return False
        return True



