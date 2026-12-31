from abc import ABC, abstractmethod

class SessionIDGenerator(ABC):
    """Abstract base class for session ID generation"""

    @abstractmethod
    def generate(self) -> str:
        """Generate a new session ID"""
        pass