import atexit
import hashlib
import logging
import random
import signal
import sqlite3
import sys
import threading
import time
import weakref
import pathlib
from typing import Any, Dict, Iterator, List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

class MemoryRegistry:
    def __init__(self):
        self._data = {}
        self._lock = threading.Lock()

    def get(self, prefix_hash: str) -> Optional[Tuple[str, float]]:
        now = time.time()
        with self._lock:
            if prefix_hash in self._data:
                cache_name, expires_at, _ = self._data[prefix_hash]
                if expires_at > now:
                    return cache_name, expires_at
                else:
                    del self._data[prefix_hash]
        return None

    def set(self, prefix_hash: str, cache_name: str, expires_at: float, model: str):
        with self._lock:
            self._data[prefix_hash] = (cache_name, expires_at, model)
        if random.random() < 0.01:
            self.prune_expired()

    def delete(self, prefix_hash: str):
        with self._lock:
            self._data.pop(prefix_hash, None)

    def prune_expired(self):
        now = time.time()
        with self._lock:
            expired = [k for k, v in self._data.items() if v[1] < now]
            for k in expired:
                del self._data[k]

    def iter_active(self) -> Iterator[Tuple[str, str]]:
        now = time.time()
        with self._lock:
            items = list(self._data.items())
        for k, v in items:
            if v[1] > now:
                yield k, v[0]

    def clear(self):
        with self._lock:
            self._data.clear()

