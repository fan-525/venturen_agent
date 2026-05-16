"""
基于内存的缓存模块，支持TTL和LRU淘汰
"""
import os
import time
from collections import OrderedDict
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Tuple
from dotenv import load_dotenv

load_dotenv()

CACHE_ENABLED = os.getenv("CACHE_ENABLED", "true").lower() == "true"
CACHE_DEFAULT_TTL = int(os.getenv("CACHE_DEFAULT_TTL", "300"))
CACHE_MAX_SIZE = int(os.getenv("CACHE_MAX_SIZE", "1000"))


class CacheItem:
    """缓存项"""
    
    def __init__(self, value: Any, ttl: int):
        self.value = value
        self.expires_at = time.time() + ttl
        self.access_count = 0
        self.last_accessed = time.time()
        self.created_at = time.time()
    
    def is_expired(self) -> bool:
        return time.time() > self.expires_at
    
    def access(self):
        self.access_count += 1
        self.last_accessed = time.time()
    
    def remaining_ttl(self) -> float:
        return max(0, self.expires_at - time.time())


class LRUTTLCache:
    """LRU+TTL缓存"""
    
    def __init__(self, max_size: int = CACHE_MAX_SIZE, default_ttl: int = CACHE_DEFAULT_TTL):
        self.max_size = max_size
        self.default_ttl = default_ttl
        self.cache: OrderedDict[str, CacheItem] = OrderedDict()
        self.hits = 0
        self.misses = 0
        self.evictions = 0
    
    def get(self, key: str) -> Tuple[Optional[Any], bool]:
        """获取缓存值，返回(值, 是否命中)"""
        if not CACHE_ENABLED:
            return None, False
        
        if key not in self.cache:
            self.misses += 1
            return None, False
        
        item = self.cache[key]
        
        # 检查是否过期
        if item.is_expired():
            del self.cache[key]
            self.misses += 1
            return None, False
        
        # 更新访问信息
        item.access()
        self.cache.move_to_end(key)
        self.hits += 1
        return item.value, True
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """设置缓存值"""
        if not CACHE_ENABLED:
            return
        
        # 如果缓存已满，淘汰最久未使用的项
        if len(self.cache) >= self.max_size:
            self._evict()
        
        ttl = ttl or self.default_ttl
        item = CacheItem(value, ttl)
        self.cache[key] = item
        self.cache.move_to_end(key)
    
    def delete(self, key: str) -> bool:
        """删除缓存项"""
        if key in self.cache:
            del self.cache[key]
            return True
        return False
    
    def clear(self) -> None:
        """清空缓存"""
        self.cache.clear()
        self.hits = 0
        self.misses = 0
        self.evictions = 0
    
    def cleanup(self) -> int:
        """清理过期项，返回清理数量"""
        if not CACHE_ENABLED:
            return 0
        
        expired_keys = []
        for key, item in self.cache.items():
            if item.is_expired():
                expired_keys.append(key)
        
        for key in expired_keys:
            del self.cache[key]
        
        return len(expired_keys)
    
    def _evict(self) -> None:
        """淘汰最久未使用的项"""
        if not self.cache:
            return
        
        # 找到最久未访问且即将过期的项
        oldest_key = None
        oldest_access = float('inf')
        oldest_expiry = float('inf')
        
        for key, item in self.cache.items():
            if item.last_accessed < oldest_access:
                oldest_key = key
                oldest_access = item.last_accessed
                oldest_expiry = item.expires_at
        
        if oldest_key:
            del self.cache[oldest_key]
            self.evictions += 1
    
    def stats(self) -> Dict[str, Any]:
        """获取缓存统计信息"""
        total = len(self.cache)
        total_hits = self.hits
        total_misses = self.misses
        hit_rate = total_hits / max(1, total_hits + total_misses)
        
        # 计算平均TTL和访问次数
        avg_ttl = 0
        avg_access = 0
        if total > 0:
            total_ttl = sum(item.remaining_ttl() for item in self.cache.values())
            total_access = sum(item.access_count for item in self.cache.values())
            avg_ttl = total_ttl / total
            avg_access = total_access / total
        
        return {
            "total_items": total,
            "max_size": self.max_size,
            "hits": total_hits,
            "misses": total_misses,
            "evictions": self.evictions,
            "hit_rate": round(hit_rate, 4),
            "avg_ttl_seconds": round(avg_ttl, 2),
            "avg_access_count": round(avg_access, 2),
            "enabled": CACHE_ENABLED
        }
    
    def keys(self) -> list:
        """获取所有键"""
        return list(self.cache.keys())
    
    def exists(self, key: str) -> bool:
        """检查键是否存在且未过期"""
        if key not in self.cache:
            return False
        return not self.cache[key].is_expired()


# 全局缓存实例
memory_cache = LRUTTLCache()


def cached(key: str, ttl: Optional[int] = None):
    """缓存装饰器"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            # 生成缓存键
            cache_key = f"{key}:{str(args)}:{str(kwargs)}"
            
            # 尝试从缓存获取
            cached_value, hit = memory_cache.get(cache_key)
            if hit:
                return cached_value
            
            # 执行函数
            result = func(*args, **kwargs)
            
            # 缓存结果
            memory_cache.set(cache_key, result, ttl)
            return result
        return wrapper
    return decorator


def async_cached(key: str, ttl: Optional[int] = None):
    """异步缓存装饰器"""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # 生成缓存键
            cache_key = f"{key}:{str(args)}:{str(kwargs)}"
            
            # 尝试从缓存获取
            cached_value, hit = memory_cache.get(cache_key)
            if hit:
                return cached_value
            
            # 执行异步函数
            result = await func(*args, **kwargs)
            
            # 缓存结果
            memory_cache.set(cache_key, result, ttl)
            return result
        return wrapper
    return decorator


def clear_cache(pattern: str = None) -> int:
    """清空缓存，可选按模式删除"""
    if pattern is None:
        count = len(memory_cache.cache)
        memory_cache.clear()
        return count
    
    # 按模式删除
    keys_to_delete = []
    for key in memory_cache.keys():
        if pattern in key:
            keys_to_delete.append(key)
    
    for key in keys_to_delete:
        memory_cache.delete(key)
    
    return len(keys_to_delete)