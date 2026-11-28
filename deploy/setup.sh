#!/usr/bin/env bash
# Oracle Cloud (Ubuntu 22.04/24.04) serverni bir marta tayyorlash: Python, Caddy (HTTPS), systemd, firewall, swap, kunlik zaxira.
# Ishlatish (serverda):  sudo bash /tmp/setup.sh
set -euo pipefail

ROOT=/opt/kurs
USER_=ubuntu
IP=$(curl -s4 https://ifconfig.me || curl -s4 https://api.ipify.org)
DOMAIN="${IP//./-}.sslip.io"
echo "==> Server IP: $IP  ·  Manzil: https://$DOMAIN"

echo "==> Paketlar"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y python3-venv python3-pip sqlite3 curl iptables-persistent debian-keyring debian-archive-keyring apt-transport-https gnupg
if ! command -v caddy >/dev/null; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -y && apt-get install -y caddy
fi

echo "==> Swap (2 GB) — kichik serverda xotira yetmay qolmasin"
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q /swapfile /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "==> Firewall: 80 va 443 portlar ochiladi (Oracle Ubuntu'da ular standart yopiq)"
for p in 80 443; do
  iptables -C INPUT -p tcp --dport $p -j ACCEPT 2>/dev/null || iptables -I INPUT 5 -p tcp --dport $p -j ACCEPT
done
netfilter-persistent save

echo "==> Papkalar"
mkdir -p $ROOT/app $ROOT/data/backups
chown -R $USER_:$USER_ $ROOT
[ -f $ROOT/.env ] || { touch $ROOT/.env; chown $USER_:$USER_ $ROOT/.env; }
chmod 600 $ROOT/.env

echo "==> Python muhiti"
[ -d $ROOT/venv ] || sudo -u $USER_ python3 -m venv $ROOT/venv
if [ -f $ROOT/app/requirements.txt ]; then sudo -u $USER_ $ROOT/venv/bin/pip install -q -r $ROOT/app/requirements.txt; fi

echo "==> systemd xizmati"
cat > /etc/systemd/system/kurs-bot.service <<EOF
[Unit]
Description=English kurs boti
After=network-online.target
Wants=network-online.target

[Service]
User=$USER_
WorkingDirectory=$ROOT/app
EnvironmentFile=$ROOT/.env
Environment=PORT=8080
Environment=BASE_URL=https://$DOMAIN
Environment=SQLITE_PATH=$ROOT/data/kurs.db
Environment=PYTHONUNBUFFERED=1
ExecStart=$ROOT/venv/bin/python $ROOT/app/kurs_bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable kurs-bot

echo "==> Caddy (HTTPS, Let's Encrypt avtomatik)"
cat > /etc/caddy/Caddyfile <<EOF
$DOMAIN {
    encode gzip
    reverse_proxy 127.0.0.1:8080
}
EOF
systemctl reload caddy || systemctl restart caddy

echo "==> Kunlik zaxira (03:30, 14 kunlik)"
cat > /etc/cron.d/kurs-backup <<EOF
30 3 * * * $USER_ sqlite3 $ROOT/data/kurs.db ".backup '$ROOT/data/backups/kurs-\$(date +\%F).db'" && find $ROOT/data/backups -name 'kurs-*.db' -mtime +14 -delete
EOF

echo
echo "✅ Tayyor. Manzil: https://$DOMAIN"
echo "   Keyingi qadam: kompyuterdan deploy.sh (kod + .env) yuboriladi."
