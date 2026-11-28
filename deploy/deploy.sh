#!/usr/bin/env bash
# Kompyuterdan serverga yangilash: oxirgi commit (git archive) + kerak bo'lsa .env, keyin qayta ishga tushirish.
# Ishlatish:  bash deploy/deploy.sh <server-IP> [--env]
#   --env — .env faylini ham yuboradi (birinchi marta yoki token o'zgarganda). .env GitHub'ga tushmaydi.
set -euo pipefail
IP=${1:?Server IP manzilini yozing: bash deploy/deploy.sh 1.2.3.4}
KEY=~/.ssh/oracle_kurs
SSH="ssh -i $KEY -o StrictHostKeyChecking=accept-new ubuntu@$IP"
cd "$(dirname "$0")/.."

echo "==> Kod: $(git log -1 --format='%h %s')"
git archive --format=tar HEAD | $SSH "tar -x -C /opt/kurs/app"

if [ "${2:-}" = "--env" ]; then
  echo "==> .env yuborilmoqda (Windows CRLF va BOM tozalanadi)"
  tr -d '\r' < .env | sed '1s/^\xEF\xBB\xBF//' | grep -vE '^[[:space:]]*(#|$)' | $SSH "cat > /opt/kurs/.env && chmod 600 /opt/kurs/.env"
fi

$SSH "/opt/kurs/venv/bin/pip install -q -r /opt/kurs/app/requirements.txt && sudo systemctl restart kurs-bot && sleep 4 && systemctl is-active kurs-bot && journalctl -u kurs-bot -n 8 --no-pager"
