"""
增强版LLM客户端，支持多模型后端和异步调用。
默认提供商为 DeepSeek，其他提供商按环境变量可选启用。
"""
import asyncio
import json
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, Union
from uuid import uuid4

import aiohttp
import httpx
from dotenv import load_dotenv

load_dotenv()


def _clean_env_value(value: str) -> str:
    text = (value or "").strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        text = text[1:-1].strip()
    return text


def _env_text(name: str, default: str = "") -> str:
    return _clean_env_value(os.getenv(name, default))


def _env_int(name: str, default: int) -> int:
    raw = _env_text(name, str(default))
    try:
        return int(raw)
    except Exception:
        return default


def _resolve_deepseek_key() -> str:
    return _env_text("DEEPSEEK_API_KEY") or _env_text("OPENAI_API_KEY")


class LLMProvider(Enum):
    """支持的LLM提供商"""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    AZURE_OPENAI = "azure_openai"
    DEEPSEEK = "deepseek"
    QWEN = "qwen"


class LLMModelFamily(Enum):
    """模型家族"""
    LLAMA = "llama"
    GPT = "gpt"
    CLAUDE = "claude"
    QWEN = "qwen"
    DEEPSEEK = "deepseek"
    MISTRAL = "mistral"
    GEMINI = "gemini"


@dataclass
class LLMConfig:
    """LLM配置"""
    provider: LLMProvider
    model_name: str
    api_key: str = ""
    base_url: str = ""
    timeout: int = 30
    max_tokens: int = 4096
    temperature: float = 0.2
    top_p: float = 0.9
    frequency_penalty: float = 0.0
    presence_penalty: float = 0.0
    
    # 扩展配置
    extra_config: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.extra_config is None:
            self.extra_config = {}


@dataclass
class LLMResponse:
    """LLM响应"""
    content: str
    model: str
    provider: LLMProvider
    usage: Dict[str, int] = None
    latency: float = 0.0
    error: Optional[str] = None
    raw_response: Any = None
    
    def __post_init__(self):
        if self.usage is None:
            self.usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


@dataclass
class LLMRequest:
    """LLM请求"""
    prompt: str
    system_prompt: str = ""
    messages: List[Dict[str, str]] = None
    config: LLMConfig = None
    request_id: str = ""
    
    def __post_init__(self):
        if self.request_id == "":
            self.request_id = str(uuid4())
        if self.messages is None:
            self.messages = []
        if self.config is None:
            self.config = get_default_config()


class LLMClient(ABC):
    """LLM客户端抽象基类"""
    
    @abstractmethod
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """生成响应"""
        pass
    
    @abstractmethod
    async def generate_json(self, request: LLMRequest) -> Dict[str, Any]:
        """生成JSON响应"""
        pass
    
    @abstractmethod
    def sync_generate(self, request: LLMRequest) -> LLMResponse:
        """同步生成响应"""
        pass


class OpenAIClient(LLMClient):
    """OpenAI客户端"""
    
    def __init__(self, config: LLMConfig):
        self.config = config
        self.base_url = config.base_url or "https://api.openai.com/v1"
        self.api_key = config.api_key or _env_text("OPENAI_API_KEY")
    
    async def generate(self, request: LLMRequest) -> LLMResponse:
        start_time = time.time()
        url = f"{self.base_url.rstrip('/')}/chat/completions"
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        # 构建消息列表
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        
        if request.messages:
            messages.extend(request.messages)
        
        # 添加用户提示
        messages.append({"role": "user", "content": request.prompt})
        
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "temperature": self.config.temperature,
            "top_p": self.config.top_p,
            "max_tokens": self.config.max_tokens,
            "frequency_penalty": self.config.frequency_penalty,
            "presence_penalty": self.config.presence_penalty
        }
        
        try:
            async with aiohttp.ClientSession(headers=headers) as session:
                async with session.post(url, json=payload, timeout=self.config.timeout) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        return LLMResponse(
                            content="",
                            model=self.config.model_name,
                            provider=LLMProvider.OPENAI,
                            error=f"HTTP {response.status}: {error_text[:200]}",
                            latency=time.time() - start_time
                        )
                    
                    data = await response.json()
                    content = data["choices"][0]["message"]["content"]
                    usage = data.get("usage", {})
                    
                    return LLMResponse(
                        content=content,
                        model=self.config.model_name,
                        provider=LLMProvider.OPENAI,
                        usage={
                            "prompt_tokens": usage.get("prompt_tokens", 0),
                            "completion_tokens": usage.get("completion_tokens", 0),
                            "total_tokens": usage.get("total_tokens", 0)
                        },
                        latency=time.time() - start_time,
                        raw_response=data
                    )
        except Exception as e:
            return LLMResponse(
                content="",
                model=self.config.model_name,
                provider=LLMProvider.OPENAI,
                error=str(e),
                latency=time.time() - start_time
            )


