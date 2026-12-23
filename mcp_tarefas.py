"""
mcp_tarefas.py
==============
Servidor MCP local (stdio) para o Claude Code consultar, criar, alterar e concluir tarefas (Etapa 6).

Regras:
- So roda com APP_ENV=Desenvolvimento (banco instance/tarefas-desenvolvimento.db).
- Atua sempre como o usuario definido em MCP_USUARIO no .env.
- Reaproveita os helpers de routes/routes.py (validacoes, tenant_id/user_id), simulando uma
  requisicao com o usuario logado. Nenhuma regra de negocio nova aqui, exceto valores permitidos
  de prioridade/recorrencia, que na tela sao garantidos pelos <select>.
- Fora do MVP: excluir tarefa e etapas.

Uso: registrado em .mcp.json; o Claude Code inicia o processo sozinho.
Nunca escrever em stdout: o stdout e o canal do protocolo MCP.
"""

import os
import sys
from datetime import datetime

from flask_login import login_user
from sqlalchemy import func
from werkzeug.exceptions import NotFound

from models import Categoria, Tarefa, User, db
from routes.routes import (
    FUSO_SAO_PAULO,
    aplicar_dados_tarefa,
    buscar_tarefa_ou_404,
    calcular_progresso_tarefa,
    categorias_do_usuario,
    dados_tarefa_form,
    get_current_tenant_id,
    get_local_user_id,
    hoje_sao_paulo,
    montar_tarefa,
    valores_tarefa_salva,
)

PRIORIDADES = ('Muito Importante', 'Importante', 'Normal')
RECORRENCIAS = (
    'SEGUNDA', 'TERÇA', 'QUARTA', 'QUINTA', 'SEXTA', 'SÁBADO', 'DOMINGO',
    'SEGUNDA e SÁBADO', 'SEGUNDA e TERÇA', 'SEGUNDA e SEXTA', 'TERÇA e QUARTA',
    'ESPORÁDICO', 'DIÁRIO', 'MENSAL', 'ANUAL',
)
STATUS_TAREFA = ('Pendente', 'Concluída')
LIMITE_MAXIMO = 100
AMBIENTE_PERMITIDO = 'Desenvolvimento'


def verificar_ambiente(app_env, username):
    """Recusa rodar fora de Desenvolvimento ou sem usuario definido."""
    if app_env != AMBIENTE_PERMITIDO:
        raise RuntimeError(
            f'O MCP de tarefas so roda com APP_ENV={AMBIENTE_PERMITIDO} (atual: {app_env!r}).'
        )
    if not username:
        raise RuntimeError('Defina MCP_USUARIO no .env com o usuario que o MCP vai usar.')


def _fmt(valor, formato):
    return valor.strftime(formato) if valor else None


def tarefa_to_dict(tarefa, hoje=None):
    return {
        'id': tarefa.id,
        'tarefa': tarefa.tarefa,
        'comentario': tarefa.comentario or '',
        'categoria': tarefa.categoria.nome if tarefa.categoria else tarefa.categoria_legado,
        'prioridade': tarefa.prioridade,
        'recorrencia': tarefa.recorrencia,
        'status': tarefa.status,
        'data_meta': _fmt(tarefa.data_meta, '%Y-%m-%d'),
        'data_inicio': _fmt(tarefa.data_inicio, '%Y-%m-%d'),
        'hora_inicio': _fmt(tarefa.hora_inicio, '%H:%M') if tarefa.data_inicio else None,
        'data_realizado': _fmt(tarefa.data_realizado, '%Y-%m-%d'),
        'hora_fim': _fmt(tarefa.hora_fim, '%H:%M') if tarefa.data_realizado else None,
        'dias_atraso': tarefa.dias_atraso(hoje),
        'notif_canal': tarefa.notif_canal,
        'lembrete_1': _fmt(tarefa.notif_datetime_1, '%Y-%m-%dT%H:%M'),
        'lembrete_2': _fmt(tarefa.notif_datetime_2, '%Y-%m-%dT%H:%M'),
    }


