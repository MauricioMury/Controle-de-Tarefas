# Roadmap — Controle de Tarefas

Data de revisão: 2026-11-20

Este arquivo contém as regras, a visão geral, as decisões vigentes, a etapa ativa e as pendentes. Evidências de etapas concluídas ficam em `ai-context/local/roadmap-historico.md`, lido somente quando necessário.

## Objetivo

Evoluir o Controle de Tarefas (em produção em `todastarefas.com.br`) corrigindo a usabilidade de Minhas Tarefas e da navegação entre telas, religando as notificações por e-mail e WhatsApp e separando a data de criação das datas de meta e de conclusão.

## Princípios de execução

- As etapas devem ser executadas na ordem apresentada.
- Uma etapa só pode ser encerrada quando todos os critérios de saída forem atendidos.
- Mudanças pequenas, testáveis e registradas.
- Nenhuma funcionalidade fora do escopo sem nova etapa aprovada.
- Nenhum arquivo do projeto é alterado sem autorização de Mauricio (`ai-context/shared/instrucoes.md`).

## Regras de acompanhamento

Status permitidos: `PENDENTE`, `ANDAMENTO`, `CONCLUÍDO`.

1. Toda tarefa começa como `PENDENTE`.
2. Antes do início do trabalho, a tarefa muda para `ANDAMENTO`, com data e hora de início.
3. Uma tarefa só muda para `CONCLUÍDO` quando a implementação estiver completa e os testes necessários tiverem passado.
4. Uma etapa só é concluída quando todas as suas tarefas estiverem `CONCLUÍDO`.
5. A data de início da etapa é a da primeira tarefa em `ANDAMENTO`; a de término, a da aprovação da última tarefa.
6. Datas no fuso `America/Sao_Paulo`, formato `AAAA-MM-DD HH:MM`. Consultar o relógio do sistema antes de preencher qualquer horário.
7. Falha em teste impede a conclusão até ser corrigida e reexecutada com sucesso.
8. Cada tarefa registra início, término, duração, testes, resultado e evidências.
9. Etapa concluída vai para `roadmap-historico.md` (texto completo); aqui fica só o resumo apontando para o histórico.
10. Ao terminar cada tarefa, avisar Mauricio antes de iniciar a próxima.
11. Versionamento semântico em `versoestarefas.md` (raiz). Toda tarefa que muda o comportamento do app registra um item em **Não lançado**. Ao fechar a etapa, a coluna "Versão" da tabela recebe a versão prevista. Ela é confirmada no PR para a `main`, junto com `APP_VERSION` em `app.py`.

## Visão das etapas

| Ordem | Etapa | Objetivo | Status | Versão |
| --- | --- | --- | --- | --- |
| 0 | Decisões iniciais | Evoluir este projeto; papel das datas; regras das notificações | CONCLUÍDO | — |
| 1 | Minhas Tarefas: itens por página | Paginação correta e Início sem os filtros de Minhas Tarefas | CONCLUÍDO | 5.0.1 |
| 2 | Navegação entre telas | Voltar à tela de origem após salvar e manter os filtros do Calendário | CONCLUÍDO | 5.0.2 |
| 3 | Datas da tarefa | "Criada em", data de início, atraso e seletor "Ver por: Meta / Início / Criação" no Calendário | CONCLUÍDO | 5.1.0 |
| 4 | Notificações | Religar o cadastro de lembretes na tarefa e o disparo por e-mail e WhatsApp | ANDAMENTO (4.4 concluída; próxima: 4.5) | 5.2.0 (prevista) |
| 5 | Qualidade e dados | Corrigir status com acentuação corrompida, o `DeprecationWarning` de `datetime.utcnow()` e a hora das etapas em UTC | CONCLUÍDO | 5.1.1 |
| 6 | MCP local de tarefas | Claude Code consulta, cria, altera e conclui tarefas no banco de desenvolvimento | CONCLUÍDO | — (não muda o app) |
| 7 | Migração para a Hostinger | Tirar o site da PythonAnywhere e levá-lo para um VPS da Hostinger, com os dados atuais | ANDAMENTO (7.1 concluída; próxima: 7.2) | — |

