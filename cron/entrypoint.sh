#!/bin/sh
set -e

export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
export PYTHONPATH="/app"

mkdir -p /var/log
touch /var/log/cron.log
# утилита ts может отсутствовать, ставим через busybox-extras при необходимости
if ! command -v ts >/dev/null 2>&1; then
    apk add --no-cache moreutils >/dev/null 2>&1 || true
fi

# тихий crond; логи задач — в /var/log/cron.log
exec crond -f -l 0 -L /dev/null