FROM python:3.12-slim

WORKDIR /app

# 平台会注入 PORT，这里给个默认值方便本地调试
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=3000 \
    CLUB_DATA_DIR=/app/data

# 程序只用标准库，不需要 pip install
COPY . /app

RUN mkdir -p /app/data

EXPOSE 3000

CMD ["python", "server.py"]