## Decisões vigentes

- **Evoluir este projeto**, sem projeto novo nem troca de stack: Flask + Jinja2 + SQLite (Mauricio, 2026-11-12).
- **Usuário único**: só Mauricio usa o sistema. Os outros 3 usuários do banco não exigem cuidado de multiusuário além do isolamento já existente.
- Calendário com seletor **"Ver por: Meta | Criação"**; o cartão mostra as três datas nos dois modos (Mauricio, 2026-11-12). Ampliado em 2026-11-20 para **Meta | Início | Criação**.
- **Datas da tarefa** (Mauricio, 2026-11-20): cada hora pertence à sua data.
  - **Criação**: automática, com hora, não editável.
  - **Início + Hora Início**: opcional, vazia no cadastro; quando Mauricio começou ou se agendou para começar. Sem data de início, a hora não é exibida.
  - **Meta**: obrigatória, sem hora; data em que pretende acabar. Passou sem concluir → dias de atraso. A data de início não pode ser posterior à meta: se não começou até a meta, a meta deve ser adiada (vale também para o arrastar e soltar do Calendário).
  - **Realizado + Hora Fim**: data e hora em que terminou. Hora fim só precisa ser posterior à hora início quando início e realizado forem o mesmo dia.
  - O botão Concluir grava realizado = hoje (São Paulo) e hora fim = agora, se vazia.
  - Duplicar copia início e hora início, limpa realizado e hora fim.
  - Horas antigas (gravadas quando a hora era do dia da meta) ficam no banco e só aparecem quando a data correspondente existir.
  - Etapas não mudam por enquanto ("vamos ver").
