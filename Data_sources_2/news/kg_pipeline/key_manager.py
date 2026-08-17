#!/usr/bin/env python3
import json
import os
import time
import threading
from typing import Tuple, Any, Optional

KEYS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "api_keys.json")

class KeyPoolManager:
    """
    Thread-safe API Key Pool Manager that:
    1. Loads multiple API keys from api_keys.json (Gemini, Groq, OpenAI).
    2. Round-robins across active keys across multiple parallel worker threads.
    3. When a key hits rate limits (429/Resource Exhausted), puts it into a 45s cooldown state.
    4. Automatically rotates to the next available healthy key (or switches provider pools).
    5. Re-activates cooled-down keys automatically after their timer expires.
    """
    def __init__(self, keys_filepath: str = KEYS_FILE, cooldown_seconds: float = 45.0):
        self.keys_filepath = keys_filepath
        self.cooldown_seconds = cooldown_seconds
        self.lock = threading.Lock()
        self.pool = {"gemini": [], "groq": [], "openai": []}
        self.cooldowns = {}  # { (provider, key): cooldown_end_time }
        self.indices = {"gemini": 0, "groq": 0, "openai": 0}
        self.clients = {}  # Cache instantiated SDK clients for speed
        # Track recent consecutive failures per provider to deprioritize struggling ones
        self.fail_counts = {"gemini": 0, "groq": 0, "openai": 0}
        self._global_call_counter = 0  # Used to interleave providers evenly
        self.reload_keys()

    def reload_keys(self):
        with self.lock:
            if os.path.exists(self.keys_filepath):
                try:
                    with open(self.keys_filepath, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    for prov in ("gemini", "groq", "openai"):
                        keys = [k.strip() for k in data.get(prov, []) if k and k.strip()]
                        self.pool[prov] = keys
                except Exception as e:
                    print(f"[KEY POOL ERROR] Failed reading {self.keys_filepath}: {e}")
            
            # Also load any environment variables if set and not in pool
            for prov, env_name in [("gemini", "GEMINI_API_KEY"), ("groq", "GROQ_API_KEY"), ("openai", "OPENAI_API_KEY")]:
                val = os.getenv(env_name)
                if val and val.strip() and val.strip() not in self.pool[prov]:
                    self.pool[prov].append(val.strip())

    def _is_active(self, provider: str, key: str) -> bool:
        now = time.time()
        if (provider, key) in self.cooldowns:
            if now >= self.cooldowns[(provider, key)]:
                del self.cooldowns[(provider, key)]
                print(f"[KEY POOL] Key {key[:8]}... ({provider}) finished cooldown. Active again!")
                return True
            return False
        return True

    def _count_active_keys(self, provider: str) -> int:
        """Returns how many keys in a provider pool are NOT on cooldown."""
        now = time.time()
        return sum(
            1 for k in self.pool.get(provider, [])
            if (provider, k) not in self.cooldowns or now >= self.cooldowns[(provider, k)]
        )

    def get_client(self, preferred_provider: str = None) -> Tuple[Optional[str], Optional[str], Optional[Any]]:
        """Returns (provider, api_key, sdk_client).
        Interleaves Gemini and Groq evenly across threads instead of draining one pool first.
        Automatically deprioritizes a provider that keeps failing."""
        with self.lock:
            self._global_call_counter += 1

            # Build a priority-sorted provider list:
            # Sort by (fail_count DESC, active_key_count ASC) so the healthiest pool with most keys goes first
            active_providers = [
                p for p in ("gemini", "groq", "openai")
                if self.pool.get(p) and self._count_active_keys(p) > 0
            ]
            # Interleave: if both Gemini and Groq are healthy, alternate between them per call
            if len(active_providers) > 1:
                active_providers.sort(key=lambda p: (self.fail_counts[p], -len(self.pool[p])))
                # Rotate provider order every call so threads don't all pile onto same provider
                rotate_by = self._global_call_counter % len(active_providers)
                active_providers = active_providers[rotate_by:] + active_providers[:rotate_by]

            # Add all providers as fallback (even if all keys on cooldown, we try them in order)
            all_providers = active_providers + [p for p in ("gemini", "groq", "openai") if p not in active_providers]
            if preferred_provider and preferred_provider in all_providers:
                all_providers.remove(preferred_provider)
                all_providers.insert(0, preferred_provider)

            for prov in all_providers:
                keys = self.pool.get(prov, [])
                if not keys:
                    continue
                n = len(keys)
                for _ in range(n):
                    idx = self.indices[prov] % n
                    self.indices[prov] = (idx + 1) % n
                    key = keys[idx]
                    if self._is_active(prov, key):
                        client = self._get_or_create_client(prov, key)
                        if client:
                            self.fail_counts[prov] = max(0, self.fail_counts[prov] - 1)  # Reward success
                            return (prov, key, client)

            return (None, None, None)

    def _get_or_create_client(self, provider: str, key: str) -> Any:
        cache_key = (provider, key)
        if cache_key in self.clients:
            return self.clients[cache_key]
            
        try:
            if provider == "gemini":
                from google import genai
                client = genai.Client(api_key=key)
            elif provider == "groq":
                from groq import Groq
                client = Groq(api_key=key)
            elif provider == "openai":
                from openai import OpenAI
                client = OpenAI(api_key=key)
            else:
                return None
            self.clients[cache_key] = client
            return client
        except Exception as e:
            print(f"[KEY POOL ERROR] Could not initialize client for {provider} key {key[:8]}...: {e}")
            return None

    def report_error(self, provider: str, key: str, error_msg: str):
        """Called when a worker thread hits a rate limit or connection error on a key."""
        err_lower = str(error_msg).lower()
        # Trigger cooldown on 429, resource exhausted, too many requests, quota exceeded, or server overload/timeouts
        if any(w in err_lower for w in ["429", "resource_exhausted", "too many requests", "quota", "rate_limit", "timeout", "connection", "503", "500", "overloaded"]):
            with self.lock:
                self.cooldowns[(provider, key)] = time.time() + self.cooldown_seconds
                self.fail_counts[provider] = self.fail_counts.get(provider, 0) + 1
                # Figure out which provider we'll switch to
                next_providers = [p for p in ("gemini", "groq", "openai") if p != provider and self._count_active_keys(p) > 0]
                switch_msg = f"Switching to {next_providers[0].upper()}" if next_providers else "No other provider available, waiting for cooldown"
                print(f"⏳ [KEY COOLDOWN] {provider.upper()} key {key[:8]}... rate limited. On {self.cooldown_seconds}s cooldown. {switch_msg}!")

# Global singleton
key_pool = KeyPoolManager()