class DeepSeekClient(OpenAIClient):
    """DeepSeek客户端"""
    
    def __init__(self, config: LLMConfig):
        super().__init__(config)
        self.provider = LLMProvider.DEEPSEEK
        self.api_key = config.api_key or _resolve_deepseek_key()
        self.base_url = config.base_url or "https://api.deepseek.com"

    def _refresh_runtime_config(self):
        runtime_key = _resolve_deepseek_key()
        if runtime_key:
            self.api_key = runtime_key
            self.config.api_key = runtime_key
        runtime_base = _env_text("DEEPSEEK_BASE_URL")
        if runtime_base:
            self.base_url = runtime_base
            self.config.base_url = runtime_base
        runtime_model = _env_text("DEEPSEEK_MODEL")
        if runtime_model:
            self.config.model_name = runtime_model
        self.config.timeout = _env_int("DEEPSEEK_TIMEOUT", self.config.timeout or 30)
    
    async def generate(self, request: LLMRequest) -> LLMResponse:
        self._refresh_runtime_config()
        if not self.api_key or self.api_key == "your_deepseek_api_key":
            return LLMResponse(
                content="",
                model=self.config.model_name,
                provider=LLMProvider.DEEPSEEK,
                error="DEEPSEEK_API_KEY未配置"
            )
        response = await super().generate(request)
        response.provider = LLMProvider.DEEPSEEK
        return response
    
    async def generate_json(self, request: LLMRequest) -> Dict[str, Any]:
        # 设置response_format为json_object
        original_config = self.config
        json_config = LLMConfig(
            provider=original_config.provider,
            model_name=original_config.model_name,
            api_key=original_config.api_key,
            base_url=original_config.base_url,
            timeout=original_config.timeout,
            max_tokens=original_config.max_tokens,
            temperature=original_config.temperature,
            top_p=original_config.top_p,
            frequency_penalty=original_config.frequency_penalty,
            presence_penalty=original_config.presence_penalty,
            extra_config={"response_format": {"type": "json_object"}}
        )
        
        json_request = LLMRequest(
            prompt=request.prompt,
            system_prompt=request.system_prompt + "\n请以JSON格式返回响应。",
            messages=request.messages,
            config=json_config,
            request_id=request.request_id
        )
        
        response = await self.generate(json_request)
        if response.error:
            return {"error": response.error}
        
        try:
            return json.loads(response.content)
        except json.JSONDecodeError:
            # 尝试提取JSON
            content = response.content
            start = content.find("{")
            end = content.rfind("}")
            if start >= 0 and end > start:
                try:
                    return json.loads(content[start:end + 1])
                except json.JSONDecodeError:
                    pass
            return {"error": "Failed to parse JSON response", "raw_content": content[:500]}
    
    def sync_generate(self, request: LLMRequest) -> LLMResponse:
        self._refresh_runtime_config()
        if not self.api_key or self.api_key == "your_deepseek_api_key":
            return LLMResponse(
                content="",
                model=self.config.model_name,
                provider=LLMProvider.DEEPSEEK,
                error="DEEPSEEK_API_KEY未配置"
            )
        start_time = time.time()
        url = f"{self.base_url.rstrip('/')}/chat/completions"
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        
        if request.messages:
            messages.extend(request.messages)
        
        messages.append({"role": "user", "content": request.prompt})
        
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "temperature": self.config.temperature,
            "top_p": self.config.top_p,
            "max_tokens": self.config.max_tokens,
            "frequency_penalty": self.config.frequency_penalty,
            "presence_penalty": self.config.presence_penalty
        }
        
        try:
            with httpx.Client(headers=headers, timeout=self.config.timeout) as client:
                response = client.post(url, json=payload)
                if response.status_code != 200:
                    return LLMResponse(
                        content="",
                        model=self.config.model_name,
                        provider=LLMProvider.DEEPSEEK,
                        error=f"HTTP {response.status_code}: {response.text[:200]}",
                        latency=time.time() - start_time
                    )
                
                data = response.json()
                content = data["choices"][0]["message"]["content"]
                usage = data.get("usage", {})
                
                return LLMResponse(
                    content=content,
                    model=self.config.model_name,
                    provider=LLMProvider.DEEPSEEK,
                    usage={
                        "prompt_tokens": usage.get("prompt_tokens", 0),
                        "completion_tokens": usage.get("completion_tokens", 0),
                        "total_tokens": usage.get("total_tokens", 0)
                    },
                    latency=time.time() - start_time,
                    raw_response=data
                )
        except Exception as e:
            return LLMResponse(
                content="",
                model=self.config.model_name,
                provider=LLMProvider.DEEPSEEK,
                error=str(e),
                latency=time.time() - start_time
            )