class CacheRegistry:
    def __init__(self, db_path: pathlib.Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._get_conn() as conn:
            conn.execute("""
            CREATE TABLE IF NOT EXISTS gemini_cache (
                prefix_hash TEXT PRIMARY KEY,
                cache_name TEXT NOT NULL,
                expires_at REAL NOT NULL,
                model TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_expires ON gemini_cache(expires_at);")

    def _get_conn(self):
        conn = sqlite3.connect(self.db_path, timeout=2.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=2000;")
        return conn

    def get(self, prefix_hash: str) -> Optional[Tuple[str, float]]:
        now = time.time()
        with self._get_conn() as conn:
            cursor = conn.execute("SELECT cache_name, expires_at FROM gemini_cache WHERE prefix_hash = ?", (prefix_hash,))
            row = cursor.fetchone()
            if row:
                cache_name, expires_at = row
                if expires_at > now:
                    return cache_name, expires_at
                else:
                    conn.execute("DELETE FROM gemini_cache WHERE prefix_hash = ?", (prefix_hash,))
            return None

    def set(self, prefix_hash: str, cache_name: str, expires_at: float, model: str):
        with self._get_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO gemini_cache (prefix_hash, cache_name, expires_at, model, created_at) VALUES (?, ?, ?, ?, ?)",
                (prefix_hash, cache_name, expires_at, model, time.time())
            )
        if random.random() < 0.01:
            self.prune_expired()

    def delete(self, prefix_hash: str):
        with self._get_conn() as conn:
            conn.execute("DELETE FROM gemini_cache WHERE prefix_hash = ?", (prefix_hash,))

    def prune_expired(self):
        now = time.time()
        with self._get_conn() as conn:
            conn.execute("DELETE FROM gemini_cache WHERE expires_at < ?", (now,))

    def iter_active(self) -> Iterator[Tuple[str, str]]:
        now = time.time()
        with self._get_conn() as conn:
            cursor = conn.execute("SELECT prefix_hash, cache_name FROM gemini_cache WHERE expires_at > ?", (now,))
            for row in cursor:
                yield row

    def clear(self):
        with self._get_conn() as conn:
            conn.execute("DELETE FROM gemini_cache")

_registry = None
_registry_init_lock = threading.Lock()

def get_registry():
    global _registry
    if _registry is not None:
        return _registry
    
    with _registry_init_lock:
        if _registry is not None:
            return _registry
            
        try:
            from hermes_cli.config import load_config as _load_pc_cfg
            cfg = _load_pc_cfg().get("prompt_caching", {}) or {}
            custom_path = cfg.get("gemini_registry_path")
        except Exception:
            custom_path = None
            
        try:
            if custom_path:
                db_path = pathlib.Path(custom_path).expanduser().resolve()
            else:
                try:
                    from hermes_constants import STATE_DIR
                    db_path = STATE_DIR / "gemini_cache.sqlite"
                except Exception:
                    db_path = pathlib.Path.home() / ".hermes" / "state" / "gemini_cache.sqlite"
                    
            _registry = CacheRegistry(db_path)
        except Exception as e:
            logger.warning(f"gemini_caching: SQLite registry init failed, falling back to memory: {e}")
            _registry = MemoryRegistry()
            
        return _registry

# Provided for backwards compatibility in tests if they mocked it directly
_GEMINI_CACHE_REGISTRY: Dict[str, Tuple[str, float]] = {}
_registry_lock = threading.Lock()
_ACTIVE_ADAPTERS = weakref.WeakSet()
_HOOK_INSTALLED = False
_HOOK_INSTALLED = False


def compute_prefix_hash(system_prompt: str, memory_blob: str, model: str) -> str:
    """SHA256 of (model + system + memory). Cache key."""
    hasher = hashlib.sha256()
    hasher.update(model.encode("utf-8"))
    hasher.update(b"||")
    hasher.update((system_prompt or "").encode("utf-8"))
    hasher.update(b"||")
    hasher.update((memory_blob or "").encode("utf-8"))
    return hasher.hexdigest()


def should_cache(prefix_token_count: int, model: str) -> bool:
    """True if tokens >= model min threshold."""
    model_lower = model.lower()
    if "pro" in model_lower:
        return prefix_token_count >= 2048
    return prefix_token_count >= 1024


def create_cached_content(
    api_key: str,
    model: str,
    system_instruction: Any,
    contents: List[Dict[str, Any]],
    ttl_seconds: int,
    tools: Any = None,
    tool_config: Any = None,
) -> str:
    """POST /v1beta/cachedContents. Returns resource name 'cachedContents/<id>'."""
    url = f"https://generativelanguage.googleapis.com/v1beta/cachedContents?key={api_key}"

    model_name = f"models/{model}" if not model.startswith("models/") else model

    payload: Dict[str, Any] = {
        "model": model_name,
        "ttl": f"{ttl_seconds}s",
    }
    
    if system_instruction:
        if isinstance(system_instruction, str):
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
        elif isinstance(system_instruction, dict):
            payload["systemInstruction"] = system_instruction

    if contents:
        payload["contents"] = contents
        
    if tools:
        payload["tools"] = tools
        
    if tool_config:
        payload["toolConfig"] = tool_config

    logger.debug("gemini_caching: creating cached content...")
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(url, json=payload, headers={"Content-Type": "application/json"})
        resp.raise_for_status()
        data = resp.json()
        return data["name"]


def delete_cached_content(api_key: str, name: str) -> None:
    """DELETE /v1beta/{name}. Best-effort cleanup."""
    url = f"https://generativelanguage.googleapis.com/v1beta/{name}?key={api_key}"
    try:
        with httpx.Client(timeout=10.0) as client:
            client.delete(url)
    except Exception as e:
        logger.debug(f"gemini_caching: failed to delete {name}: {e}")


def cleanup_all_cached(api_key: str) -> int:
    """Explicitly deletes all cached contents tracked in the registry."""
    deleted_count = 0
    registry = get_registry()
    
    items = list(registry.iter_active())
    registry.clear()
        
    for prefix_hash, name in items:
        try:
            delete_cached_content(api_key, name)
            deleted_count += 1
        except Exception as e:
            logger.debug(f"gemini_caching: failed to delete {name} during cleanup: {e}")
            
    return deleted_count


def _cleanup_all_cached_for_active_adapters(*args, **kwargs):
    api_keys = set()
    for adapter in list(_ACTIVE_ADAPTERS):
        if hasattr(adapter, 'api_key') and adapter.api_key:
            api_keys.add(adapter.api_key)
            
    total_deleted = 0
    if api_keys:
        api_key = next(iter(api_keys))
        total_deleted = cleanup_all_cached(api_key)
    
    if total_deleted > 0:
        logger.debug(f"gemini_caching: deleted {total_deleted} cached content entries during shutdown")


def register_shutdown_hook():
    """Installs atexit and SIGTERM handlers for cache cleanup."""
    global _HOOK_INSTALLED
    if _HOOK_INSTALLED:
        return
    _HOOK_INSTALLED = True
    
    atexit.register(_cleanup_all_cached_for_active_adapters)
    
    def sigterm_handler(signum, frame):
        _cleanup_all_cached_for_active_adapters()
        sys.exit(0)
        
    try:
        current_handler = signal.getsignal(signal.SIGTERM)
        if current_handler in (signal.SIG_DFL, signal.SIG_IGN, None):
            signal.signal(signal.SIGTERM, sigterm_handler)
    except Exception:
        pass
