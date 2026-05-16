"""
启动增强版创新创业智能体
支持多模型LLM、异步处理、缓存优化
"""
import os
import sys
from dotenv import load_dotenv
from app.port_config import get_api_base_url, get_api_port

load_dotenv()

def main():
    """主函数"""
    print("=" * 60)
    print("创新创业智能体 (增强版)")
    print("=" * 60)
    print("版本: 3.1 - 支持多模型LLM、异步处理、缓存优化")
    print()
    
    # 检查环境变量
    print("检查系统配置...")
    
    llm_provider = os.getenv("LLM_PROVIDER", "deepseek")
    print(f"LLM提供商: {llm_provider}")
    
    if llm_provider == "openai":
        openai_key = os.getenv("OPENAI_API_KEY")
        if openai_key:
            print("✅ OpenAI API密钥已配置")
        else:
            print("⚠️  警告: OPENAI_API_KEY未设置")
    elif llm_provider == "anthropic":
        anthropic_key = os.getenv("ANTHROPIC_API_KEY")
        if anthropic_key:
            print("✅ Anthropic API密钥已配置")
        else:
            print("⚠️  警告: ANTHROPIC_API_KEY未设置")
    elif llm_provider == "deepseek":
        deepseek_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
        print(f"✅ DeepSeek地址: {deepseek_url}")
    else:
        print(f"✅ 使用{llm_provider}作为LLM提供商")
    
    # 检查缓存配置
    cache_enabled = os.getenv("CACHE_ENABLED", "true").lower() == "true"
    print(f"缓存启用: {cache_enabled}")
    
    # 检查监控配置
    enable_metrics = os.getenv("ENABLE_METRICS", "true").lower() == "true"
    print(f"指标监控: {enable_metrics}")
    
    print()
    print("启动选项:")
    print("1. 启动增强版API服务器")
    print("2. 启动增强版Web界面")
    print("3. 运行功能测试")
    print("4. 查看系统状态")
    print("5. 退出")
    
    choice = input("\n请选择 (1-5): ").strip()
    
    if choice == "1":
        start_api_server()
    elif choice == "2":
        start_web_interface()
    elif choice == "3":
        run_tests()
    elif choice == "4":
        show_system_status()
    elif choice == "5":
        print("再见!")
        sys.exit(0)
    else:
        print("无效选择")
        main()


def start_api_server():
    """启动增强版API服务器"""
    print("\n启动增强版API服务器...")
    
    # 导入增强版API
    try:
        import uvicorn
        from app.api_enhanced import app
        
        host = os.getenv("API_HOST", "0.0.0.0")
        port = get_api_port(strict=True)
        base_url = get_api_base_url(strict=True)
        
        print(f"服务器地址: http://{host}:{port}")
        print(f"接口文档: {base_url}/docs")
        print(f"健康检查: {base_url}/health")
        print("\n按 Ctrl+C 停止服务器")
        
        uvicorn.run(
            "app.api_enhanced:app",
            host=host,
            port=port,
            reload=True,
            log_level="info"
        )
    except ImportError as e:
        print(f"导入错误: {e}")
        print("请确保已安装增强依赖:")
        print("pip install -r requirements.txt")
        input("\n按回车键返回主菜单...")
        main()
    except Exception as e:
        print(f"启动失败: {e}")
        input("\n按回车键返回主菜单...")
        main()


def start_web_interface():
    """打开新版Web工作台页面"""
    print("\n打开新版学生端Web工作台...")
    port = get_api_port(strict=True)
    url = f"{get_api_base_url(strict=True)}/student-workbench"
    print(f"页面地址: {url}")
    print("请先确保API服务器已启动（选项1）。")
    try:
        import webbrowser
        webbrowser.open(url)
        print("已尝试在默认浏览器打开页面。")
    except Exception as e:
        print(f"浏览器打开失败: {e}")
    input("\n按回车键返回主菜单...")
    main()


def run_tests():
    """运行功能测试"""
    print("\n运行功能测试...")
    
    try:
        # 导入测试模块
        from common.llm_client import llm_manager
        from common.cache import memory_cache
        from common.monitoring import logger, metrics_collector
        
        print("1. 测试LLM管理器...")
        providers = list(llm_manager._clients.keys())
        print(f"   可用提供商: {providers}")
        
        if "default" in providers:
            print("   测试默认LLM连接...")
            try:
                import asyncio
                
                async def test_llm():
                    response = await llm_manager.generate(
                        prompt="Hello, test connection.",
                        provider="default",
                        system_prompt="Test"
                    )
                    return response
                
                response = asyncio.run(test_llm())
                if response.error:
                    print(f"   ❌ 连接失败: {response.error}")
                else:
                    print(f"   ✅ 连接成功 (模型: {response.model}, 延迟: {response.latency:.2f}s)")
            except Exception as e:
                print(f"   ❌ 测试失败: {e}")
        else:
            print("   ⚠️  未配置默认LLM提供商")
        
        print("\n2. 测试缓存系统...")
        cache_stats = memory_cache.stats()
        print(f"   缓存项: {cache_stats['total_items']}")
        print(f"   命中率: {cache_stats['hit_rate']:.2%}")
        
        # 测试缓存
        memory_cache.set("test_key", "test_value", ttl=10)
        value, hit = memory_cache.get("test_key")
        if hit and value == "test_value":
            print("   ✅ 缓存功能正常")
        else:
            print("   ❌ 缓存功能异常")
        
        print("\n3. 测试监控系统...")
        logger.info("测试日志消息", test_field="test_value")
        print("   ✅ 日志系统正常")
        
        metrics = metrics_collector.get_metrics()
        print(f"   运行时间: {metrics['uptime_human']}")
        print(f"   API调用数: {metrics['api_calls']['total']}")
        
        print("\n✅ 所有测试完成")
        
    except ImportError as e:
        print(f"导入错误: {e}")
        print("请确保已安装增强依赖")
    except Exception as e:
        print(f"测试失败: {e}")
    
    input("\n按回车键返回主菜单...")
    main()


def show_system_status():
    """显示系统状态"""
    print("\n系统状态:")
    
    try:
        from common.cache import memory_cache
        from common.monitoring import metrics_collector
        
        cache_stats = memory_cache.stats()
        print("缓存:")
        print(f"  项目数: {cache_stats['total_items']}")
        print(f"  命中率: {cache_stats['hit_rate']:.2%}")
        print(f"  命中数: {cache_stats['hits']}")
        print(f"  未命中数: {cache_stats['misses']}")
        
        metrics = metrics_collector.get_metrics()
        print("\n指标:")
        print(f"  运行时间: {metrics['uptime_human']}")
        print(f"  API调用总数: {metrics['api_calls']['total']}")
        print(f"  LLM调用总数: {metrics['llm_calls']['total']}")
        print(f"  错误总数: {metrics['errors']['total']}")
        
        print("\n性能:")
        print(f"  平均API延迟: {metrics['performance']['avg_api_latency_seconds']:.3f}s")
        print(f"  平均LLM延迟: {metrics['performance']['avg_llm_latency_seconds']:.3f}s")
        
    except Exception as e:
        print(f"获取状态失败: {e}")
    
    input("\n按回车键返回主菜单...")
    main()


if __name__ == "__main__":
    main()
