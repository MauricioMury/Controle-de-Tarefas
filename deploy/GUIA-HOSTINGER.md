# Guia de migração: PythonAnywhere → Hostinger (VPS)

Passo a passo para levar o `todastarefas.com.br` para um VPS da Hostinger, com o código vindo do GitHub (branch `main`) e o banco atual vindo da PythonAnywhere.

**Regra principal:** a PythonAnywhere só é cancelada no último passo, com o site novo funcionando há alguns dias.

## Visão geral

| Peça | PythonAnywhere (hoje) | Hostinger (novo) |
| --- | --- | --- |
| Servidor | compartilhado, gerenciado | VPS Ubuntu 24.04, gerenciado por você |
| App | WSGI da PythonAnywhere | Gunicorn (`deploy/todastarefas.service`) atrás do Nginx |
| Código | `git pull` com login HTTPS | `git pull` com deploy key só de leitura |
| Banco | `instance/tarefas.db` | o mesmo arquivo, copiado |
| Agendamentos | aba Tasks, de hora em hora | `cron` (`deploy/crontab.txt`), lembretes a cada 10 min |
| HTTPS | automático | Let's Encrypt (Certbot), renovação automática |
| Backup | da PythonAnywhere | diário no próprio VPS, por 30 dias (ver passo 9) |
| DNS | Registro.br → PythonAnywhere | Registro.br → IP do VPS |

## 0. Pré-requisito: os arquivos de deploy na `main`

O script clona a `main`, então a pasta `deploy/` e o `gunicorn` no `requirements.txt` precisam estar lá: PR `Desenvolvimento` → `main`, como em qualquer versão.

## 1. Baixar o banco da PythonAnywhere

1. Painel da PythonAnywhere → **Files** → `/home/controletarefas/todastarefas.com.br/instance/`.
2. Baixe o `tarefas.db`.
3. Salve no PC como `instance\Backups\tarefas-pythonanywhere-AAAAMMDD.db`.

Não cancele nada ainda. Se alguém usar o site entre este passo e a virada do DNS, baixe o banco de novo no passo 7.

## 2. Contratar o VPS

- Hostinger → **VPS** → plano **KVM 1** (sobra para este app).
- Sistema: **Ubuntu 24.04** puro (sem painel nem template de app).
- Defina a senha de root e, de preferência, cadastre sua chave SSH pública.
- Anote o **IP** do VPS.

## 3. Primeira execução do script

No PowerShell do PC, na pasta do projeto:

```powershell
scp deploy\instalar.sh root@IP_DO_VPS:/root/instalar.sh
ssh root@IP_DO_VPS
```

No servidor:

```bash
sed -i 's/\r$//' /root/instalar.sh   # remove CRLF do Windows, se houver
bash /root/instalar.sh
```

Na primeira vez, o script instala os pacotes, cria o usuário `todastarefas` e **para mostrando uma chave pública**.

## 4. Cadastrar a deploy key no GitHub

1. GitHub → repositório `Controle-de-Tarefas` → **Settings** → **Deploy keys** → **Add deploy key**.
2. Título `hostinger-vps`, cole a chave mostrada pelo script.
3. **Não** marque *Allow write access*.

Rode o script de novo (`bash /root/instalar.sh`). Agora ele clona a `main`, cria a `.venv` e o `.env`, e avisa que falta o banco.

## 5. Enviar o banco

No PowerShell do PC:

```powershell
scp instance\Backups\tarefas-pythonanywhere-AAAAMMDD.db root@IP_DO_VPS:/home/todastarefas/app/instance/tarefas.db
```

No servidor, rode o script mais uma vez:

```bash
bash /home/todastarefas/app/deploy/instalar.sh
```

Ele faz backup do banco, roda as migrações (`init_db`), mostra `integrity_check` e o total de tarefas, e sobe o app.

## 6. Testar pelo IP

