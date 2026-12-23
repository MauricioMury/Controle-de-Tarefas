#!/usr/bin/env bash
# Instalação e atualização do Controle de Tarefas num VPS Ubuntu (Hostinger).
#
# Uso, como root no servidor:
#   sudo bash instalar.sh
#
# Pode ser rodado quantas vezes for preciso. Cada execução faz o que ainda falta:
#   1. pacotes do sistema, firewall e atualizações automáticas de segurança;
#   2. usuário "todastarefas" e chave de deploy do GitHub (na primeira vez, para
#      e mostra a chave pública para cadastrar no GitHub);
#   3. clone ou atualização (git pull) da branch main;
#   4. .venv e dependências;
#   5. .env de produção (criado na primeira vez, com SECRET_KEY nova);
#   6. backup do banco e migração (init_db), se instance/tarefas.db existir;
#   7. serviço systemd (Gunicorn), Nginx e crontab.
#
# Depois da instalação, o mesmo comando serve para publicar uma versão nova da main.

set -euo pipefail

APP_USER=todastarefas
APP_HOME=/home/$APP_USER
APP_DIR=$APP_HOME/app
REPO=git@github.com:MauricioMury/Controle-de-Tarefas.git
BRANCH=main

if [[ $EUID -ne 0 ]]; then
    echo "Rode como root: sudo bash $0" >&2
    exit 1
fi

como_app() { sudo -u "$APP_USER" -H bash -c "$1"; }

echo "==> 1. Pacotes do sistema"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q python3 python3-venv python3-pip git nginx sqlite3 \
    certbot python3-certbot-nginx ufw unattended-upgrades
dpkg-reconfigure -f noninteractive unattended-upgrades

ufw allow OpenSSH >/dev/null
ufw allow 'Nginx Full' >/dev/null
ufw --force enable >/dev/null

echo "==> 2. Usuário e chave de deploy"
if ! id "$APP_USER" &>/dev/null; then
    adduser --disabled-password --gecos "" "$APP_USER"
fi

CHAVE=$APP_HOME/.ssh/id_ed25519
if [[ ! -f $CHAVE ]]; then
    como_app "mkdir -p ~/.ssh && chmod 700 ~/.ssh && ssh-keygen -t ed25519 -N '' -C 'deploy-todastarefas-hostinger' -f ~/.ssh/id_ed25519 -q"
    como_app "ssh-keyscan -t ed25519 github.com >> ~/.ssh/known_hosts 2>/dev/null"
fi

if [[ ! -d $APP_DIR/.git ]]; then
    # O GitHub encerra o "ssh -T" com código 1 mesmo quando autentica; vale a mensagem.
    RESPOSTA_GITHUB=$(como_app "ssh -o BatchMode=yes -T git@github.com" 2>&1 || true)
    if [[ $RESPOSTA_GITHUB != *"successfully authenticated"* ]]; then
        echo
        echo "Cadastre esta chave pública no GitHub e rode o script de novo:"
        echo "  Repositório > Settings > Deploy keys > Add deploy key"
        echo "  Título: hostinger-vps   (NÃO marque 'Allow write access')"
        echo
        cat "$CHAVE.pub"
        echo
        exit 0
    fi
fi

echo "==> 3. Código (branch $BRANCH)"
if [[ ! -d $APP_DIR/.git ]]; then
    como_app "git clone --branch $BRANCH $REPO $APP_DIR"
else
    como_app "cd $APP_DIR && git fetch origin && git checkout $BRANCH && git pull --ff-only origin $BRANCH"
fi
como_app "cd $APP_DIR && git log -1 --oneline"

echo "==> 4. Ambiente Python"
if [[ ! -d $APP_DIR/.venv ]]; then
    como_app "python3 -m venv $APP_DIR/.venv"
fi
como_app "$APP_DIR/.venv/bin/pip install -q --upgrade pip"
como_app "$APP_DIR/.venv/bin/pip install -q -r $APP_DIR/requirements.txt"

echo "==> 5. Arquivo .env"
if [[ ! -f $APP_DIR/.env ]]; then
    SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
    cat > "$APP_DIR/.env" <<EOF
SECRET_KEY=$SECRET
APP_ENV=Producao
# Fica False só enquanto o teste é pelo IP, sem HTTPS. Depois do Certbot: True.
SESSION_COOKIE_SECURE=False
NOTIF_EMAIL_REMETENTE=
NOTIF_EMAIL_SENHA_APP=
EOF
    chown "$APP_USER:$APP_USER" "$APP_DIR/.env"
    chmod 600 "$APP_DIR/.env"
    echo "    .env criado com SECRET_KEY nova (o valor não é exibido)."
else
    echo "    .env já existe; mantido."
fi
if grep -q '^SESSION_COOKIE_SECURE=False' "$APP_DIR/.env"; then
    echo "    ATENÇÃO: SESSION_COOKIE_SECURE=False. Troque para True depois do HTTPS."
fi

echo "==> 6. Banco de dados"
como_app "mkdir -p $APP_DIR/instance/Backups $APP_DIR/instance/logs"
BANCO=$APP_DIR/instance/tarefas.db
if [[ -f $BANCO ]]; then
    chown "$APP_USER:$APP_USER" "$BANCO"
    BACKUP=$APP_DIR/instance/Backups/tarefas-pre-deploy-$(date +%Y%m%d-%H%M%S).db
    como_app "sqlite3 $BANCO \".backup '$BACKUP'\""
    echo "    Backup: $BACKUP"
    como_app "cd $APP_DIR && .venv/bin/python -c 'from app import init_db; init_db()'"
    como_app "sqlite3 $BANCO 'PRAGMA integrity_check;' | sed 's/^/    integrity_check: /'"
    como_app "sqlite3 $BANCO 'SELECT COUNT(*) FROM tarefa;' | sed 's/^/    tarefas: /'"
else
    echo "    AVISO: $BANCO não existe. Envie o banco baixado da PythonAnywhere"
    echo "    (veja deploy/GUIA-HOSTINGER.md) e rode este script de novo."
    echo "    Sem o banco, o app não é iniciado."
fi

echo "==> 7. Serviço, Nginx e agendamentos"
install -m 644 "$APP_DIR/deploy/todastarefas.service" /etc/systemd/system/todastarefas.service
systemctl daemon-reload
systemctl enable todastarefas >/dev/null 2>&1

# Só copia a configuração do Nginx na primeira vez: depois o Certbot a altera.
if [[ ! -f /etc/nginx/sites-available/todastarefas ]]; then
    install -m 644 "$APP_DIR/deploy/nginx-todastarefas.conf" /etc/nginx/sites-available/todastarefas
    ln -sf /etc/nginx/sites-available/todastarefas /etc/nginx/sites-enabled/todastarefas
    rm -f /etc/nginx/sites-enabled/default
fi
nginx -t
systemctl reload nginx

crontab -u "$APP_USER" "$APP_DIR/deploy/crontab.txt"

if [[ -f $BANCO ]]; then
    systemctl restart todastarefas
    sleep 2
    systemctl --no-pager --lines=0 status todastarefas || true
    if curl -fsS -o /dev/null http://127.0.0.1:8000/login; then
        echo "    App respondendo em 127.0.0.1:8000."
    else
        echo "    ERRO: o app não respondeu. Veja: journalctl -u todastarefas -n 50" >&2
        exit 1
    fi
fi

echo
echo "Pronto. Versão no rodapé do site: $(grep -oP "APP_VERSION = '\K[^']+" "$APP_DIR/app.py")"
