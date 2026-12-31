#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
docker compose version
docker info >/dev/null
if docker info --format '{{json .SecurityOptions}}' | grep -q 'rootless'; then
  echo "Для rootless Docker см. README.md, раздел про rootless."
  exit 1
fi
uid=$(id -u)
gid=$(id -g)
if [ "$uid" -eq 0 ]; then uid=10001; gid=10001; fi
mkdir -p data private
chmod 700 private
if [ "$(id -u)" -eq 0 ]; then chown "$uid:$gid" data; fi
if [ "$(stat -c '%u' data)" != "$uid" ]; then
  echo "Владелец data изменился. Запусти установку тем же пользователем, что и в первый раз."
  exit 1
fi
chmod 700 data
chmod 644 course.json
printf 'APP_UID=%s\nAPP_GID=%s\n' "$uid" "$gid" > .env
if [ ! -s private/token ] || [ "${1:-}" = "--new-token" ]; then
  read -rsp 'Вставь токен BotFather и нажми Enter (ввод скрыт): ' token
  printf '\n'
  if [[ ! "$token" =~ ^[0-9]+:[A-Za-z0-9_-]{20,}$ ]]; then echo 'Не похож на токен Telegram.'; exit 1; fi
  printf '%s' "$token" > private/token.new
  mv -f private/token.new private/token
  unset token
fi
chmod 400 private/token
if [ "$(id -u)" -eq 0 ]; then chown "$uid:$gid" private/token; fi
docker compose up -d --build --force-recreate
for _ in {1..20}; do
  if docker compose logs --tail 20 bot 2>&1 | grep -q 'Готов к работе'; then
    docker compose exec -T bot node admin.mjs pair
    exit 0
  fi
  sleep 1
done
docker compose logs --tail 10 bot
echo 'Проверь доступ к Telegram и токен. Для повторной привязки выполни docker compose exec bot node admin.mjs pair'
exit 1
