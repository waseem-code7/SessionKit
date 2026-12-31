from dataclasses import dataclass
from typing import Optional, Literal, Union

from sessions_kit.id_generators.base import SessionIDGenerator
from sessions_kit.id_generators.uuidGenerator import SecureRandomGenerator
from sessions_kit.serializers.JSONSerializer import JSONSerializer
from sessions_kit.serializers.base import SessionSerializer
from sessions_kit.stores.MemoryStore import MemoryStore
from sessions_kit.stores.base import SessionStore


@dataclass
class SessionConfig:
    """Configuration for session management"""
    store: SessionStore = None
    serializer: SessionSerializer = None
    id_generator: SessionIDGenerator = None
    ttl_in_sec: int = 86400
    cookie_name: str = "session_id"
    cookie_max_age: Optional[int] = 86400  # 24 hours
    cookie_path: str = "/"
    cookie_domain: Optional[str] = None
    cookie_secure: bool = True
    cookie_httponly: bool = True
    cookie_samesite: Union[Literal["lax", "strict", "none"], None] = "lax"
    rolling: bool = False  # Reset expiry on each request
    reset_interval_on_touch: Optional[int] = None  # New TTL on each request if rolling is True, defaults to ttl_in_sec
    save_uninitialized: bool = False  # Persist new sessions that hold no data

    def __post_init__(self):
        if self.store is None:
            self.store = MemoryStore()
        if self.serializer is None:
            self.serializer = JSONSerializer()
        if self.id_generator is None:
            self.id_generator = SecureRandomGenerator()
        if self.reset_interval_on_touch is None:
            self.reset_interval_on_touch = self.ttl_in_sec
