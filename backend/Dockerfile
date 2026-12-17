FROM python:3.12-slim

WORKDIR /app

# 国内 pypi 镜像源
ENV PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/ \
    PIP_TRUSTED_HOST=mirrors.aliyun.com

# 先只拷依赖清单：装依赖这一层能被缓存，改代码不用重装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# 启动前先跑迁移（首次建表）；-h 0.0.0.0 让容器外能访问
CMD ["sh", "-c", "alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port 8000"]