Abra `http://IP_DO_VPS` no navegador e confira:

- login com o seu usuário;
- Minhas Tarefas com o total de tarefas esperado;
- abrir, editar e concluir uma tarefa de teste;
- a versão no rodapé.

Nesta fase o `.env` está com `SESSION_COOKIE_SECURE=False`, porque sem HTTPS o navegador não envia o cookie seguro e o login não funcionaria.

## 7. Virar o domínio (Registro.br)

1. **Um dia antes:** no Registro.br → `todastarefas.com.br` → **DNS** → **Editar zona**, baixe o TTL dos registros atuais para 300 segundos (5 min), se o painel permitir.
2. Se o site antigo foi usado depois do passo 1, baixe o banco de novo e repita o passo 5.
3. Na zona DNS, troque os registros do domínio para:
   - `A` · `todastarefas.com.br` → `IP_DO_VPS`
   - `A` · `www.todastarefas.com.br` → `IP_DO_VPS`

   Apague o `CNAME` antigo da PythonAnywhere no `www`, se houver.
4. Os servidores DNS continuam os do Registro.br; não transfira o domínio.
5. Confira a propagação no PowerShell: `nslookup todastarefas.com.br` deve responder o IP do VPS.

## 8. HTTPS e cookie seguro

Com o DNS já apontando para o VPS:

```bash
certbot --nginx -d todastarefas.com.br -d www.todastarefas.com.br
```

Aceite o redirecionamento de HTTP para HTTPS. A renovação é automática (`systemctl list-timers | grep certbot`).

Depois, **obrigatório**:

```bash
sed -i 's/^SESSION_COOKIE_SECURE=False/SESSION_COOKIE_SECURE=True/' /home/todastarefas/app/.env
systemctl restart todastarefas
```

Teste `https://todastarefas.com.br`: cadeado, login e rodapé.

## 9. Notificações e backup

- Preencha `NOTIF_EMAIL_REMETENTE` e `NOTIF_EMAIL_SENHA_APP` no `.env` (`nano /home/todastarefas/app/.env`) e reinicie o serviço.
- Agendamentos instalados: `crontab -u todastarefas -l`. Logs em `instance/logs/`.
- Teste o resumo sem enviar:

  ```bash
  sudo -u todastarefas -H bash -c 'cd ~/app && .venv/bin/python enviar_notificacoes.py resumo --usuario Mauricio --previa'
  ```

- **Backup fora do servidor:** o backup diário fica no próprio VPS. Se o VPS for perdido, ele vai junto. Ative também o backup semanal da Hostinger no painel do VPS ou copie periodicamente `instance/Backups/` para o PC.

## 10. Cancelar a PythonAnywhere

Depois de alguns dias com o site novo estável, resumo e lembretes chegando:

1. Baixe uma última cópia do banco da PythonAnywhere, só como arquivo histórico.
2. Desative a Web App e as Tasks na PythonAnywhere.
3. Cancele o plano.

## Publicar versões novas

Depois do merge na `main`:

```bash
ssh root@IP_DO_VPS
bash /home/todastarefas/app/deploy/instalar.sh
```

O script faz `git pull`, atualiza as dependências, faz backup do banco, roda as migrações e reinicia o app. Confira a versão no rodapé.

## Comandos úteis

```bash
systemctl status todastarefas          # app no ar?
journalctl -u todastarefas -n 100      # logs do app (Gunicorn)
tail -f /var/log/nginx/error.log       # erros do Nginx
tail -n 50 /home/todastarefas/app/instance/logs/lembretes.log
```

## Se algo der errado

- **Antes do passo 7:** nada mudou para os usuários. Corrija o VPS com calma.
- **Depois do passo 7:** volte os registros DNS do Registro.br para a PythonAnywhere. Com TTL de 5 minutos, o site antigo volta rápido. Dados gravados no VPS nesse meio-tempo ficam só no banco do VPS.
