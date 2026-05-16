import os
import subprocess
from dotenv import load_dotenv

load_dotenv()

def start_api():
    """启动FastAPI接口"""
    print("🚀 启动创新创业智能体API（增强覆盖版）...")
    subprocess.run(["python", "-m", "app.api_enhanced"])

if __name__ == "__main__":
    # 统一入口：启动 FastAPI + HTML 工作台
    start_api()
