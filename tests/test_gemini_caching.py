import time
import pytest
from unittest.mock import patch, MagicMock
from httpx import HTTPStatusError

from agent.gemini_caching import (
    compute_prefix_hash,
    should_cache,
    create_cached_content,
    delete_cached_content,
    _GEMINI_CACHE_REGISTRY,
)

@pytest.fixture(autouse=True)
def isolated_registry(tmp_path):
    import agent.gemini_caching
    import threading
    with patch("hermes_cli.config.load_config") as mock_cfg:
        mock_cfg.return_value = {"prompt_caching": {"gemini_registry_path": str(tmp_path / "test_cache.sqlite")}}
        agent.gemini_caching._registry = None
        agent.gemini_caching._registry_init_lock = threading.Lock()
        yield
        agent.gemini_caching._registry = None

def test_prefix_hash_stable():
    hash1 = compute_prefix_hash("system", "memory", "gemini-2.5-flash")
    hash2 = compute_prefix_hash("system", "memory", "gemini-2.5-flash")
    assert hash1 == hash2

def test_prefix_hash_changes_on_model_swap():
    hash1 = compute_prefix_hash("system", "memory", "gemini-2.5-flash")
    hash2 = compute_prefix_hash("system", "memory", "gemini-2.5-pro")
    assert hash1 != hash2

def test_should_cache_below_threshold():
    assert not should_cache(1023, "gemini-2.5-flash")
    assert not should_cache(2047, "gemini-2.5-pro")

def test_should_cache_above_threshold():
    assert should_cache(1024, "gemini-2.5-flash")
    assert should_cache(2048, "gemini-2.5-pro")
    assert should_cache(5000, "gemini-2.5-flash")

@patch("agent.gemini_caching.httpx.Client")
def test_create_cached_content_success(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value.__enter__.return_value = mock_client
    
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"name": "cachedContents/12345"}
    mock_client.post.return_value = mock_resp
    
    name = create_cached_content(
        "test-api-key",
        "gemini-2.5-flash",
        "system_instruction_text",
        [{"role": "user", "parts": [{"text": "memory"}]}],
        300
    )
    
    assert name == "cachedContents/12345"
    mock_client.post.assert_called_once()
    
    # Verify the payload structure
    call_kwargs = mock_client.post.call_args[1]
    payload = call_kwargs["json"]
    assert payload["model"] == "models/gemini-2.5-flash"
    assert payload["ttl"] == "300s"
    assert payload["systemInstruction"] == {"parts": [{"text": "system_instruction_text"}]}
    assert payload["contents"] == [{"role": "user", "parts": [{"text": "memory"}]}]

@patch("agent.gemini_caching.httpx.Client")
def test_create_failure_falls_back(mock_client_class):
    mock_client = MagicMock()
    mock_client_class.return_value.__enter__.return_value = mock_client
    
    mock_resp = MagicMock()
    mock_resp.raise_for_status.side_effect = Exception("API Error")
    mock_client.post.return_value = mock_resp
    
    with pytest.raises(Exception, match="API Error"):
        create_cached_content(
            "test-api-key",
            "gemini-2.5-flash",
            "system_instruction_text",
            [],
            300
        )

@patch("agent.gemini_caching.delete_cached_content")
def test_cleanup_all_cached_deletes_each_entry(mock_delete):
    from agent.gemini_caching import get_registry, cleanup_all_cached
    registry = get_registry()
    registry.clear()
    registry.set("hash1", "cachedContents/1", 9999999999, "gemini-2.5-flash")
    registry.set("hash2", "cachedContents/2", 9999999999, "gemini-2.5-flash")
    
    deleted_count = cleanup_all_cached("dummy_key")
    
    assert deleted_count == 2
    assert len(list(registry.iter_active())) == 0
    mock_delete.assert_any_call("dummy_key", "cachedContents/1")
    mock_delete.assert_any_call("dummy_key", "cachedContents/2")

@patch("agent.gemini_caching.delete_cached_content")
def test_cleanup_swallows_per_entry_errors(mock_delete):
    from agent.gemini_caching import get_registry, cleanup_all_cached
    registry = get_registry()
    registry.clear()
    registry.set("hash1", "cachedContents/1", 9999999999, "gemini-2.5-flash")
    registry.set("hash2", "cachedContents/2", 9999999999, "gemini-2.5-flash")
    
    def side_effect(key, name):
        if name == "cachedContents/1":
            raise Exception("Delete failed")
    mock_delete.side_effect = side_effect
    
    deleted_count = cleanup_all_cached("dummy_key")
    
    assert deleted_count == 1
    assert len(list(registry.iter_active())) == 0
    mock_delete.assert_any_call("dummy_key", "cachedContents/1")
    mock_delete.assert_any_call("dummy_key", "cachedContents/2")

