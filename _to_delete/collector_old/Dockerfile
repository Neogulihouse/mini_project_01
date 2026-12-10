FROM python:3.14.0-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Seoul

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py .

# 쿠버네티스 CronJob에서 명령을 지정한다: ["python", "main.py", "tick"] 또는 "daily"
ENTRYPOINT ["python", "main.py"]
CMD ["tick"]