- Notificações por tarefa: canal escolhido em cada tarefa (e-mail, WhatsApp ou ambos) e até dois lembretes (uso típico: um dia antes e no dia) (Mauricio, 2026-11-12).
- Produção: PythonAnywhere, branch `main`, `APP_ENV=Producao`, `SESSION_COOKIE_SECURE=True`, banco `instance/tarefas.db`. Trabalho na branch `Desenvolvimento` → PR para `main`.
- Servidor (PythonAnywhere, plano pago): usuário `controletarefas`, projeto em `/home/controletarefas/todastarefas.com.br`, WSGI em `/var/www/www_todastarefas_com_br_wsgi.py`, Python 3.12 do sistema (sem virtualenv). Acesso por SSH com chave (`deploy-controletarefas`, cadastrada por Mauricio em 2026-11-26). Comandos no servidor só com autorização de Mauricio; segredos nunca exibidos.
- Deploy (roteiro usado na 5.1.1): backup do banco em `instance/Backups/` → `git pull --ff-only origin main` → `python3.12 -c "from app import init_db; init_db()"` → conferir total, status e `integrity_check` → `touch` no WSGI (reload) → conferir o rodapé logado. O `init_db()` não roda sozinho no WSGI.
- Publicado em produção: **5.1.1** em 2026-11-26 21:27 (servidor saiu de `95ab391`, PR #1, para `40d3192`, PR #3). Backup: `instance/Backups/tarefas-pre-5-1-1-20261126-2003.db`. Banco depois da migração: 480 tarefas (429 concluídas, 51 pendentes), `integrity_check` ok, 278 etapas. Rodapé v5.1.1 conferido por Mauricio.
- Credenciais do Gmail estavam em texto no WSGI; removidas em 2026-11-26 (o `.env` do servidor já tinha as variáveis). A senha de app antiga já estava revogada no Google; criar uma nova na Tarefa 4.5.
- O `git pull` no servidor usa HTTPS e pede login no GitHub. Para o deploy da 5.1.1 o repositório ficou público por alguns minutos (histórico sem segredos, conferido). Pendente: deploy key de leitura no servidor.
- Local: `APP_ENV=Desenvolvimento`, banco `instance/tarefas-desenvolvimento.db` (em 2026-11-12, cópia do banco de produção: 4 usuários, 475 tarefas).
- Sem Alembic: colunas novas exigem `_ensure_column` em `local_migrations.py`. Backup do banco antes de aplicar em produção.
- Toda rota nova filtra por `tenant_id` e `user_id`, com caso correspondente em `tests_e2e_security.py`.
- `git push` é sempre do Mauricio.
- Versionamento semântico a partir de 2026-11-12: produção atual = **5.0.0**; registro em `versoestarefas.md`, versão no código em `APP_VERSION` (`app.py`) exibida no rodapé, tag `vX.Y.Z` na `main` (Mauricio, 2026-11-12).
- Pastas `.agents/` e `.codex/` removidas por Mauricio em 2026-11-12; não restaurar.

---

## Etapa 0 — Decisões iniciais

CONCLUÍDO em 2026-11-12 07:18. Evidências em `roadmap-historico.md`.

---

## Etapa 1 — Minhas Tarefas: itens por página

CONCLUÍDO em 2026-11-20 06:12 (versão 5.0.1). Evidências em `roadmap-historico.md`.

---

## Etapa 2 — Navegação entre telas

CONCLUÍDO em 2026-11-20 08:04 (versão 5.0.2). Evidências em `roadmap-historico.md`.

---

## Etapa 3 — Datas da tarefa

CONCLUÍDO em 2026-11-20 10:41 (versão 5.1.0). Evidências em `roadmap-historico.md`.

---

## Etapa 4 — Notificações

- Status: ANDAMENTO
- Início: 2026-11-26 21:29
- Término: —

### Diagnóstico (2026-11-12)

- As notificações funcionaram até maio/2026: as 6 tarefas com lembrete no banco (a última em 2026-05-21) estão marcadas como enviadas por e-mail e WhatsApp.
- Hoje o cadastro e a edição de tarefa **não têm mais os campos de lembrete**, mas `dados_tarefa_form()` continua lendo `notif_datetime_1/2`. **Efeito colateral: editar uma tarefa que tem lembrete apaga os lembretes dela.**
- O banco não tem coluna de canal por tarefa, em nenhum dos bancos antigos (`instance/` e `instance/Backups/`). Hoje o canal é decidido só pelo perfil (e-mail e/ou WhatsApp configurados).
- `notificacoes.py` (e-mail via SMTP Gmail, WhatsApp via CallMeBot) existe, mas não é importado por nenhum módulo; o app fixa `notifications_enabled: False`.
- Só o usuário Mauricio tem e-mail e WhatsApp configurados no perfil. A senha de app do Gmail e a apikey do CallMeBot continuam válidas, segundo Mauricio, mas precisam ser testadas.

### Tarefa 4.1 — Canal por tarefa (modelo e migração)

- Status: CONCLUÍDO
- Início: 2026-11-26 21:29 · Término: 2026-11-26 21:30 · Duração: 1 min (sem mudança visível; o canal aparece na tela na Tarefa 4.2)
- Escopo: coluna `tarefa.notif_canal` (`email`, `whatsapp`, `ambos`), NOT NULL com padrão `ambos`, via `_ensure_column` em `local_migrations.py` e no modelo. Tarefas existentes ficam com `ambos`, o que equivale ao comportamento antigo.
- Testes: migração idempotente (rodar duas vezes), banco antigo sem a coluna recebe o padrão.
- Resultado: `models.py`: `NOTIF_CANAIS = ('email', 'whatsapp', 'ambos')` e `Tarefa.notif_canal` (VARCHAR(10), NOT NULL, padrão `ambos` no modelo e no banco). Sem CHECK no banco: os valores são validados no código (Tarefa 4.2), para que mudar a lista não exija reconstruir a tabela. `local_migrations.py`: `_ensure_column(cur, 'tarefa', 'notif_canal', "VARCHAR(10) NOT NULL DEFAULT 'ambos'")`.
- Banco de desenvolvimento: backup `instance/Backups/tarefas-desenvolvimento-backup-pre-4-1-notif-canal-20261126-2130.db`; migração aplicada: 478 tarefas, todas com `ambos`; `integrity_check` ok.
- Testes: `NotifCanalTestCase` (3 testes: banco antigo recebe a coluna NOT NULL com `ambos`; migração idempotente preserva o canal alterado; INSERT sem canal recebe `ambos`) e `NotifCanalAppTestCase` (2 testes: canais válidos; tarefa existente e tarefa cadastrada pelo app ficam com `ambos`) em `tests_e2e_crud.py`. Suíte `tests_e2e_crud tests_e2e_security` com `-W error::DeprecationWarning` → 79 testes OK (2026-11-26 21:30).

### Tarefa 4.2 — Lembretes no cadastro, edição e duplicação

- Status: CONCLUÍDO
- Início: 2026-11-26 21:33 · Término: 2026-12-20 18:30 (teste visual aprovado por Mauricio; cadastro de lembrete por e-mail e WhatsApp conferido no navegador)
- Reexecução antes do commit: suíte `tests_e2e_crud tests_e2e_security` com `-W error::DeprecationWarning` → 93 testes OK (2026-12-20 18:30).
- Escopo: seção "Notificações" em `cadastro_tarefa.html` e `editar_tarefa.html` com o canal (E-mail / WhatsApp / Ambos) e os lembretes 1 e 2 (data e hora). Atalhos opcionais "1 dia antes" e "No dia" calculados a partir da Meta e da hora de início. Avisar na tela quando o canal escolhido não estiver configurado no perfil. Mudar a data de um lembrete reinicia o "enviado" daquele lembrete (já existe em `aplicar_dados_tarefa`). Duplicar copia o canal, mas não as datas de lembrete.
- Corrige o efeito colateral de a edição apagar os lembretes.
- Atalhos (decisão de Mauricio em 2026-11-20): como a Meta não tem hora, "1 dia antes" = véspera da Meta às **05:00** e "No dia" = dia da Meta às **05:00**. Mauricio pode alterar o horário no campo.
- `notificacoes.py` monta o texto com `tarefa.hora_inicio.strftime(...)`; com a hora opcional (Tarefa 3.2), tratar hora vazia.
- Testes: cadastro e edição gravam canal e lembretes; editar sem mexer nos lembretes os preserva; lembrete com data alterada volta a "não enviado".
- Decisões de Mauricio (2026-11-26): atalhos **No início** (data de início, na hora de início ou às 05:00; só com data de início), **Véspera da meta** (05:00) e **No dia da meta** (05:00), disponíveis nos dois lembretes. Lembrete com data já passada é **aceito** (ele vai preencher datas de início em tarefas antigas). Texto da mensagem: 🎯 Meta e ▶️ Início (só com data de início), em vez de "data meta às hora de início" (Tarefa 4.4).
- Resultado:
  - `templates/_notificacoes_tarefa.html` (novo, incluído no cadastro e na edição): seção "Notificações" com o canal (E-mail e WhatsApp / Somente e-mail / Somente WhatsApp), lembretes 1 e 2 (`datetime-local`, horário de São Paulo) e os atalhos (No início / Véspera da meta / No dia da meta / Limpar), calculados no navegador a partir dos campos do formulário. "No início" fica desativado sem data de início. Aviso com link para o Perfil quando o canal escolhido não está configurado (e-mail; WhatsApp exige número e apikey), atualizado ao trocar o canal. Na edição, selo "Enviado por e-mail/WhatsApp" por lembrete.
  - `routes/routes.py`: `parse_notif_canal()` (vazio → `ambos`, por causa da Entrada rápida; valor fora de `NOTIF_CANAIS` recusado); `parse_notif_datetime()` recusa valor inválido (antes virava vazio e apagava o lembrete em silêncio); `montar_tarefa`/`aplicar_dados_tarefa` gravam o canal; cadastro aceita `notif_canal` na URL; Duplicar repassa o canal e não os lembretes.
  - Corrige o defeito da edição apagar os lembretes: a edição agora envia os lembretes preenchidos.
- Achado: quando o cadastro recusava os dados (ex.: início depois da meta), a tela voltava com o formulário vazio, perdendo o que foi digitado, inclusive os lembretes. Na duplicação, perdia também o vínculo com a tarefa de origem, e as etapas deixavam de ser copiadas. Na edição, voltava com os valores gravados, descartando o que foi digitado. Mauricio pediu a correção nesta tarefa (2026-12-02).
- Correção (2026-12-02 15:38–15:45): `routes/routes.py`: `valores_form_tarefa(origem)` (valores enviados: URL do Duplicar ou POST recusado) e `valores_tarefa_salva(tarefa)` (tarefa gravada). O cadastro usa `renderizar_cadastro()` no GET e em todo erro, mantendo `duplicate_id`; a edição usa `renderizar_edicao(valores)` com os valores gravados no GET e os enviados no erro. `cadastro_tarefa.html` passou a preencher Data Meta, Data Realizado e Hora Fim; `editar_tarefa.html` lê os campos de `v`. Testes: `FormularioRecusadoTestCase` (4 testes: cadastro recusado volta com tudo, inclusive canal e lembretes; duplicação recusada mantém o vínculo e depois copia as etapas; edição recusada volta com o digitado e não grava; edição sem erro mostra a tarefa gravada). Contra o código anterior: 3 testes falham (20 verificações). Suíte → 93 testes OK (2026-12-02 15:45).
- Testes: `NotifFormTestCase` em `tests_e2e_crud.py` (10 testes): seção e atalhos no cadastro; aviso de perfil aparece e some com e-mail/WhatsApp configurados; cadastro grava canal e lembretes; lembrete no passado aceito; sem os campos fica `ambos` e sem lembrete; canal e lembrete inválidos recusados; edição mostra lembrete, canal e selo de enviado; salvar sem mexer preserva lembrete e "enviado"; mudar o lembrete volta a "não enviado"; Duplicar copia o canal e não os lembretes. Contra o código antigo: 8 falhas e 1 erro. Suíte `tests_e2e_crud tests_e2e_security` com `-W error::DeprecationWarning` → 89 testes OK (2026-11-26 22:08). JavaScript: `node --check` ok; véspera conferida na virada de mês, ano bissexto e virada de ano.

### Tarefa 4.3 — Resumo diário por WhatsApp

- Status: CONCLUÍDO
- Início: 2026-12-20 19:02 · Término: 2026-12-20 20:19 (mensagem recebida no WhatsApp e aprovada por Mauricio)
- Decisão de Mauricio (2026-12-20): antes dos lembretes por tarefa, um **resumo da manhã** no WhatsApp (CallMeBot), só para ele, às 05:00 (São Paulo), com o e-mail como plano B quando o WhatsApp falhar. A antiga 4.3 (lembretes por tarefa) passou a ser a 4.4, e o teste real com agendamento, a 4.5.
- Escopo: `enviar_notificacoes.py resumo --usuario <nome>` monta e envia uma mensagem com: tarefas de hoje (meta ou início hoje, com a hora de início quando houver); total de atrasadas, a mais antiga e as 5 mais importantes; total dos próximos 7 dias. Coluna `user.resumo_enviado_em` (data em São Paulo) via `_ensure_column`, para não repetir o resumo no mesmo dia. Consulta filtrada por `tenant_id` e `user_id`. Logs sem número, e-mail ou apikey.
- Testes: unitários com envio simulado (sem SMTP/HTTP real): conteúdo da mensagem; só tarefas pendentes do próprio usuário; não envia duas vezes no mesmo dia; e-mail quando o WhatsApp falha; nada marcado quando os dois falham.
- Resultado:
  - `notificacoes.py`: `montar_resumo_diario(nome, hoje, tarefas)`. Hoje = meta ou início hoje, ordenadas pela hora de início (só quando o início é hoje) e prioridade, até 10; atrasadas = meta antes de hoje, fora das de hoje, por prioridade e dias de atraso, até 5, com total e a mais antiga; próximos 7 dias = só o total; títulos cortados em 60 caracteres. Logs de `enviar_email`/`enviar_whatsapp` sem destinatário, número, apikey nem a mensagem da exceção (pode conter a URL). Remetente e senha do e-mail lidos na hora do envio (antes, no import, o que ignorava o `.env` se o módulo fosse importado antes do `app.py`).
  - `enviar_notificacoes.py` (novo): `resumo --usuario <nome> [--forcar] [--previa]`. WhatsApp se número e apikey estiverem no perfil; se falhar ou faltar, e-mail. Grava `resumo_enviado_em` (data em São Paulo) só quando algum canal enviou. Saída 1 quando os dois falham.
  - `models.py` + `local_migrations.py`: `user.resumo_enviado_em` (DATE) via `_ensure_column`.
- Testes: `tests_notificacoes.py` (17 testes): cabeçalho e assunto; hoje pela hora e prioridade, sem hora de início de outro dia; atrasadas (total, mais antiga, top 5 e "e mais"); próximos 7 dias; limite de hoje e título longo; sem pendentes; envia por WhatsApp só as pendentes do usuário (concluída e de outro usuário ficam fora); não repete no mesmo dia e `--forcar` reenvia; dia seguinte envia; WhatsApp falha → e-mail; sem WhatsApp no perfil → e-mail; os dois falham → não marca; sem canal → falha; logs sem número e apikey (erro e sucesso); e-mail sem remetente não tenta; migração idempotente. Suíte `tests_e2e_crud tests_e2e_security tests_mcp_tarefas tests_notificacoes` com `-W error::DeprecationWarning` → 127 testes OK (2026-12-20 19:05).
- Banco de desenvolvimento: backup `instance/Backups/tarefas-desenvolvimento-backup-pre-4-3-resumo-20261220-1906.db`; `init_db()` criou a coluna; 479 tarefas, `integrity_check` ok.
- Envio real local (2026-12-20 19:06): prévia conferida (hoje: nenhuma; 36 atrasadas, mais antiga 48 dias; próximos 7 dias: 1); envio por WhatsApp → CallMeBot respondeu 200; segunda execução → `ja_enviado`, sem novo envio.
- Mauricio confirmou o recebimento no WhatsApp e aprovou o texto (2026-12-20 20:19). Agendamento no PythonAnywhere fica na Tarefa 4.5.

### Tarefa 4.4 — Script de disparo dos lembretes por tarefa

- Status: CONCLUÍDO
- Início: 2026-12-20 20:21 · Término: 2026-12-20 20:41 · Duração: 20 min (lembrete recebido no WhatsApp e aprovado por Mauricio)
- Escopo: modo `lembretes` no mesmo `enviar_notificacoes.py`: comando (ex.: `python enviar_notificacoes.py`) que busca tarefas pendentes com lembrete vencido e não enviado, envia pelos canais da tarefa usando `notificacoes.py` e marca `notif_*_enviada_*` por canal. Em caso de falha, reenvia só no canal que falhou. Tarefa concluída não notifica. Logs sem e-mail, número ou apikey.
- Testes: unitários com envio simulado (sem SMTP/HTTP real): marca enviado, não reenvia, respeita o canal da tarefa, falha num canal não marca o outro, tarefa concluída é ignorada.
- Decisão técnica (Claude, confirmada por Mauricio em 2026-12-20): **janela de 24 h**. Lembrete vencido há mais de 24 h não é enviado (nem marcado), porque a tela aceita lembrete no passado e ele não deve disparar meses depois. Dentro da janela, o canal que falhou é tentado de novo a cada execução.
- Resultado:
  - `notificacoes.py`, `montar_notificacao`: texto com 🎯 Meta e ▶️ Início (só com data de início; hora só quando houver). Corrige o erro com hora de início vazia (`hora_inicio.strftime` em `None`) e a categoria, que saía como `<Categoria ...>` (era o objeto da relação; agora o nome, com `categoria_legado` como reserva).
  - `enviar_notificacoes.py lembretes [--usuario <nome>]`: tarefas pendentes com lembrete 1 ou 2 vencido (`<=` agora em São Paulo, sem fuso, como a tela grava), pelos canais da tarefa, para o perfil do dono (confere `tenant_id` do dono). Marca `notif_<canal>_enviada_<n>` por canal; canal sem configuração no perfil não é marcado. Grava a cada tarefa. Saída 1 se algum envio falhou.
- Testes: `tests_notificacoes.py` +12 (29 no total). `MontarNotificacaoTestCase` (3): com início e hora; sem data de início não mostra início nem hora antiga; início sem hora. `EnviarLembretesTestCase` (9): canal ambos envia nos dois e marca; não reenvia; respeita o canal da tarefa; falha num canal marca só o outro e a próxima execução tenta só o que falhou; concluída, futuro e fora da janela ignorados; lembrete 2 independente do 1; canal sem configuração não marca; cada tarefa vai para o perfil do dono; filtro `--usuario`. Suíte `tests_e2e_crud tests_e2e_security tests_mcp_tarefas tests_notificacoes` com `-W error::DeprecationWarning` → 139 testes OK (2026-12-20 20:23).
- Banco de desenvolvimento: `lembretes` rodou sem nada a enviar (os 6 lembretes existentes são de tarefas concluídas, já enviados em maio/2026) (2026-12-20 20:23).
- Janela de 24 h confirmada por Mauricio (2026-12-20 20:38).
- Teste real local (2026-12-20 20:38–20:40): tarefa **539** "Teste lembrete" criada pelo MCP (canal WhatsApp, lembrete 1 às 20:40). Às 20:38 → nada enviado (lembrete futuro); às 20:40 → "Lembrete 1 da tarefa 539 enviado por whatsapp" (CallMeBot 200); nova execução → nada reenviado. Tarefa 539 concluída depois.
- Mauricio confirmou o recebimento e aprovou o texto (2026-12-20 20:41). Agendamento de hora em hora no PythonAnywhere fica na Tarefa 4.5.

### Tarefa 4.5 — Teste real de envio e agendamento no PythonAnywhere

- Status: PENDENTE
- Escopo: primeiro, testar localmente o envio real para Mauricio (e-mail e WhatsApp) com as credenciais atuais. Depois, configurar `NOTIF_EMAIL_REMETENTE` e `NOTIF_EMAIL_SENHA_APP` no `.env` do servidor, agendar o script no PythonAnywhere (resumo às 08:00 UTC = 05:00 em São Paulo; lembretes de hora em hora) e ligar `notifications_enabled`.
- Plano do PythonAnywhere: **pago** (Mauricio, 2026-11-26). Tarefa agendada roda no máximo de hora em hora, então o lembrete pode atrasar até 59 min; com o plano pago dá para usar uma *always-on task* (conferir a cota na aba "Tasks").
- A apikey do WhatsApp fica em texto aberto em `user.whatsapp_apikey`. Com usuário único, aceitável; registrar a decisão.
- Testes: envio real aprovado por Mauricio, local e em produção.

---

## Etapa 5 — Qualidade e dados

CONCLUÍDO em 2026-11-20 10:56 (versão 5.1.1). Evidências em `roadmap-historico.md`.

---

## Etapa 6 — MCP local de tarefas

CONCLUÍDO em 2026-12-20 18:49 (ferramenta de desenvolvimento, sem versão do app). Evidências em `roadmap-historico.md`.

---

## Etapa 7 — Migração para a Hostinger

- Status: ANDAMENTO
- Início: 2026-12-22 22:29
- Término: —

### Decisões (Mauricio, 2026-12-22)

- Sair da PythonAnywhere e ir para a **Hostinger**, por custo. Hospedagem compartilhada não roda Flask; o destino é um **VPS** (KVM 1, Ubuntu 24.04).
- **Código direto do GitHub** (branch `main`); nada de código vem da PythonAnywhere.
- **Manter os dados atuais**: o `instance/tarefas.db` de produção (fora do git) é baixado da PythonAnywhere e copiado para o VPS. As migrações (`init_db`) atualizam o banco.
- Domínio no **Registro.br**: só os registros `A` passam a apontar para o IP do VPS; o domínio não é transferido.
- A PythonAnywhere só é cancelada depois de alguns dias com o site novo estável.
- Ordem das etapas: a Tarefa 4.5 (agendamento das notificações em produção) passa a ser feita no VPS, dentro da Tarefa 7.3, e não mais na PythonAnywhere.

### Tarefa 7.1 — Arquivos de deploy

- Status: CONCLUÍDO
- Início: 2026-12-22 22:29
- Término: 2026-12-23 11:34
- Escopo: `deploy/todastarefas.service` (Gunicorn, 2 workers, `127.0.0.1:8000`), `deploy/nginx-todastarefas.conf`, `deploy/instalar.sh` (idempotente: pacotes, firewall, usuário `todastarefas`, deploy key só de leitura, clone/pull da `main`, `.venv`, `.env` com `SECRET_KEY` nova, backup + `init_db`, serviço, Nginx e crontab), `deploy/crontab.txt` (resumo às 08:00 UTC, lembretes a cada 10 min, backup diário por 30 dias) e `deploy/GUIA-HOSTINGER.md`. `gunicorn==23.0.0` no `requirements.txt`.
- Testes: `bash -n deploy/instalar.sh` ok (2026-12-22). Execução real no VPS na Tarefa 7.2.
- Validação do banco de produção (2026-12-23), cópia baixada da PythonAnywhere: `integrity_check` ok, `foreign_key_check` sem erros, senhas todas com hash, `tenant_id` preenchido e coerente com o dono, etapas sem status inválido nem ordem duplicada. Contagens: 4 usuários, 37 categorias, 494 tarefas (todas do usuário `Mauricio`, o do crontab), 279 etapas, 3402 históricos. Faltavam só `user.resumo_enviado_em` e `tarefa.notif_canal`; o `init_db()` completo, rodado numa cópia local, criou as duas sem mudar os dados, e as páginas principais abriram sem erro para os 4 usuários. No VPS, o passo 6 do `instalar.sh` deve mostrar `tarefas: 494`.

### Tarefa 7.2 — Instalação no VPS e teste pelo IP

- Status: PENDENTE
- Escopo: PR com a pasta `deploy/` para a `main`; banco baixado da PythonAnywhere para `instance/Backups/`; VPS contratado; passos 3 a 6 do guia. Conferir login, total de tarefas, edição e rodapé pelo IP.

### Tarefa 7.3 — Virada do domínio, HTTPS e notificações

- Status: PENDENTE
- Escopo: passos 7 a 9 do guia: DNS no Registro.br, Certbot, `SESSION_COOKIE_SECURE=True`, credenciais de e-mail no `.env`, resumo e lembretes conferidos em produção (absorve a Tarefa 4.5).

### Tarefa 7.4 — Desligar a PythonAnywhere

- Status: PENDENTE
- Escopo: depois de alguns dias estável, última cópia do banco, desativar Web App e Tasks, cancelar o plano. Atualizar `CLAUDE.md` e as decisões vigentes deste roadmap (hoje descrevem a PythonAnywhere).

---

## Pendências externas

- Deploy key de leitura no servidor, para o `git pull` não pedir login no GitHub (proposta, aguardando Mauricio).
