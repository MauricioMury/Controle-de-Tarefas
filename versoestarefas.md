# Versões — Controle de Tarefas

Registro das versões publicadas em produção (`todastarefas.com.br`), no formato [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e com [Versionamento Semântico](https://semver.org/lang/pt-BR/).

Os detalhes de implementação e os testes de cada item ficam em `ai-context/local/roadmap-historico.md`, na etapa indicada.

## Regras

- Formato `MAIOR.MENOR.CORREÇÃO`:
  - **MAIOR**: quebra de compatibilidade. Exemplos: troca de stack, ou migração de banco que exija ação manual além de rodar o app.
  - **MENOR**: funcionalidade nova compatível, inclusive coluna nova adicionada por `local_migrations.py`.
  - **CORREÇÃO**: correção de defeito sem funcionalidade nova.
- Durante o desenvolvimento, os itens entram em **Não lançado**. No PR `Desenvolvimento` → `main`, essa seção recebe o número e a data, e `APP_VERSION` em `app.py` é atualizado para o mesmo número.
- Depois do merge, a `main` recebe a tag `vX.Y.Z`. O `git push --tags` é do Mauricio.
- Seções por versão: **Adicionado**, **Alterado**, **Corrigido**, **Removido**. Cada item indica a etapa do roadmap.
- Depois do reload no PythonAnywhere, confira no rodapé do site se a versão exibida é a publicada.

---

## [Não lançado]

---

## [5.2.0] — 2026-12-23

### Adicionado

- Notificações de volta no cadastro e na edição da tarefa: canal por tarefa (e-mail, WhatsApp ou ambos) e dois lembretes com atalhos "No início", "Véspera da meta" e "No dia da meta" (05:00). Aviso quando o canal não está configurado no perfil. Duplicar copia o canal, não os lembretes. Migração automática: coluna `notif_canal` (tarefas existentes ficam com "ambos"). (Etapa 4)
- Resumo da manhã por WhatsApp (CallMeBot), com o e-mail como plano B: tarefas de hoje, atrasadas (total, a mais antiga e as 5 mais importantes) e total dos próximos 7 dias. Comando `python enviar_notificacoes.py resumo --usuario <nome>` (`--previa` só mostra a mensagem), para agendar às 05:00 de São Paulo. Não repete no mesmo dia. Migração automática: coluna `user.resumo_enviado_em`. Logs de envio sem número, e-mail ou apikey. (Etapa 4)
- Disparo dos lembretes por tarefa: `python enviar_notificacoes.py lembretes` (agendar de hora em hora) envia os lembretes 1 e 2 vencidos de tarefas pendentes pelos canais da tarefa e marca o envio por canal; o canal que falhou é tentado de novo, até 24 h depois do horário do lembrete. Texto com 🎯 Meta e ▶️ Início. (Etapa 4)
- Deploy em VPS (Hostinger), para sair da PythonAnywhere: pasta `deploy/` com o serviço systemd (Gunicorn), a configuração do Nginx, o script `instalar.sh` (instala e, nas execuções seguintes, publica a `main` com backup e migração do banco), o crontab (resumo às 05:00, lembretes a cada 10 min e backup diário do banco por 30 dias) e o guia `GUIA-HOSTINGER.md`. Dependência nova: `gunicorn`. O app não muda. (Etapa 7)
- Ferramenta de desenvolvimento, fora do app publicado: servidor MCP local (`mcp_tarefas.py`) para o Claude Code listar, ver, criar, alterar e concluir tarefas no banco de desenvolvimento. Só roda com `APP_ENV=Desenvolvimento`; dependência em `requirements-mcp.txt`. (Etapa 6)

### Alterado

- Minhas Tarefas filtra em tempo real e sem recarregar a página: a busca pesquisa enquanto se digita, e categoria, prioridade, status e data filtram assim que são escolhidos. O botão "Filtrar" saiu. (Fora do roadmap)

### Corrigido

- A busca ao digitar de Minhas Tarefas nunca funcionava: faltava um `;` no script da página, e o erro impedia o script de rodar. (Fora do roadmap)
- Editar uma tarefa apagava os lembretes dela; lembrete com data inválida era descartado sem aviso. (Etapa 4)
- Quando o cadastro ou a edição recusa os dados, a tela volta com o que foi digitado; antes, o cadastro voltava vazio (e a duplicação deixava de copiar as etapas) e a edição descartava as alterações. (Etapa 4)

---

## [5.1.1] — 2026-11-20

### Corrigido

- Tarefa com status e recorrência de acentuação corrompida (ex.: `ConcluÃ\xadda`) não aparecia no filtro "Concluída". Migração automática corrige os valores gravados assim. (Etapa 5)
- Iniciar e concluir etapa preenchem a hora de início e a hora de fim com a hora de São Paulo; antes, gravavam a hora UTC (3 h à frente). (Etapa 5)

### Alterado

- Datas internas em UTC geradas sem `datetime.utcnow()`, obsoleto no Python 3.12; mesmo formato gravado no banco. (Etapa 5)

---

## [5.1.0] — 2026-11-20

### Adicionado

- Data de criação da tarefa, no horário de São Paulo, em Minhas Tarefas, na edição e nos cartões do Calendário. (Etapa 3)
- Data de início (opcional) com a hora de início; cada hora passa a pertencer à sua data: Hora Início à data de início e Hora Fim à data realizado. A data meta fica sem hora. Tarefas pendentes sem data de início mostram o aviso "Sem data de início". Migração automática: coluna `data_inicio` e `hora_inicio` opcional (reconstrução da tabela `tarefa`; fazer backup antes). (Etapa 3)
- Atraso em relação à meta: "com X dias de atraso" nas tarefas concluídas depois da meta (Minhas Tarefas e Calendário) e "atrasada há X dias" nas pendentes em Minhas Tarefas. (Etapa 3)
- Calendário: seletor "Ver por: Meta | Início | Criação", guardado na URL junto com os filtros. No modo Início, arrastar muda a data de início (sem passar da meta); no modo Criação, arrastar fica desativado. (Etapa 3)
- A data de início não pode ser posterior à meta, nem no formulário nem ao arrastar no Calendário. (Etapa 3)

### Corrigido

- Concluir tarefa grava a data e a hora de São Paulo; antes, depois das 21:00 gravava o dia seguinte (UTC). (Etapa 3)

---

## [5.0.2] — 2026-11-20

### Corrigido

- Navegação: cadastrar, editar, duplicar, concluir e excluir tarefa (e editar etapa) voltam para a tela de origem, como o Calendário, em vez de sempre irem para Minhas Tarefas. Só caminhos internos são aceitos como retorno. (Etapa 2)
- Calendário: filtros, mês e dia selecionado ficam na URL e são restaurados ao voltar, ao atualizar a página ou pelo botão Voltar do navegador. (Etapa 2)
- Duplicar tarefa não deixa mais Minhas Tarefas filtrada pela prioridade da tarefa duplicada. (Etapa 2)
- Edição de tarefa com erro de validação (ex.: hora fim antes da hora início) mostra a mensagem na tela em vez de cair em erro. (Etapa 2)

---

## [5.0.1] — 2026-11-20

### Adicionado

- Versão da aplicação (`APP_VERSION`) exibida no rodapé, substituindo o texto fixo "V4".

### Corrigido

- Minhas Tarefas: trocar itens por página ou aplicar filtro volta para a página 1, em vez de mostrar uma lista vazia; página além do total mostra a última; itens por página só aceita 5, 10, 20, 50 ou 100 (antes, `per_page=0` gerava erro). Paginação feita no banco. (Etapa 1)
- Início: os indicadores (Total, Pendentes, Concluídas, Alta Prioridade, Hoje) ignoravam parte das tarefas por herdar os filtros de Minhas Tarefas, e abrir o Início trocava esses filtros. Agora são calculados no servidor, sem tocar nos filtros, e "Hoje" usa a data de São Paulo, não mais a de UTC. (Etapa 1)

---

## [5.0.0] — 2026-07-28

Primeira versão em produção (`todastarefas.com.br`). Marco inicial do versionamento semântico; corresponde à "V5" de `ai-context/mapa_projetoV5.md`.

### Adicionado

- Etapas de execução vinculadas a tarefas: ordem, status próprio (Criada, Iniciada, Pausada, Concluída), progresso da tarefa e histórico de ações.
- Duplicação de tarefa copiando as etapas.
- Etapas no Calendário pela data planejada.
- Testes locais de CRUD, segurança (IDOR) e renderização.

### Corrigido

- Renderização do cadastro de tarefa quando há erro de validação.
