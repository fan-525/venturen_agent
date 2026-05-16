import os
import time
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

load_dotenv()

try:
    from neo4j import GraphDatabase
except Exception:  # pragma: no cover
    GraphDatabase = None


class Neo4jConfig:
    def __init__(self):
        self.uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.user = os.getenv("NEO4J_USER", "neo4j")
        self.password = os.getenv("NEO4J_PASSWORD", "neo4j")
        self.timeout = int(os.getenv("NEO4J_TIMEOUT", "8"))
        self.cache_ttl = int(os.getenv("NEO4J_CACHE_TTL", "120"))
        self.driver = None
        self._cache: Dict[str, Dict[str, Any]] = {}

    def connect(self) -> bool:
        if GraphDatabase is None:
            return False
        try:
            self.driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
            self.driver.verify_connectivity()
            return True
        except Exception:
            self.driver = None
            return False

    def close(self) -> None:
        if self.driver:
            self.driver.close()
            self.driver = None

    def reconnect(self) -> bool:
        self.close()
        return self.connect()

    def is_connected(self) -> bool:
        return self.driver is not None

    def _get_cache(self, key: str) -> Optional[List[Dict[str, Any]]]:
        cached = self._cache.get(key)
        if not cached:
            return None
        if time.time() - cached["ts"] > self.cache_ttl:
            self._cache.pop(key, None)
            return None
        return cached["data"]

    def _set_cache(self, key: str, value: List[Dict[str, Any]]) -> None:
        self._cache[key] = {"ts": time.time(), "data": value}

    def run_read(self, query: str, params: Optional[Dict[str, Any]] = None, use_cache: bool = True) -> List[Dict[str, Any]]:
        cache_key = f"R::{query}::{params}"
        if use_cache:
            cached = self._get_cache(cache_key)
            if cached is not None:
                return cached
        if not self.is_connected():
            return []
        try:
            with self.driver.session() as session:
                records = session.run(query, params or {}, timeout=self.timeout)
                result = [record.data() for record in records]
            if use_cache:
                self._set_cache(cache_key, result)
            return result
        except Exception:
            return []

    def run_write(self, query: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if not self.is_connected():
            return {"success": False, "msg": "neo4j disconnected"}
        try:
            with self.driver.session() as session:
                summary = session.run(query, params or {}, timeout=self.timeout).consume()
            return {
                "success": True,
                "counters": summary.counters.__dict__ if summary and summary.counters else {}
            }
        except Exception as exc:
            return {"success": False, "msg": str(exc)}


neo4j_config = Neo4jConfig()
neo4j_config.connect()
