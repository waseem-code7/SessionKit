from typing import Optional, Literal

from sessions_kit.config import SessionConfig
from sessions_kit.session import Session


class SessionManager:

    def __init__(self, config: SessionConfig):
        self.config = config


    async def load_session(self, session_id: Optional[str]) -> Session:
        """Load session from store or create new one"""

        session_data_db = None

        if session_id:
            # A single read: the session can expire between exists() and get()
            session_data_db = await self.config.store.get(session_id)

        if session_data_db is not None:
            deserialized_data: dict = self.config.serializer.deserialize(session_data_db)
            return Session(session_id=session_id, data=deserialized_data, is_new=False)

        # Not stored until update_session(), so anonymous requests leave nothing behind
        return Session(session_id=self.config.id_generator.generate(), data={}, is_new=True)

    async def delete_session(self, session_id: str):
        """Delete session from store if exists"""

        if session_id:
            await self.config.store.delete(session_id)

    async def touch_session(self, session_id: str):
        """Reset session expiry time"""

        if session_id:
            await self.config.store.touch(session_id, self.config.reset_interval_on_touch)

    async def update_session(self, session: Session) -> None:
        """Update session data"""
        # Only new sessions can be skipped. An existing session that was emptied
        # must be written, or the removed data comes back on the next request.
        if session.is_new and not self.should_store_cookie(session):
            return

        session_id = session.session_id
        if session_id:
            updated_session_data = session.data
            serialized_data = self.config.serializer.serialize(updated_session_data)
            await self.config.store.put(session_id=session_id, session_data=serialized_data, is_new=session.is_new,
                                        ttl=self.config.ttl_in_sec if session.is_new else None)
            if self.config.rolling:
                await self.touch_session(session_id)

    async def regenerate_session(self, session: Session) -> None:
        """Move the session to a new ID and delete the old one"""

        old_session_id = session.session_id
        session.session_id = self.config.id_generator.generate()
        session.is_new = True
        session.needs_new_id = False
        await self.update_session(session)
        await self.delete_session(old_session_id)

    async def remove_inactive_session(self, session: Session):
        """Remove the inactive session"""

        session_id = session.session_id
        is_active_session = session.is_active

        if session_id and not is_active_session:
            await self.config.store.delete(session_id)
            return True

        return False

    def should_store_cookie(self, session: Session):
        """Check if cookie can be stored in response"""

        if self.config.save_uninitialized:
            return True
        return len(session) != 0

    def get_cookie_config(self, session_id, request_type: Literal["CREATE", "DELETE"]):
        """Return the cookie config"""

        if request_type == "CREATE":
            return {
                "key": self.config.cookie_name,
                "value": session_id,
                "max_age": self.config.cookie_max_age,
                "path": self.config.cookie_path,
                "domain": self.config.cookie_domain,
                "secure": self.config.cookie_secure,
                "httponly": self.config.cookie_httponly,
                "samesite": self.config.cookie_samesite
            }
        else:
            return {
                "key": self.config.cookie_name,
                "path": self.config.cookie_path,
                "domain": self.config.cookie_domain,
                "secure": self.config.cookie_secure,
                "httponly": self.config.cookie_httponly,
                "samesite": self.config.cookie_samesite
            }