class AnthropicClient(LLMClient):
    """Anthropic Claude客户端"""
    
    def __init__(self, config: LLMConfig):
        self.config = config
        self.base_url = config.base_url or "https://api.anthropic.com/v1"
        self.api_key = config.api_key or os.getenv("ANTHROPIC_API_KEY", "")
        self.version = "2023-06-01"
    
    async def generate(self, request: LLMRequest) -> LLMResponse:
        start_time = time.time()
        url = f"{self.base_url.rstrip('/')}/messages"
        
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": self.version,
            "Content-Type": "application/json"
        }
        
        # 构建消息
        messages = []
        if request.messages:
            # 转换消息格式
            for msg in request.messages:
                role = "user" if msg.get("role") in ["user", "human"] else "assistant"
                messages.append({"role": role, "content": msg.get("content", "")})
        else:
            messages.append({"role": "user", "content": request.prompt})
        
        system_prompt = request.system_prompt or ""
        
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "system": system_prompt,
            "max_tokens": self.config.max_tokens,
            "temperature": self.config.temperature,
            "top_p": self.config.top_p
        }
        
        try:
            async with aiohttp.ClientSession(headers=headers) as session:
                async with session.post(url, json=payload, timeout=self.config.timeout) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        return LLMResponse(
                            content="",
                            model=self.config.model_name,
                            provider=LLMProvider.ANTHROPIC,
                            error=f"HTTP {response.status}: {error_text[:200]}",
                            latency=time.time() - start_time
                        )
                    
                    data = await response.json()
                    content = data.get("content", [{}])[0].get("text", "")
                    
                    # 估算token使用
                    input_tokens = data.get("usage", {}).get("input_tokens", 0)
                    output_tokens = data.get("usage", {}).get("output_tokens", 0)
                    
                    return LLMResponse(
                        content=content,
                        model=self.config.model_name,
                        provider=LLMProvider.ANTHROPIC,
                        usage={
                            "prompt_tokens": input_tokens,
                            "completion_tokens": output_tokens,
                            "total_tokens": input_tokens + output_tokens
                        },
                        latency=time.time() - start_time,
                        raw_response=data
                    )
        except Exception as e:
            return LLMResponse(
                content="",
                model=self.config.model_name,
                provider=LLMProvider.ANTHROPIC,
                error=str(e),
                latency=time.time() - start_time
            )
    
    async def generate_json(self, request: LLMRequest) -> Dict[str, Any]:
        # Claude没有内置JSON模式，在提示词中添加要求
        json_request = LLMRequest(
            prompt=request.prompt + "\n\n请以JSON格式返回响应。",
            system_prompt=request.system_prompt,
            messages=request.messages,
            config=request.config,
            request_id=request.request_id
        )
        
        response = await self.generate(json_request)
        if response.error:
            return {"error": response.error}
        
        try:
            return json.loads(response.content)
        except json.JSONDecodeError:
            # 尝试提取JSON
            content = response.content
            start = content.find("{")
            end = content.rstrip().rfind("}")
            if start >= 0 and end > start:
                try:
                    return json.loads(content[start:end + 1])
                except json.JSONDecodeError:
                    pass
            return {"error": "Failed to parse JSON response", "raw_content": content[:500]}
    
    def sync_generate(self, request: LLMRequest) -> LLMResponse:
        start_time = time.time()
        url = f"{self.base_url.rstrip('/')}/messages"
        
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": self.version,
            "Content-Type": "application/json"
        }
        
        messages = []
        if request.messages:
            for msg in request.messages:
                role = "user" if msg.get("role") in ["user", "human"] else "assistant"
                messages.append({"role": role, "content": msg.get("content", "")})
        else:
            messages.append({"role": "user", "content": request.prompt})
        
        system_prompt = request.system_prompt or ""
        
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "system": system_prompt,
            "max_tokens": self.config.max_tokens,
            "temperature": self.config.temperature,
            "top_p": self.config.top_p
        }
        
        try:
            with httpx.Client(headers=headers, timeout=self.config.timeout) as client:
                response = client.post(url, json=payload)
                if response.status_code != 200:
                    return LLMResponse(
                        content="",
                        model=self.config.model_name,
                        provider=LLMProvider.ANTHROPIC,
                        error=f"HTTP {response.status_code}: {response.text[:200]}",
                        latency=time.time() - start_time
                    )
                
                data = response.json()
                content = data.get("content", [{}])[0].get("text", "")
                
                input_tokens = data.get("usage", {}).get("input_tokens", 0)
                output_tokens = data.get("usage", {}).get("output_tokens", 0)
                
                return LLMResponse(
                    content=content,
                    model=self.config.model_name,
                    provider=LLMProvider.ANTHROPIC,
                    usage={
                        "prompt_tokens": input_tokens,
                        "completion_tokens": output_tokens,
                        "total_tokens": input_tokens + output_tokens
                    },
                    latency=time.time() - start_time,
                    raw_response=data
                )
        except Exception as e:
            return LLMResponse(
                content="",
                model=self.config.model_name,
                provider=LLMProvider.ANTHROPIC,
                error=str(e),
                latency=time.time() - start_time
            )


