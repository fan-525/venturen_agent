#!/usr/bin/env python3
"""重启服务器上的服务"""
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

# 带重试的连接
for attempt in range(5):
    try:
        print(f"🔗 连接服务器... (尝试 {attempt+1}/5)")
        client.connect(SERVER_HOST, SERVER_PORT, SERVER_USER, SERVER_PASS,
                       timeout=30, allow_agent=False, look_for_keys=False,
                       banner_timeout=30)
        print("✅ SSH连接成功！")
        break
    except Exception as e:
        print(f"  ❌ 连接失败: {e}")
        if attempt < 4:
            print(f"  等待10秒后重试...")
            time.sleep(10)
        else:
            print("  ❌ 多次重试失败，退出")
            exit(1)

def run(cmd, timeout=30):
    print(f"\n> {cmd[:200]}")
    stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    exit_code = stdout.channel.recv_exit_status()
    out = stdout.read().decode("utf-8", errors="replace").strip()
    err = stderr.read().decode("utf-8", errors="replace").strip()
    if out:
        print(f"  STDOUT:\n    {out[:3000]}")
    if err:
        print(f"  STDERR:\n    {err[:3000]}")
    print(f"  EXIT: {exit_code}")
    return exit_code, out, err

# 1. 杀旧进程
print("\n🛑 停止旧服务...")
run(f"fuser -k {SERVICE_PORT}/tcp 2>/dev/null || true")
time.sleep(2)

# 确认端口已释放
run(f"fuser {SERVICE_PORT}/tcp 2>/dev/null || echo 'port free'")

# 2. 创建启动脚本到服务器上
print("\n📝 创建启动脚本...")
start_script = f"""#!/bin/bash
cd {REMOTE_DIR}
nohup python3 -m uvicorn app.api_enhanced:app \\
  --host 0.0.0.0 --port {SERVICE_PORT} --timeout-keep-alive 600 \\
  > {REMOTE_DIR}/server.log 2>&1 &
echo $!
"""
run(f"cat > {REMOTE_DIR}/start.sh << 'SCRIPT'\n{start_script}SCRIPT")
run(f"chmod +x {REMOTE_DIR}/start.sh")

# 3. 执行启动脚本
print("\n🚀 启动服务...")
# 用 get_transport + exec_command 的方式，不等待nohup完成
transport = client.get_transport()
channel = transport.open_session()
channel.exec_command(f"bash {REMOTE_DIR}/start.sh")
channel.settimeout(5)
try:
    out = channel.recv(4096).decode().strip()
    print(f"  PID: {out}")
except:
    print("  (启动命令已发送)")

time.sleep(2)

# 4. 检查是否启动
print("\n⏳ 等待服务启动...")
for i in range(12):
    time.sleep(5)
    code, out, err = run(
        f"curl -s -o /dev/null -w '%{{http_code}}' http://localhost:{SERVICE_PORT}/health 2>/dev/null || echo 'fail'",
        timeout=10
    )
    print(f"  尝试 {i+1}/12: {out}")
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
        exit(0)

print("\n⚠️ 服务可能未成功启动，查看日志:")
run(f"tail -50 {REMOTE_DIR}/server.log 2>/dev/null")
client.close()