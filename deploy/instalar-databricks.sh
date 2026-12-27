#!/usr/bin/env bash
# Instala o envio diário do histórico ao Databricks (opcional). Rode UMA vez, como root, na VPS:
#   bash /opt/sc2-cw-monitor/deploy/instalar-databricks.sh
# Rode de novo só se o .service ou o .timer mudar: o deploy automático atualiza apenas o código Python.
# Não liga o timer, para dar tempo de preencher o token e testar antes.
set -euo pipefail
cd "$(dirname "$0")"

install -m 644 sc2-monitor-databricks.service sc2-monitor-databricks.timer /etc/systemd/system/
# Só o root lê o token; o systemd o entrega ao serviço. Um arquivo já preenchido é preservado.
if [ ! -f /etc/sc2-databricks.env ]; then
  install -m 600 /dev/null /etc/sc2-databricks.env
  cat > /etc/sc2-databricks.env <<'ENV'
DATABRICKS_HOST=https://SEU-WORKSPACE.cloud.databricks.com
DATABRICKS_TOKEN=COLE_O_TOKEN_AQUI
DATABRICKS_VOLUME=/Volumes/workspace/bronze/arquivos/historico
SC2_HIST_DIR=/var/lib/sc2-monitor/historico
ENV
fi
systemctl daemon-reload

echo "Instalado. Próximos passos:"
echo "  1. nano /etc/sc2-databricks.env                          (endereço e token)"
echo "  2. systemctl start sc2-monitor-databricks                (envia o que falta)"
echo "  3. journalctl -u sc2-monitor-databricks -n 20            (confere o resultado)"
echo "  4. systemctl enable --now sc2-monitor-databricks.timer   (liga o envio diário)"