@patch("agent.gemini_caching.atexit")
def test_register_shutdown_hook_is_idempotent(mock_atexit):
    import agent.gemini_caching
    # reset state for test
    agent.gemini_caching._HOOK_INSTALLED = False
    
    agent.gemini_caching.register_shutdown_hook()
    agent.gemini_caching.register_shutdown_hook()
    
    assert mock_atexit.register.call_count == 1

def test_signal_handler_does_not_overwrite_existing():
    import signal
    import agent.gemini_caching
    
    def dummy_handler(signum, frame):
        pass
        
    old_handler = signal.getsignal(signal.SIGTERM)
    try:
        signal.signal(signal.SIGTERM, dummy_handler)
        
        agent.gemini_caching._HOOK_INSTALLED = False
        agent.gemini_caching.register_shutdown_hook()
        
        assert signal.getsignal(signal.SIGTERM) == dummy_handler
    finally:
        signal.signal(signal.SIGTERM, old_handler)

def test_registry_persists_across_instances(tmp_path):
    from agent.gemini_caching import CacheRegistry
    db_path = tmp_path / "cache.sqlite"
    r1 = CacheRegistry(db_path)
    r1.set("hash_a", "cache_a", time.time() + 1000, "gemini-2.5-flash")
    
    r2 = CacheRegistry(db_path)
    res = r2.get("hash_a")
    assert res is not None
    assert res[0] == "cache_a"

def test_registry_evicts_expired_on_get(tmp_path):
    from agent.gemini_caching import CacheRegistry
    db_path = tmp_path / "cache.sqlite"
    r = CacheRegistry(db_path)
    r.set("hash_b", "cache_b", time.time() - 100, "gemini-2.5-flash")
    
    assert r.get("hash_b") is None

def test_registry_handles_concurrent_writers(tmp_path):
    from agent.gemini_caching import CacheRegistry
    import threading
    db_path = tmp_path / "cache.sqlite"
    
    def writer(hash_val, cache_val):
        r = CacheRegistry(db_path)
        r.set(hash_val, cache_val, time.time() + 1000, "gemini-2.5-flash")
        
    t1 = threading.Thread(target=writer, args=("hash_1", "cache_1"))
    t2 = threading.Thread(target=writer, args=("hash_2", "cache_2"))
    
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    
    r_check = CacheRegistry(db_path)
    assert r_check.get("hash_1")[0] == "cache_1"
    assert r_check.get("hash_2")[0] == "cache_2"

def test_registry_corrupt_db_falls_back_to_memory(tmp_path):
    import agent.gemini_caching
    import threading
    db_path = tmp_path / "corrupt.sqlite"
    db_path.write_text("not a sqlite database")
    
    # We patch hermes_cli.config.load_config instead of agent.gemini_caching._load_pc_cfg
    with patch("hermes_cli.config.load_config") as mock_cfg:
        mock_cfg.return_value = {"prompt_caching": {"gemini_registry_path": str(db_path)}}
        
        # Reset singleton state
        agent.gemini_caching._registry = None
        agent.gemini_caching._registry_init_lock = threading.Lock()
        
        reg = agent.gemini_caching.get_registry()
        assert isinstance(reg, agent.gemini_caching.MemoryRegistry)

def test_prune_expired_removes_only_expired(tmp_path):
    from agent.gemini_caching import CacheRegistry
    db_path = tmp_path / "cache.sqlite"
    r = CacheRegistry(db_path)
    r.set("hash_c", "cache_c", time.time() - 100, "gemini-2.5-flash")
    r.set("hash_d", "cache_d", time.time() + 1000, "gemini-2.5-flash")
    
    r.prune_expired()
    
    # expired is gone
    with r._get_conn() as conn:
        cursor = conn.execute("SELECT COUNT(*) FROM gemini_cache WHERE prefix_hash = 'hash_c'")
        assert cursor.fetchone()[0] == 0
        
        # active is kept
        cursor = conn.execute("SELECT COUNT(*) FROM gemini_cache WHERE prefix_hash = 'hash_d'")
        assert cursor.fetchone()[0] == 1
