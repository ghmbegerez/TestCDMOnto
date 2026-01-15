"""TTL Cache implementation for CDM and Ontology services.

Provides a simple cache with time-to-live expiration support.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import TypeVar, Generic

T = TypeVar("T")


def _utcnow() -> datetime:
    """Get current UTC time (timezone-aware)."""
    return datetime.now(timezone.utc)


@dataclass
class CacheEntry(Generic[T]):
    """A cache entry with expiration."""

    value: T
    expires_at: datetime

    @property
    def is_expired(self) -> bool:
        """Check if entry has expired."""
        return _utcnow() > self.expires_at


class TTLCache(Generic[T]):
    """Cache with time-to-live expiration.

    Usage:
        cache = TTLCache[CDMEntity](ttl_seconds=300)  # 5 min TTL
        cache.set("key", entity)
        entity = cache.get("key")  # Returns None if expired

        # Invalidate entries matching pattern
        cache.invalidate("cross.commercial")

        # Clear all entries
        cache.clear()
    """

    def __init__(self, ttl_seconds: int = 300):
        """Initialize cache.

        Args:
            ttl_seconds: Time-to-live in seconds (default 5 minutes)
        """
        self._cache: dict[str, CacheEntry[T]] = {}
        self._ttl = timedelta(seconds=ttl_seconds)

    def get(self, key: str) -> T | None:
        """Get value from cache.

        Args:
            key: Cache key

        Returns:
            Cached value or None if not found/expired
        """
        entry = self._cache.get(key)
        if entry is None:
            return None

        if entry.is_expired:
            del self._cache[key]
            return None

        return entry.value

    def set(self, key: str, value: T) -> None:
        """Set value in cache.

        Args:
            key: Cache key
            value: Value to cache
        """
        self._cache[key] = CacheEntry(
            value=value,
            expires_at=_utcnow() + self._ttl,
        )

    def has(self, key: str) -> bool:
        """Check if key exists and is not expired.

        Args:
            key: Cache key

        Returns:
            True if key exists and is valid
        """
        return self.get(key) is not None

    def delete(self, key: str) -> bool:
        """Delete a specific key.

        Args:
            key: Cache key

        Returns:
            True if key was deleted
        """
        if key in self._cache:
            del self._cache[key]
            return True
        return False

    def clear(self) -> None:
        """Clear all cache entries."""
        self._cache.clear()

    def invalidate(self, pattern: str) -> int:
        """Invalidate entries matching pattern.

        Args:
            pattern: Pattern to match against keys (substring match)

        Returns:
            Number of entries invalidated
        """
        keys_to_remove = [k for k in self._cache if pattern in k]
        for key in keys_to_remove:
            del self._cache[key]
        return len(keys_to_remove)

    def cleanup_expired(self) -> int:
        """Remove all expired entries.

        Returns:
            Number of entries removed
        """
        now = _utcnow()
        keys_to_remove = [
            k for k, v in self._cache.items()
            if now > v.expires_at
        ]
        for key in keys_to_remove:
            del self._cache[key]
        return len(keys_to_remove)

    @property
    def size(self) -> int:
        """Get current cache size (including expired entries)."""
        return len(self._cache)

    @property
    def ttl_seconds(self) -> int:
        """Get TTL in seconds."""
        return int(self._ttl.total_seconds())
