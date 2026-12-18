#!/usr/bin/env bash
# Instala o Chromium headless para capturas de tela / verificação visual do frontend
# e confirma que o usuário de trabalho (padrão: thiago) consegue executá-lo.
#
# Uso:  sudo bash scripts/setup_headless_browser.sh [usuario]
set -euo pipefail

TARGET_USER="${1:-thiago}"

if [[ $EUID -ne 0 ]]; then
  echo "Execute como root: sudo bash $0 [usuario]" >&2
  exit 1
fi

if ! id "$TARGET_USER" >/dev/null 2>&1; then
  echo "Usuário '$TARGET_USER' não existe." >&2
  exit 1
fi

echo "==> Instalando Chromium e fontes (emoji para bandeiras de país, latin-ext)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
  chromium \
  fonts-noto-color-emoji \
  fonts-dejavu-core \
  fonts-liberation \
  ca-certificates

CHROME_BIN="$(command -v chromium)"
echo "==> Chromium: $CHROME_BIN ($("$CHROME_BIN" --version 2>/dev/null || echo 'versão desconhecida'))"

# O sandbox do Chromium em Debian 12 usa user namespaces não privilegiados.
# Garante que estejam habilitados (já é o padrão no bookworm) e persiste a opção.
if [[ -f /proc/sys/kernel/unprivileged_userns_clone ]] && [[ "$(cat /proc/sys/kernel/unprivileged_userns_clone)" != "1" ]]; then
  echo "==> Habilitando user namespaces não privilegiados (sandbox do Chromium)"
  echo 'kernel.unprivileged_userns_clone=1' > /etc/sysctl.d/90-chromium-sandbox.conf
  sysctl -p /etc/sysctl.d/90-chromium-sandbox.conf
fi

# Variável que a skill impeccable usa para achar o navegador; vale para todos os logins.
echo "==> Registrando IMPECCABLE_BROWSER=$CHROME_BIN em /etc/profile.d/"
echo "export IMPECCABLE_BROWSER=$CHROME_BIN" > /etc/profile.d/impeccable-browser.sh
chmod 644 /etc/profile.d/impeccable-browser.sh

echo "==> Testando captura headless como '$TARGET_USER'"
TEST_DIR="$(sudo -u "$TARGET_USER" mktemp -d)"
if sudo -u "$TARGET_USER" "$CHROME_BIN" --headless=new --disable-gpu --hide-scrollbars \
     --window-size=1280,800 --screenshot="$TEST_DIR/teste.png" \
     'data:text/html,<h1 style="font-family:sans-serif">ok 🇧🇷</h1>' >/dev/null 2>&1 \
   && [[ -s "$TEST_DIR/teste.png" ]]; then
  echo "OK: '$TARGET_USER' executa o Chromium headless ($TEST_DIR/teste.png)"
else
  echo "FALHA: o Chromium não gerou a captura como '$TARGET_USER'." >&2
  echo "Rode manualmente para ver o erro:" >&2
  echo "  sudo -u $TARGET_USER $CHROME_BIN --headless=new --screenshot=/tmp/t.png about:blank" >&2
  exit 1
fi

echo "==> Pronto."
