#!/usr/bin/env python3
"""一键部署脚本 v2 - 将项目部署到远程服务器"""
import io
import os
import sys
import tarfile
import time
from pathlib import Path

import paramiko

# ===== 配置 =====
SERVER_HOST = "121.14.82.109"
SERVER_PORT = 22
SERVER_USER = "group11"
SERVER_PASS = "Course2026@qwe"
REMOTE_DIR = "/home/inspur/datastore/student_groups/group11/venture_agent_0407_v2"
OLD_DIR = "/home/inspur/datastore/student_groups/group11/venture_agent_0407_v1"
SERVICE_PORT = 8110
LOCAL_DIR = Path(__file__).resolve().parent

EXCLUDE_DIRS = {".venv", "__pycache__", ".git", ".env", "node_modules", ".streamlit", ".cache", ".local", ".docker", "snap"}
EXCLUDE_FILES = {"deploy.py", "check_server.py", "check_status.py", "fix_and_start.py",
    "test_hypergraph_visualization.png", "test_hypergraph_visualization.py",
    "tmp_fix_rendering.py", "tmp_student_workbench_check.js",
    "api_stderr.log", "api_stdout.log", "app.log", "d"}
EXCLUDE_EXTENSIONS = {".pyc", ".pyo"}
EXCLUDE_PATH_PARTS = {"data/evidence", "data/backup", "data/report"}


def should_exclude(rel_path: str) -> bool:
    parts = rel_path.replace("\\", "/").split("/")
    filename = parts[-1]
    for part in parts[:-1]:
        if part in EXCLUDE_DIRS:
            return True
    if filename in EXCLUDE_FILES:
        return True
    for ext in EXCLUDE_EXTENSIONS:
        if filename.endswith(ext):
            return True
    full_path = "/".join(parts)
    for exc in EXCLUDE_PATH_PARTS:
        if exc in full_path:
            return True
    return False


def create_ssh_client():
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    print(f"🔗 连接服务器 {SERVER_USER}@{SERVER_HOST} ...")
    client.connect(SERVER_HOST, SERVER_PORT, SERVER_USER, SERVER_PASS,
                   timeout=15, allow_agent=False, look_for_keys=False)
    print("✅ SSH连接成功！")
    return client


def run(client, cmd, timeout=300, verbose=True):
    if verbose:
        print(f"  > {cmd[:120]}...")
    stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    exit_code = stdout.channel.recv_exit_status()
    out = stdout.read().decode("utf-8", errors="replace").strip()
    err = stderr.read().decode("utf-8", errors="replace").strip()
    if out and verbose:
        for line in out.split("\n"):
            print(f"    {line}")
    if err and exit_code != 0 and verbose:
        for line in err.split("\n"):
            print(f"    [stderr] {line}")
    return exit_code, out, err


