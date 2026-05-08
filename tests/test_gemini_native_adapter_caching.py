import time
import pytest
from unittest.mock import patch, MagicMock

from agent.gemini_native_adapter import GeminiNativeClient
from agent.gemini_caching import get_registry, compute_prefix_hash

@pytest.fixture
def mock_client():
    return GeminiNativeClient(api_key="test-api-key")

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

@patch("agent.gemini_caching.create_cached_content")
def test_registry_miss_creates(mock_create, mock_client):
    mock_create.return_value = "cachedContents/new-123"
    
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"candidates": [{"content": {"parts": [{"text": "response"}]}}]}
    mock_client._http.post = MagicMock(return_value=mock_resp)

    
    messages = [
        {"role": "system", "content": "I am a system prompt that is very long." * 100},
        {"role": "user", "content": "Hello world. I am user with some memory." * 50},
        {"role": "assistant", "content": "Hello."},
        {"role": "user", "content": "Are you there?"}
    ]
    
    mock_client._create_chat_completion(
        model="gemini-2.5-flash",
        messages=messages,
        extra_body={"cache_ttl": "5m"}
    )
    
    mock_create.assert_called_once()
    
    # Verify cachedContent was added to the request body
    call_kwargs = mock_client._http.post.call_args[1]
    payload = call_kwargs["json"]
    assert payload["cachedContent"] == "cachedContents/new-123"
    assert "systemInstruction" not in payload
    assert len(payload["contents"]) == 2

@patch("agent.gemini_caching.create_cached_content")
def test_registry_hit_skips_create(mock_create, mock_client):
    sys_text = "I am a system prompt that is very long." * 100
    first_msg_text = "Hello world. I am user with some memory." * 50
    model = "gemini-2.5-flash"
    
    prefix_hash = compute_prefix_hash(sys_text, first_msg_text, model)
    get_registry().set(prefix_hash, "cachedContents/existing-456", time.time() + 300, model)
    
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"candidates": [{"content": {"parts": [{"text": "response"}]}}]}
    mock_client._http.post = MagicMock(return_value=mock_resp)
    
    messages = [
        {"role": "system", "content": sys_text},
        {"role": "user", "content": first_msg_text},
        {"role": "assistant", "content": "Hello."},
        {"role": "user", "content": "Are you there?"}
    ]
    
    mock_client._create_chat_completion(
        model=model,
        messages=messages,
        extra_body={"cache_ttl": "5m"}
    )
    
    mock_create.assert_not_called()
    
    call_kwargs = mock_client._http.post.call_args[1]
    payload = call_kwargs["json"]
    assert payload["cachedContent"] == "cachedContents/existing-456"

@patch("agent.gemini_caching.create_cached_content")
def test_expired_entry_recreates(mock_create, mock_client):
    sys_text = "I am a system prompt that is very long." * 100
    first_msg_text = "Hello world. I am user with some memory." * 50
    model = "gemini-2.5-flash"
    
    prefix_hash = compute_prefix_hash(sys_text, first_msg_text, model)
    get_registry().set(prefix_hash, "cachedContents/expired-789", time.time() - 100, model) # expired
    
    mock_create.return_value = "cachedContents/new-789"
    
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"candidates": [{"content": {"parts": [{"text": "response"}]}}]}
    mock_client._http.post = MagicMock(return_value=mock_resp)
    
    messages = [
        {"role": "system", "content": sys_text},
        {"role": "user", "content": first_msg_text},
        {"role": "assistant", "content": "Hello."},
        {"role": "user", "content": "Are you there?"}
    ]
    
    mock_client._create_chat_completion(
        model=model,
        messages=messages,
        extra_body={"cache_ttl": "5m"}
    )
    
    mock_create.assert_called_once()
    
    call_kwargs = mock_client._http.post.call_args[1]
    payload = call_kwargs["json"]
    assert payload["cachedContent"] == "cachedContents/new-789"

@patch("agent.gemini_caching.create_cached_content")
def test_create_failure_falls_back(mock_create, mock_client):
    mock_create.side_effect = Exception("API Error")
    
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"candidates": [{"content": {"parts": [{"text": "response"}]}}]}
    mock_client._http.post = MagicMock(return_value=mock_resp)
    
    sys_text = "I am a system prompt that is very long." * 100
    first_msg_text = "Hello world. I am user with some memory." * 50
    messages = [
        {"role": "system", "content": sys_text},
        {"role": "user", "content": first_msg_text},
        {"role": "assistant", "content": "Hello."},
        {"role": "user", "content": "Are you there?"}
    ]
    
    # Should not raise exception
    mock_client._create_chat_completion(
        model="gemini-2.5-flash",
        messages=messages,
        extra_body={"cache_ttl": "5m"}
    )
    
    mock_create.assert_called_once()
    
    # Verify cachedContent was NOT added, but request was still made
    call_kwargs = mock_client._http.post.call_args[1]
    payload = call_kwargs["json"]
    assert "cachedContent" not in payload
    assert "systemInstruction" in payload
    assert len(payload["contents"]) == 3

@patch("agent.gemini_caching.create_cached_content")
def test_single_message_skips_cache(mock_create, mock_client):
    sys_text = "I am a system prompt that is very long." * 100
    first_msg_text = "Just a quick question"
    model = "gemini-2.5-flash"
    
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"candidates": [{"content": {"parts": [{"text": "response"}]}}]}
    mock_client._http.post = MagicMock(return_value=mock_resp)
    
    messages = [
        {"role": "system", "content": sys_text},
        {"role": "user", "content": first_msg_text}
    ]
    
    mock_client._create_chat_completion(
        model=model,
        messages=messages,
        extra_body={"cache_ttl": "5m"}
    )
    
    mock_create.assert_not_called()
    call_kwargs = mock_client._http.post.call_args[1]
    payload = call_kwargs["json"]
    assert "cachedContent" not in payload
    assert len(payload["contents"]) == 1
