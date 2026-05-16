# 匹配你的本地 Python 3.10.19
FROM python:3.10-slim

# 设置容器工作目录
WORKDIR /app

# 复制依赖并安装
COPY requirements.txt .
RUN pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 复制所有项目代码
COPY . .

# 你的专属启动命令：python -m app.api_enhanced
CMD ["python", "-m", "app.api_enhanced"]