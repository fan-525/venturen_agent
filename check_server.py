#!/usr/bin/env python3
"""检查服务器状态并手动启动服务"""
import paramiko
import time

SERVER_HOST = "121.14.82.109"
SERVER_PORT = 22
SERVER_USER = "group11"
SERVER_PASS = "Course2026@qwe"
REMOTE_DIR = "/home/inspur/datastore/student_groups/group11/venture_agent_0407_v2"
SERVICE_PORT = 8110

client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
print(f"🔗 连接服务器...")
client.connect(SERVER_HOST, SERVER_PORT, SERVER_USER, SERVER_PASS,
               timeout=15, allow_agent=False, look_for_keys=False)
print("✅ SSH连接成功！")

def run(cmd, timeout=60):
    print(f"\n> {cmd[:200]}")
    stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    exit_code = stdout.channel.recv_exit_status()
    out = stdout.read().decode("utf-8", errors="replace").strip()
    err = stderr.read().decode("utf-8", errors="replace").strip()
    if out:
        print(f"  STDOUT:\n    {out[:2000]}")
    if err:
        print(f"  STDERR:\n    {err[:2000]}")
    print(f"  EXIT CODE: {exit_code}")
    return exit_code, out, err

# 检查旧进程
run(f"fuser {SERVICE_PORT}/tcp 2>/dev/null || echo 'no process on port'")

# 检查文件是否存在
run(f"ls -la {REMOTE_DIR}/app/api_enhanced.py")

# 检查Python版本
run("python3 --version")

# 查看上次日志
run(f"tail -50 {REMOTE_DIR}/server.log 2>/dev/null || echo 'no log file'")

# 尝试手动启动
print("\n🚀 尝试启动服务...")
run(f"fuser -k {SERVICE_PORT}/tcp 2>/dev/null || true")
time.sleep(1)

# 用bash -c包裹nohup命令
start_cmd = (
    f"bash -c 'cd {REMOTE_DIR} && "
    f"nohup python3 -m uvicorn app.api_enhanced:app "
    f"--host 0.0.0.0 --port {SERVICE_PORT} --timeout-keep-alive 600 "
    f"> {REMOTE_DIR}/server.log 2>&1 &'"
)
run(start_cmd, timeout=10)

print("\n⏳ 等待服务启动...")
for i in range(10):
    time.sleep(5)
    code, out, err = run(
        f"curl -s -o /dev/null -w '%{{http_code}}' http://localhost:{SERVICE_PORT}/health 2>/dev/null || echo 'fail'",
        timeout=10
    )
    print(f"  尝试 {i+1}/10: HTTP {out}")
    if "200" in out:
        print(f"\n🎉 服务启动成功！")
        print(f"  🌐 http://{SERVER_HOST}:{SERVICE_PORT}")
        print(f"  📖 http://{SERVER_HOST}:{SERVICE_PORT}/docs")
        print(f"  💊 http://{SERVER_HOST}:{SERVICE_PORT}/health")
        break
else:
    print("\n⚠️ 查看日志:")
    run(f"tail -50 {REMOTE_DIR}/server.log 2>/dev/null")

client.close()