class LLMManager:
    """LLM管理器，支持多模型和智能路由"""
    
    _instance = None
    _clients: Dict[str, LLMClient] = {}
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._initialized = True
        self._load_configs()
    
    def _load_configs(self):
        """从环境变量加载配置"""
        # 默认DeepSeek配置（强制统一LLM入口）
        deepseek_config = LLMConfig(
            provider=LLMProvider.DEEPSEEK,
            model_name=_env_text("DEEPSEEK_MODEL", "deepseek-chat"),
            api_key=_resolve_deepseek_key(),
            base_url=_env_text("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            timeout=_env_int("DEEPSEEK_TIMEOUT", 30),
            temperature=0.2
        )
        deepseek_client = DeepSeekClient(deepseek_config)
        self._clients["default"] = deepseek_client
        self._clients["deepseek"] = deepseek_client
        
        # OpenAI配置（如果设置了API_KEY）
        openai_key = _env_text("OPENAI_API_KEY")
        if openai_key:
            openai_config = LLMConfig(
                provider=LLMProvider.OPENAI,
                model_name=_env_text("OPENAI_MODEL", "gpt-3.5-turbo"),
                api_key=openai_key,
                base_url=_env_text("OPENAI_BASE_URL", "https://api.openai.com/v1"),
                timeout=_env_int("OPENAI_TIMEOUT", 30),
                temperature=0.2
            )
            self._clients["openai"] = OpenAIClient(openai_config)
        
        # Anthropic配置
        anthropic_key = _env_text("ANTHROPIC_API_KEY")
        if anthropic_key:
            anthropic_config = LLMConfig(
                provider=LLMProvider.ANTHROPIC,
                model_name=_env_text("ANTHROPIC_MODEL", "claude-3-haiku-20240307"),
                api_key=anthropic_key,
                base_url=_env_text("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1"),
                timeout=_env_int("ANTHROPIC_TIMEOUT", 30),
                temperature=0.2
            )
            self._clients["anthropic"] = AnthropicClient(anthropic_config)
            
        # DeepSeek default 已在上方注入，这里不重复创建。
    
    def get_client(self, provider: str = "default") -> Optional[LLMClient]:
        """获取指定提供商的客户端"""
        return self._clients.get(provider)
    
    def add_client(self, name: str, client: LLMClient):
        """添加自定义客户端"""
        self._clients[name] = client
    
    async def generate(
        self,
        prompt: str,
        provider: str = "default",
        system_prompt: str = "",
        **kwargs
    ) -> LLMResponse:
        """异步生成响应"""
        client = self.get_client(provider)
        if not client:
            return LLMResponse(
                content="",
                model="",
                provider=LLMProvider.DEEPSEEK,
                error=f"Provider {provider} not found"
            )
        
        # 构建配置
        config = kwargs.get("config")
        if not config:
            # 使用客户端默认配置
            config = client.config
        
        request = LLMRequest(
            prompt=prompt,
            system_prompt=system_prompt,
            config=config
        )
        
        return await client.generate(request)
    
    async def generate_json(
        self,
        prompt: str,
        provider: str = "default",
        system_prompt: str = "",
        **kwargs
    ) -> Dict[str, Any]:
        """异步生成JSON响应"""
        client = self.get_client(provider)
        if not client:
            return {"error": f"Provider {provider} not found"}
        
        config = kwargs.get("config")
        if not config:
            config = client.config
        
        request = LLMRequest(
            prompt=prompt,
            system_prompt=system_prompt,
            config=config
        )
        
        return await client.generate_json(request)
    
    def sync_generate(
        self,
        prompt: str,
        provider: str = "default",
        system_prompt: str = "",
        **kwargs
    ) -> LLMResponse:
        """同步生成响应"""
        client = self.get_client(provider)
        if not client:
            return LLMResponse(
                content="",
                model="",
                provider=LLMProvider.DEEPSEEK,
                error=f"Provider {provider} not found"
            )
        
        config = kwargs.get("config")
        if not config:
            config = client.config
        
        request = LLMRequest(
            prompt=prompt,
            system_prompt=system_prompt,
            config=config
        )
        
        return client.sync_generate(request)


# 全局LLM管理器实例
llm_manager = LLMManager()


def get_default_config() -> LLMConfig:
    """获取默认配置"""
    return LLMConfig(
        provider=LLMProvider.DEEPSEEK,
        model_name=_env_text("DEEPSEEK_MODEL", "deepseek-chat"),
        api_key=_resolve_deepseek_key(),
        base_url=_env_text("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        timeout=_env_int("DEEPSEEK_TIMEOUT", 30),
        temperature=0.2
    )


# 兼容旧接口
async def llm_generate(prompt: str, model: str = "", timeout: int = 30) -> Tuple[Optional[str], str]:
    """兼容旧接口的异步生成"""
    try:
        response = await llm_manager.generate(
            prompt=prompt,
            provider="default",
            system_prompt=""
        )
        if response.error:
            return None, response.error
        return response.content, ""
    except Exception as e:
        return None, str(e)


async def llm_generate_json(prompt: str, model: str = "", timeout: int = 30) -> Tuple[Optional[Dict[str, Any]], str]:
    """兼容旧接口的异步JSON生成"""
    try:
        result = await llm_manager.generate_json(
            prompt=prompt,
            provider="default",
            system_prompt="请以JSON格式返回响应。"
        )
        if "error" in result:
            return None, result["error"]
        return result, ""
    except Exception as e:
        return None, str(e)