class ServicoTarefasMCP:
    """Operacoes do MCP, sempre no contexto do usuario configurado."""

    def __init__(self, app, username):
        self.app = app
        self.username = username

    # ── infraestrutura ───────────────────────────────────────────

    def _contexto(self, form=None):
        """Contexto de requisicao com o usuario logado, igual ao de uma chamada pela tela."""
        ctx = self.app.test_request_context(method='POST', data=form or {})
        ctx.push()
        try:
            usuario = User.query.filter_by(username=self.username).first()
            if not usuario:
                raise RuntimeError(f'Usuário {self.username!r} (MCP_USUARIO) não existe no banco.')
            login_user(usuario)
        except Exception:
            ctx.pop()
            raise
        return ctx

    def _executar(self, funcao, form=None):
        ctx = self._contexto(form)
        try:
            return funcao()
        except NotFound:
            db.session.rollback()
            raise ValueError('Tarefa não encontrada.')
        except Exception:
            db.session.rollback()
            raise
        finally:
            ctx.pop()

    def _resolver_categoria_id(self, categoria):
        """Aceita o nome (sem diferenciar maiusculas) ou o id da categoria do usuario."""
        categorias = categorias_do_usuario()
        texto = str(categoria).strip()
        for cat in categorias:
            if str(cat.id) == texto or cat.nome.casefold() == texto.casefold():
                return str(cat.id)
        nomes = ', '.join(cat.nome for cat in categorias)
        raise ValueError(f'Categoria {texto!r} não encontrada. Categorias: {nomes}.')

    @staticmethod
    def _validar_texto_tarefa(texto):
        texto = (texto or '').strip()
        if not texto:
            raise ValueError('Informe o texto da tarefa.')
        if len(texto) > 200:
            raise ValueError('O texto da tarefa tem no máximo 200 caracteres.')
        return texto

    @staticmethod
    def _validar_opcao(valor, opcoes, nome):
        if valor not in opcoes:
            raise ValueError(f'{nome} inválida: {valor!r}. Opções: {", ".join(opcoes)}.')
        return valor

    def _gravar_com_form(self, form, acao):
        """Roda dados_tarefa_form() sobre o form montado e aplica `acao(dados)`."""
        ctx = self._contexto()
        try:
            form['categoria_id'] = self._resolver_categoria_id(form['categoria_id'])
        finally:
            ctx.pop()

        def executar():
            dados = dados_tarefa_form()
            tarefa = acao(dados)
            db.session.commit()
            return tarefa_to_dict(tarefa, hoje_sao_paulo())

        return self._executar(executar, form)

    # ── leitura ──────────────────────────────────────────────────

    def listar_categorias(self):
        def executar():
            return [{'id': c.id, 'nome': c.nome} for c in categorias_do_usuario()]
        return self._executar(executar)

    def listar_tarefas(self, status=None, busca=None, categoria=None, limite=20):
        if status:
            self._validar_opcao(status, STATUS_TAREFA, 'Status')
        limite = max(1, min(int(limite or 20), LIMITE_MAXIMO))

        def executar():
            query = Tarefa.query.join(Tarefa.categoria).filter(
                Tarefa.tenant_id == get_current_tenant_id(),
                Tarefa.user_id == get_local_user_id(),
                Categoria.tenant_id == get_current_tenant_id(),
                Categoria.user_id == get_local_user_id(),
            )
            if status:
                query = query.filter(Tarefa.status == status)
            if categoria:
                query = query.filter(func.lower(Categoria.nome) == str(categoria).strip().lower())
            if busca:
                termo = f'%{busca.strip()}%'
                query = query.filter(db.or_(
                    Tarefa.tarefa.ilike(termo),
                    func.coalesce(Tarefa.comentario, '').ilike(termo),
                ))
            total = query.count()
            # Pendentes: o que vence primeiro. Demais: o mais recente primeiro.
            ordem = Tarefa.data_meta if status == 'Pendente' else Tarefa.data_meta.desc()
            tarefas = query.order_by(ordem, Tarefa.id).limit(limite).all()
            hoje = hoje_sao_paulo()
            return {'total': total, 'exibidas': len(tarefas), 'tarefas': [tarefa_to_dict(t, hoje) for t in tarefas]}

        return self._executar(executar)

    def ver_tarefa(self, tarefa_id):
        def executar():
            tarefa = buscar_tarefa_ou_404(int(tarefa_id))
            dados = tarefa_to_dict(tarefa, hoje_sao_paulo())
            dados['progresso_etapas'] = calcular_progresso_tarefa(tarefa)
            return dados
        return self._executar(executar)

    # ── escrita ──────────────────────────────────────────────────

    def criar_tarefa(self, tarefa, data_meta, categoria, prioridade='Normal', recorrencia='ESPORÁDICO',
                     comentario='', data_inicio=None, hora_inicio=None, notif_canal=None,
                     lembrete_1=None, lembrete_2=None):
        form = {
            'tarefa': self._validar_texto_tarefa(tarefa),
            'comentario': comentario or '',
            'data_meta': data_meta or '',
            'data_inicio': data_inicio or '',
            'hora_inicio': hora_inicio or '',
            'data_realizado': '',
            'hora_fim': '',
            'prioridade': self._validar_opcao(prioridade, PRIORIDADES, 'Prioridade'),
            'recorrencia': self._validar_opcao(recorrencia, RECORRENCIAS, 'Recorrência'),
            'categoria_id': categoria,
            'notif_canal': notif_canal or '',
            'notif_datetime_1': lembrete_1 or '',
            'notif_datetime_2': lembrete_2 or '',
        }
        if not form['data_meta']:
            raise ValueError('Informe a data meta (AAAA-MM-DD).')

        def acao(dados):
            nova = montar_tarefa(dados)
            db.session.add(nova)
            db.session.flush()
            return nova

        return self._gravar_com_form(form, acao)

    def alterar_tarefa(self, tarefa_id, **campos):
        """Altera so os campos informados (None = manter; '' = limpar, nos campos opcionais)."""
        permitidos = {
            'tarefa', 'comentario', 'data_meta', 'data_inicio', 'hora_inicio', 'data_realizado', 'hora_fim',
            'prioridade', 'recorrencia', 'categoria', 'notif_canal', 'lembrete_1', 'lembrete_2',
        }
        desconhecidos = set(campos) - permitidos
        if desconhecidos:
            raise ValueError(f'Campos desconhecidos: {", ".join(sorted(desconhecidos))}.')
        alterar = {k: v for k, v in campos.items() if v is not None}
        if not alterar:
            raise ValueError('Nenhum campo para alterar.')

        def carregar():
            atual = valores_tarefa_salva(buscar_tarefa_ou_404(int(tarefa_id)))
            atual['notif_datetime_1'] = atual.pop('notif_1')
            atual['notif_datetime_2'] = atual.pop('notif_2')
            return atual

        form = self._executar(carregar)
        mapa = {'categoria': 'categoria_id', 'lembrete_1': 'notif_datetime_1', 'lembrete_2': 'notif_datetime_2'}
        for campo, valor in alterar.items():
            form[mapa.get(campo, campo)] = valor

        form['tarefa'] = self._validar_texto_tarefa(form['tarefa'])
        self._validar_opcao(form['prioridade'], PRIORIDADES, 'Prioridade')
        self._validar_opcao(form['recorrencia'], RECORRENCIAS, 'Recorrência')
        if not form['data_meta']:
            raise ValueError('A data meta é obrigatória.')
        form['categoria_id'] = str(form['categoria_id'])

        def acao(dados):
            tarefa = buscar_tarefa_ou_404(int(tarefa_id))
            aplicar_dados_tarefa(tarefa, dados)
            return tarefa

        return self._gravar_com_form(form, acao)

    def concluir_tarefa(self, tarefa_id):
        """Mesma regra do botao Concluir (marcar_concluida): realizado = hoje e hora fim = agora, se vazia."""
        def executar():
            tarefa = buscar_tarefa_ou_404(int(tarefa_id))
            tarefa.status = 'Concluída'
            agora = datetime.now(FUSO_SAO_PAULO)
            tarefa.data_realizado = agora.date()
            if not tarefa.hora_fim:
                tarefa.hora_fim = agora.time().replace(second=0, microsecond=0)
            db.session.commit()
            return tarefa_to_dict(tarefa, hoje_sao_paulo())
        return self._executar(executar)


