"""
系统监控、日志和错误处理模块
"""
import asyncio
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, Optional, Callable

from dotenv import load_dotenv

load_dotenv()

CN_TZ = timezone(timedelta(hours=8))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_FORMAT = os.getenv("LOG_FORMAT", "json")
ENABLE_METRICS = os.getenv("ENABLE_METRICS", "true").lower() == "true"


class StructuredLogger:
    """结构化日志记录器"""
    
    def __init__(self, name: str = "venture_agent"):
        self.name = name
        self.logger = logging.getLogger(name)
        self.logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
        
        if not self.logger.handlers:
            handler = logging.StreamHandler(sys.stdout)
            
            if LOG_FORMAT == "json":
                formatter = JSONFormatter()
            else:
                formatter = logging.Formatter(
                    '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
                )
            
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
        
        # 初始化指标收集器
        self.metrics = MetricsCollector()
    
    def log(self, level: str, message: str, **extra):
        """记录日志"""
        extra_fields = {
            "timestamp": datetime.now(CN_TZ).isoformat(),
            "service": self.name,
            **extra
        }
        
        log_method = getattr(self.logger, level.lower(), self.logger.info)
        if LOG_FORMAT == "json":
            log_method(json.dumps({
                "level": level.upper(),
                "message": message,
                **extra_fields
            }, ensure_ascii=False))
        else:
            log_method(f"{message} | {json.dumps(extra_fields, ensure_ascii=False)}")
    
    def info(self, message: str, **extra):
        """信息级别日志"""
        self.log("INFO", message, **extra)
    
    def warning(self, message: str, **extra):
        """警告级别日志"""
        self.log("WARNING", message, **extra)
    
    def error(self, message: str, **extra):
        """错误级别日志"""
        self.log("ERROR", message, **extra)
    
    def debug(self, message: str, **extra):
        """调试级别日志"""
        self.log("DEBUG", message, **extra)
    
    def critical(self, message: str, **extra):
        """严重级别日志"""
        self.log("CRITICAL", message, **extra)
    
    def log_llm_request(self, request_id: str, provider: str, model: str, 
                       prompt_length: int, **extra):
        """记录LLM请求"""
        self.info("LLM request", 
                 request_id=request_id,
                 provider=provider,
                 model=model,
                 prompt_length=prompt_length,
                 **extra)
    
    def log_llm_response(self, request_id: str, provider: str, model: str,
                        response_length: int, latency: float, error: Optional[str] = None,
                        **extra):
        """记录LLM响应"""
        if error:
            self.error("LLM response error",
                      request_id=request_id,
                      provider=provider,
                      model=model,
                      latency=latency,
                      error=error,
                      **extra)
        else:
            self.info("LLM response",
                     request_id=request_id,
                     provider=provider,
                     model=model,
                     response_length=response_length,
                     latency=latency,
                     **extra)
        
        # 记录指标
        if ENABLE_METRICS:
            self.metrics.record_llm_call(
                provider=provider,
                model=model,
                latency=latency,
                success=error is None
            )
    
    def log_api_request(self, endpoint: str, method: str, status_code: int,
                       duration: float, client_ip: str = "", **extra):
        """记录API请求"""
        self.info("API request",
                 endpoint=endpoint,
                 method=method,
                 status_code=status_code,
                 duration=duration,
                 client_ip=client_ip,
                 **extra)
        
        # 记录指标
        if ENABLE_METRICS:
            self.metrics.record_api_call(
                endpoint=endpoint,
                method=method,
                status_code=status_code,
                duration=duration
            )
    
    def log_cache_hit(self, cache_key: str, hit: bool, **extra):
        """记录缓存命中"""
        if hit:
            self.debug("Cache hit", cache_key=cache_key, **extra)
        else:
            self.debug("Cache miss", cache_key=cache_key, **extra)
        
        # 记录指标
        if ENABLE_METRICS:
            self.metrics.record_cache_access(hit=hit)
    
    def log_error(self, error_type: str, error_msg: str, traceback: str = "",
                 context: Optional[Dict[str, Any]] = None, **extra):
        """记录错误"""
        error_data = {
            "error_type": error_type,
            "error_msg": error_msg,
            "traceback": traceback,
            "context": context or {}
        }
        
        self.error("System error", **error_data, **extra)
        
        # 记录指标
        if ENABLE_METRICS:
            self.metrics.record_error(error_type=error_type)