def main():
    print("=" * 60)
    print("  🚀 创新创业智能体 v2 - 一键部署")
    print(f"  目标: {SERVER_USER}@{SERVER_HOST}")
    print(f"  远程目录: {REMOTE_DIR}")
    print(f"  端口: {SERVICE_PORT}")
    print("=" * 60)

    client = create_ssh_client()

    try:
        # ===== 步骤 1: 停旧服务 =====
        print("\n🛑 步骤 1/5: 停止旧服务...")
        run(client, f"fuser -k {SERVICE_PORT}/tcp 2>/dev/null || true", verbose=False)
        time.sleep(2)

        # ===== 步骤 2: 创建目录 =====
        print("\n📁 步骤 2/5: 准备远程目录...")
        run(client, f"mkdir -p {REMOTE_DIR}", verbose=False)
        print(f"  ✅ {REMOTE_DIR}")

        # ===== 步骤 3: 打包上传 =====
        print("\n📤 步骤 3/5: 打包上传项目...")
        tar_buffer = io.BytesIO()
        file_count = 0

        with tarfile.open(fileobj=tar_buffer, mode='w:gz') as tar:
            for root, dirs, files in os.walk(LOCAL_DIR):
                dirs[:] = [d for d in dirs if not should_exclude(
                    os.path.relpath(os.path.join(root, d), LOCAL_DIR))]
                for f in files:
                    local_path = os.path.join(root, f)
                    rel_path = os.path.relpath(local_path, LOCAL_DIR)
                    if should_exclude(rel_path):
                        continue
                    try:
                        tar.add(local_path, arcname=rel_path)
                        file_count += 1
                    except (OSError, PermissionError):
                        pass

        tar_size = tar_buffer.tell()
        tar_buffer.seek(0)
        print(f"  {file_count} 个文件, {tar_size/1024/1024:.1f} MB")

        sftp = client.open_sftp()
        last_mb = [0]
        def progress(transferred, total):
            mb = transferred / 1024 / 1024
            if mb - last_mb[0] > 5 or transferred == total:
                last_mb[0] = mb
                print(f"    上传: {mb:.1f} / {tar_size/1024/1024:.1f} MB")
        sftp.putfo(tar_buffer, f"{REMOTE_DIR}/project.tar.gz", callback=progress)
        sftp.close()
        print("  ✅ 上传完成")

        # 解压
        print("  解压中...")
        run(client, f"cd {REMOTE_DIR} && tar -xzf project.tar.gz && rm project.tar.gz")
        print("  ✅ 解压完成")

        # ===== 步骤 4: 配置环境 + 安装依赖 =====
        print("\n📦 步骤 4/5: 配置环境 & 安装依赖...")

        # 复制旧 .env
        _, out, _ = run(client, f"test -f {OLD_DIR}/.env && echo 'yes' || echo 'no'", verbose=False)
        if "yes" in out:
            run(client, f"cp {OLD_DIR}/.env {REMOTE_DIR}/.env", verbose=False)
            print("  ✅ .env 从旧项目复制")
        else:
            run(client, f"test -f {REMOTE_DIR}/.env || cp {REMOTE_DIR}/.env.example {REMOTE_DIR}/.env", verbose=False)
            print("  ✅ .env 已创建")

        # 确保 API_HOST=0.0.0.0
        run(client, f"cd {REMOTE_DIR} && sed -i 's/^API_HOST=.*/API_HOST=0.0.0.0/' .env", verbose=False)

        # 修复 requirements.txt 中的 Windows 本地路径
        run(client, f"sed -i 's|^packaging @ file:///.*|packaging|' {REMOTE_DIR}/requirements.txt", verbose=False)
        print("  ✅ requirements.txt 已修复")

        # 安装依赖
        print("  安装依赖中（可能需要几分钟）...")
        cmd = (f"cd {REMOTE_DIR} && pip3 install --user -r requirements.txt "
               f"-i https://pypi.tuna.tsinghua.edu.cn/simple --timeout 120 2>&1 | tail -10")
        code, out, err = run(client, cmd, timeout=1800)
        if code == 0:
            print("  ✅ 依赖安装完成")
        else:
            print("  ⚠️ 部分依赖可能有问题，继续尝试...")

        # ===== 步骤 5: 启动服务 =====
        print("\n🚀 步骤 5/5: 启动服务...")
        run(client, f"fuser -k {SERVICE_PORT}/tcp 2>/dev/null || true", verbose=False)
        time.sleep(1)

        start_cmd = (f"cd {REMOTE_DIR} && nohup python3 -m uvicorn app.api_enhanced:app "
                     f"--host 0.0.0.0 --port {SERVICE_PORT} --timeout-keep-alive 600 "
                     f"> {REMOTE_DIR}/server.log 2>&1 &")
        run(client, start_cmd, verbose=False)

        print("  等待服务启动...")
        for i in range(8):
            time.sleep(5)
            _, out, _ = run(client,
                f"curl -s -o /dev/null -w '%{{http_code}}' http://localhost:{SERVICE_PORT}/health 2>/dev/null || echo 'fail'",
                verbose=False)
            print(f"  尝试 {i+1}/8: HTTP {out}")
            if "200" in out:
                print(f"\n{'🎉'*20}")
                print(f"  ✅ 服务启动成功！")
                print(f"  🌐 http://{SERVER_HOST}:{SERVICE_PORT}")
                print(f"  📖 http://{SERVER_HOST}:{SERVICE_PORT}/docs")
                print(f"  💊 http://{SERVER_HOST}:{SERVICE_PORT}/health")
                print(f"  🎓 http://{SERVER_HOST}:{SERVICE_PORT}/student-workbench")
                print(f"  👨‍🏫 http://{SERVER_HOST}:{SERVICE_PORT}/teacher-workbench")
                print(f"{'🎉'*20}")
                client.close()
                return

        print("\n  ⚠️ 服务可能未启动，查看日志:")
        run(client, f"tail -30 {REMOTE_DIR}/server.log")

    except Exception as e:
        print(f"\n❌ 出错: {e}")
    finally:
        client.close()
        print("\nSSH连接已关闭。")


if __name__ == "__main__":
    main()