# ══════════════════════════════════════════════════════════════════
# SERVIDOR MCP
# ══════════════════════════════════════════════════════════════════

def criar_servidor(servico):
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    def chamar(metodo, *args, **kwargs):
        # Erros de validacao viram ToolError para a mensagem chegar ao Claude
        # (no mcp 2.x, outras excecoes chegam so como 'Error executing tool').
        try:
            return metodo(*args, **kwargs)
        except (ValueError, RuntimeError) as erro:
            raise ToolError(str(erro)) from erro

    servidor = MCPServer(
        name='tarefas-local',
        instructions=(
            'Tarefas do Mauricio no Controle de Tarefas (banco de DESENVOLVIMENTO, local). '
            'Datas em AAAA-MM-DD, horas em HH:MM, lembretes em AAAA-MM-DDTHH:MM, horário de São Paulo. '
            'Status: Pendente ou Concluída. Não há ferramenta para excluir.'
        ),
    )

    @servidor.tool()
    def listar_categorias() -> list[dict]:
        """Lista as categorias do usuário (id e nome)."""
        return chamar(servico.listar_categorias)

    @servidor.tool()
    def listar_tarefas(status: str | None = None, busca: str | None = None,
                       categoria: str | None = None, limite: int = 20) -> dict:
        """Lista tarefas. status: 'Pendente' ou 'Concluída'. busca: texto no título/comentário.
        Pendentes vêm pela meta mais próxima; as demais, pela mais recente. limite: até 100."""
        return chamar(servico.listar_tarefas, status=status, busca=busca, categoria=categoria, limite=limite)

    @servidor.tool()
    def ver_tarefa(tarefa_id: int) -> dict:
        """Mostra uma tarefa, com o progresso das etapas."""
        return chamar(servico.ver_tarefa, tarefa_id)

    @servidor.tool()
    def criar_tarefa(tarefa: str, data_meta: str, categoria: str, prioridade: str = 'Normal',
                     recorrencia: str = 'ESPORÁDICO', comentario: str = '', data_inicio: str | None = None,
                     hora_inicio: str | None = None, notif_canal: str | None = None,
                     lembrete_1: str | None = None, lembrete_2: str | None = None) -> dict:
        """Cria uma tarefa pendente.
        data_meta obrigatória (AAAA-MM-DD). categoria: nome ou id.
        prioridade: 'Muito Importante', 'Importante' ou 'Normal'.
        recorrencia: SEGUNDA, TERÇA, QUARTA, QUINTA, SEXTA, SÁBADO, DOMINGO, 'SEGUNDA e SÁBADO',
        'SEGUNDA e TERÇA', 'SEGUNDA e SEXTA', 'TERÇA e QUARTA', ESPORÁDICO, DIÁRIO, MENSAL ou ANUAL.
        data_inicio não pode ser depois da meta. notif_canal: email, whatsapp ou ambos (padrão).
        lembrete_1/lembrete_2: AAAA-MM-DDTHH:MM."""
        return chamar(servico.criar_tarefa,
            tarefa=tarefa, data_meta=data_meta, categoria=categoria, prioridade=prioridade,
            recorrencia=recorrencia, comentario=comentario, data_inicio=data_inicio,
            hora_inicio=hora_inicio, notif_canal=notif_canal, lembrete_1=lembrete_1, lembrete_2=lembrete_2,
        )

    @servidor.tool()
    def alterar_tarefa(tarefa_id: int, tarefa: str | None = None, comentario: str | None = None,
                       data_meta: str | None = None, data_inicio: str | None = None,
                       hora_inicio: str | None = None, data_realizado: str | None = None,
                       hora_fim: str | None = None, prioridade: str | None = None,
                       recorrencia: str | None = None, categoria: str | None = None,
                       notif_canal: str | None = None, lembrete_1: str | None = None,
                       lembrete_2: str | None = None) -> dict:
        """Altera só os campos informados; os omitidos ficam como estão (inclusive lembretes).
        Para limpar um campo opcional, envie string vazia. Preencher data_realizado conclui a tarefa;
        limpá-la volta para Pendente. Mesmos formatos e opções de criar_tarefa."""
        return chamar(servico.alterar_tarefa,
            tarefa_id, tarefa=tarefa, comentario=comentario, data_meta=data_meta, data_inicio=data_inicio,
            hora_inicio=hora_inicio, data_realizado=data_realizado, hora_fim=hora_fim, prioridade=prioridade,
            recorrencia=recorrencia, categoria=categoria, notif_canal=notif_canal,
            lembrete_1=lembrete_1, lembrete_2=lembrete_2,
        )

    @servidor.tool()
    def concluir_tarefa(tarefa_id: int) -> dict:
        """Conclui a tarefa como o botão Concluir: realizado = hoje e hora fim = agora (se vazia)."""
        return chamar(servico.concluir_tarefa, tarefa_id)

    return servidor


def main():
    # Importar app.py carrega o .env e exige SECRET_KEY.
    from app import app

    username = os.environ.get('MCP_USUARIO', '').strip()
    try:
        verificar_ambiente(app.config.get('APP_ENV'), username)
    except RuntimeError as erro:
        print(str(erro), file=sys.stderr)
        sys.exit(1)

    criar_servidor(ServicoTarefasMCP(app, username)).run('stdio')


if __name__ == '__main__':
    main()