class JSONFormatter(logging.Formatter):
    """JSON格式日志格式化器"""
    
    def format(self, record: logging.LogRecord) -> str:
        # 解析JSON字符串（如果是JSON格式）
        if record.getMessage().startswith('{'):
            try:
                log_data = json.loads(record.getMessage())
                # 添加默认字段
                if "level" not in log_data:
                    log_data["level"] = record.levelname
                if "timestamp" not in log_data:
                    log_data["timestamp"] = datetime.now(CN_TZ).isoformat()
                
                return json.dumps(log_data, ensure_ascii=False)
            except json.JSONDecodeError:
                pass
        
        # 回退到普通格式
        log_data = {
            "timestamp": datetime.now(CN_TZ).isoformat(),
            "level": record.levelname,
            "name": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "lineno": record.lineno
        }
        
        # 添加额外字段
        if hasattr(record, "extra") and isinstance(record.extra, dict):
            log_data.update(record.extra)
        
        return json.dumps(log_data, ensure_ascii=False)


class MetricsCollector:
    """指标收集器"""
    
    def __init__(self):
        self.metrics: Dict[str, Any] = {
            "start_time": time.time(),
            "api_calls": {"total": 0, "by_endpoint": {}, "by_status": {}},
            "llm_calls": {"total": 0, "by_provider": {}, "errors": 0},
            "cache": {"hits": 0, "misses": 0, "hit_rate": 0.0},
            "errors": {"total": 0, "by_type": {}},
            "latency": {"api": [], "llm": []}
        }
    
    def record_api_call(self, endpoint: str, method: str, 
                       status_code: int, duration: float):
        """记录API调用"""
        self.metrics["api_calls"]["total"] += 1
        
        # 按端点统计
        endpoint_key = f"{method} {endpoint}"
        if endpoint_key not in self.metrics["api_calls"]["by_endpoint"]:
            self.metrics["api_calls"]["by_endpoint"][endpoint_key] = {
                "count": 0,
                "total_duration": 0,
                "avg_duration": 0
            }
        
        ep_metrics = self.metrics["api_calls"]["by_endpoint"][endpoint_key]
        ep_metrics["count"] += 1
        ep_metrics["total_duration"] += duration
        ep_metrics["avg_duration"] = ep_metrics["total_duration"] / ep_metrics["count"]
        
        # 按状态码统计
        status_str = str(status_code)
        if status_str not in self.metrics["api_calls"]["by_status"]:
            self.metrics["api_calls"]["by_status"][status_str] = 0
        self.metrics["api_calls"]["by_status"][status_str] += 1
        
        # 记录延迟
        self.metrics["latency"]["api"].append(duration)
        # 保持最近1000个记录
        if len(self.metrics["latency"]["api"]) > 1000:
            self.metrics["latency"]["api"] = self.metrics["latency"]["api"][-1000:]
    
    def record_llm_call(self, provider: str, model: str, 
                       latency: float, success: bool):
        """记录LLM调用"""
        self.metrics["llm_calls"]["total"] += 1
        
        # 按提供商统计
        if provider not in self.metrics["llm_calls"]["by_provider"]:
            self.metrics["llm_calls"]["by_provider"][provider] = {
                "count": 0,
                "errors": 0,
                "total_latency": 0,
                "avg_latency": 0,
                "models": {}
            }
        
        provider_metrics = self.metrics["llm_calls"]["by_provider"][provider]
        provider_metrics["count"] += 1
        provider_metrics["total_latency"] += latency
        provider_metrics["avg_latency"] = provider_metrics["total_latency"] / provider_metrics["count"]
        
        if not success:
            provider_metrics["errors"] += 1
            self.metrics["llm_calls"]["errors"] += 1
        
        # 按模型统计
        if model not in provider_metrics["models"]:
            provider_metrics["models"][model] = {
                "count": 0,
                "avg_latency": 0
            }
        
        model_metrics = provider_metrics["models"][model]
        model_metrics["count"] += 1
        
        # 记录延迟
        self.metrics["latency"]["llm"].append(latency)
        # 保持最近1000个记录
        if len(self.metrics["latency"]["llm"]) > 1000:
            self.metrics["latency"]["llm"] = self.metrics["latency"]["llm"][-1000:]
    
    def record_cache_access(self, hit: bool):
        """记录缓存访问"""
        if hit:
            self.metrics["cache"]["hits"] += 1
        else:
            self.metrics["cache"]["misses"] += 1
        
        total = self.metrics["cache"]["hits"] + self.metrics["cache"]["misses"]
        if total > 0:
            self.metrics["cache"]["hit_rate"] = self.metrics["cache"]["hits"] / total
    
    def record_error(self, error_type: str):
        """记录错误"""
        self.metrics["errors"]["total"] += 1
        
        if error_type not in self.metrics["errors"]["by_type"]:
            self.metrics["errors"]["by_type"][error_type] = 0
        self.metrics["errors"]["by_type"][error_type] += 1
    
    def get_metrics(self) -> Dict[str, Any]:
        """获取当前指标"""
        uptime = time.time() - self.metrics["start_time"]
        
        # 计算平均延迟
        api_latencies = self.metrics["latency"]["api"]
        llm_latencies = self.metrics["latency"]["llm"]
        
        avg_api_latency = sum(api_latencies) / len(api_latencies) if api_latencies else 0
        avg_llm_latency = sum(llm_latencies) / len(llm_latencies) if llm_latencies else 0
        
        return {
            "uptime_seconds": uptime,
            "uptime_human": self._format_uptime(uptime),
            "api_calls": self.metrics["api_calls"],
            "llm_calls": self.metrics["llm_calls"],
            "cache": self.metrics["cache"],
            "errors": self.metrics["errors"],
            "performance": {
                "avg_api_latency_seconds": round(avg_api_latency, 4),
                "avg_llm_latency_seconds": round(avg_llm_latency, 4),
                "p95_api_latency": self._calculate_percentile(api_latencies, 95) if api_latencies else 0,
                "p95_llm_latency": self._calculate_percentile(llm_latencies, 95) if llm_latencies else 0
            }
        }
    
    def reset(self):
        """重置指标"""
        self.metrics = {
            "start_time": time.time(),
            "api_calls": {"total": 0, "by_endpoint": {}, "by_status": {}},
            "llm_calls": {"total": 0, "by_provider": {}, "errors": 0},
            "cache": {"hits": 0, "misses": 0, "hit_rate": 0.0},
            "errors": {"total": 0, "by_type": {}},
            "latency": {"api": [], "llm": []}
        }
    
    def _format_uptime(self, seconds: float) -> str:
        """格式化运行时间"""
        days = int(seconds // 86400)
        hours = int((seconds % 86400) // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        
        if days > 0:
            return f"{days}d {hours}h {minutes}m {secs}s"
        elif hours > 0:
            return f"{hours}h {minutes}m {secs}s"
        elif minutes > 0:
            return f"{minutes}m {secs}s"
        else:
            return f"{secs}s"
    
    def _calculate_percentile(self, values: list, percentile: float) -> float:
        """计算百分位数"""
        if not values:
            return 0.0
        
        sorted_values = sorted(values)
        index = (percentile / 100) * (len(sorted_values) - 1)
        
        if index.is_integer():
            return sorted_values[int(index)]
        else:
            lower = sorted_values[int(index)]
            upper = sorted_values[int(index) + 1]
            return lower + (upper - lower) * (index % 1)


# 全局日志记录器和指标收集器
logger = StructuredLogger("venture_agent")
metrics_collector = MetricsCollector()


def error_handler(func: Callable):
    """错误处理装饰器"""
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            # 记录错误
            import traceback
            error_traceback = traceback.format_exc()
            logger.log_error(
                error_type=type(e).__name__,
                error_msg=str(e),
                traceback=error_traceback,
                context={
                    "function": func.__name__,
                    "args": str(args)[:200],
                    "kwargs": str(kwargs)[:200]
                }
            )
            raise
    
    async def async_wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except Exception as e:
            # 记录错误
            import traceback
            error_traceback = traceback.format_exc()
            logger.log_error(
                error_type=type(e).__name__,
                error_msg=str(e),
                traceback=error_traceback,
                context={
                    "function": func.__name__,
                    "args": str(args)[:200],
                    "kwargs": str(kwargs)[:200]
                }
            )
            raise
    
    return async_wrapper if asyncio.iscoroutinefunction(func) else wrapper


class APIError(Exception):
    """API错误基类"""
    def __init__(self, code: int, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


class LLMError(APIError):
    """LLM相关错误"""
    pass


class ValidationError(APIError):
    """验证错误"""
    pass


class ResourceNotFoundError(APIError):
    """资源未找到错误"""
    pass