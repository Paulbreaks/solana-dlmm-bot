FROM python:3.11-alpine

WORKDIR /app

# flock из util-linux + логи и таймзона
RUN apk add --no-cache bash curl tzdata busybox-suid util-linux

COPY requirements.txt .
RUN pip install --upgrade pip && pip install --no-cache-dir -r requirements.txt

COPY . /app
COPY cron/crontab.txt /etc/crontabs/root
COPY cron/entrypoint.sh /entrypoint.sh

RUN chmod +x /entrypoint.sh && mkdir -p /var/log
ENV PYTHONPATH=/app

CMD ["/entrypoint.sh"]
