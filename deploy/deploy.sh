#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
domain=${1:-}
email=${2:-}
[[ $EUID == 0 ]] || { echo "请使用 sudo"; exit 1; }
[[ $domain =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$ && $email == *@*.* ]] || {
  echo "用法 sudo bash deploy/deploy.sh 域名 证书联系邮箱"; exit 1;
}
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 ]] || { echo "脚本面向 Ubuntu 24.04"; exit 1; }
base=/opt/competition-search
config=/etc/competition-search/.env
site=/etc/nginx/conf.d/competition-search.conf
[[ ! -e $site ]] || grep -q '^# managed-by-competition-search' "$site" || { echo "同名站点配置已存在，停止覆盖"; exit 1; }
if [[ -f $site ]] && ! grep -Fq "server_name $domain;" "$site"; then
  echo "检测到其他域名已使用此配置，停止覆盖"; exit 1
fi
if command -v nginx >/dev/null; then
  nginx -t
  if [[ ! -f $site ]] && nginx -T 2>/dev/null | grep -F "$domain" | grep -E '^[[:space:]]*server_name[[:space:]]' >/dev/null; then
    echo "此域名已有 Nginx 配置，先检查再部署"; exit 1
  fi
fi
if ! getent ahostsv4 "$domain" >/dev/null; then
  echo "暂未查到站点 A 记录，请先完成域名解析"; exit 1
fi
if [[ ! -f $config ]]; then
  install -d -m 700 /etc/competition-search
  if [[ -f .env ]]; then
    install -m 600 .env "$config"
  else
    read -rsp "智谱 API Key（留空禁用） " glm; echo
    read -rsp "元宝 API Key（留空禁用） " yb; echo
    [[ $glm =~ ^[A-Za-z0-9._-]*$ && $yb =~ ^[A-Za-z0-9._-]*$ ]] || exit 1
    (umask 077; printf 'GLM_API_KEY=%s\nYUANBAO_KEY=%s\nGLM_MODEL=glm-5.3-flashx\n' "$glm" "$yb" > "$config")
    unset glm yb
  fi
fi
chmod 600 "$config"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y python3.12-venv nginx certbot nodejs curl ca-certificates
id competition-search >/dev/null 2>&1 || useradd --system --user-group --home-dir /var/lib/competition-search --shell /usr/sbin/nologin competition-search
install -d -m 755 "$base" "$base/backend" "$base/docs" /var/www/competition-acme
if [[ $(pwd -P) != "$base" ]]; then
  install -m 644 requirements.txt search.mjs "$base/"
  install -m 644 backend/*.py backend/*.mjs "$base/backend/"
  cp -R docs/. "$base/docs/"
fi
chmod -R a+rX "$base/docs"
python3.12 -m venv "$base/.venv"
"$base/.venv/bin/pip" install -r "$base/requirements.txt"
sed "s/__DOMAIN__/$domain/g" deploy/competition-search.service > /etc/systemd/system/competition-search.service
systemctl daemon-reload
systemctl enable competition-search
systemctl restart competition-search
curl --silent --show-error --retry 8 --retry-delay 1 --retry-connrefused -f -H "Host: $domain" http://127.0.0.1:18721/api/health
echo
systemctl enable --now nginx
if [[ ! -f /etc/letsencrypt/live/$domain/fullchain.pem ]]; then
  cat > "$site" <<EOF
# managed-by-competition-search
server {
    listen 80;
    listen [::]:80;
    server_name $domain;
    location ^~ /.well-known/acme-challenge/ { root /var/www/competition-acme; }
    location / { return 503; }
}
EOF
  nginx -t
  systemctl reload nginx
fi
certbot certonly --webroot -w /var/www/competition-acme --cert-name "$domain" -d "$domain" --email "$email" --agree-tos --non-interactive --keep-until-expiring
sed "s/__DOMAIN__/$domain/g" deploy/nginx.conf > "$site.new"
mv "$site.new" "$site"
nginx -t
systemctl reload nginx
install -d /etc/letsencrypt/renewal-hooks/deploy
printf '%s\n' '#!/bin/sh' 'nginx -t && systemctl reload nginx' > /etc/letsencrypt/renewal-hooks/deploy/competition-search
chmod 755 /etc/letsencrypt/renewal-hooks/deploy/competition-search
systemctl enable --now certbot.timer
curl -fsS --resolve "$domain:443:127.0.0.1" "https://$domain/api/health"
echo "  https://$domain/"
