"""Testes do MCP local de tarefas (Etapa 6). Usam create_test_app(), sem importar app.py."""

from datetime import date, datetime, time
import tempfile
import unittest
from pathlib import Path

from werkzeug.security import generate_password_hash

from mcp_tarefas import ServicoTarefasMCP, verificar_ambiente
from models import Categoria, Tarefa, Tenant, User, db
from tests_e2e_crud import create_test_app


class ServicoTarefasMCPTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_test_app(Path(self.temp_dir.name) / 'mcp.db')
        self.app_context = self.app.app_context()
        self.app_context.push()
        db.create_all()

        self.tarefa_id, self.categoria_id = self._criar_usuario('mauricio')
        self.tarefa_outro_id, _ = self._criar_usuario('outro')
        self.servico = ServicoTarefasMCP(self.app, 'mauricio')

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.app_context.pop()
        self.temp_dir.cleanup()

    def _criar_usuario(self, username):
        tenant = Tenant(nome=username, slug=username)
        db.session.add(tenant)
        db.session.flush()
        user = User(username=username, password=generate_password_hash('SenhaForte!123'), tenant_id=tenant.id)
        db.session.add(user)
        db.session.flush()
        categoria = Categoria(nome='Trabalho', cor='primary', tenant_id=tenant.id, user_id=user.id)
        db.session.add(Categoria(nome='Casa', cor='warning', tenant_id=tenant.id, user_id=user.id))
        db.session.add(categoria)
        db.session.flush()
        tarefa = Tarefa(
            tarefa=f'Tarefa de {username}', comentario='original', data_meta=date(2026, 12, 30),
            prioridade='Normal', recorrencia='ESPORÁDICO', categoria_legado='Trabalho',
            categoria_id=categoria.id, status='Pendente', tenant_id=tenant.id, user_id=user.id,
            notif_canal='email', notif_datetime_1=datetime(2026, 12, 29, 5, 0), notif_email_enviada_1=True,
        )
        db.session.add(tarefa)
        db.session.commit()
        return tarefa.id, categoria.id

    def _recarregar(self, tarefa_id):
        db.session.expire_all()
        return db.session.get(Tarefa, tarefa_id)

    # ── leitura ──────────────────────────────────────────────────

    def test_listar_so_mostra_tarefas_do_usuario(self):
        resultado = self.servico.listar_tarefas()
        self.assertEqual(resultado['total'], 1)
        self.assertEqual(resultado['tarefas'][0]['tarefa'], 'Tarefa de mauricio')

    def test_listar_filtra_status_busca_e_categoria(self):
        self.servico.criar_tarefa(tarefa='Comprar tinta', data_meta='2026-12-25', categoria='Casa')
        self.assertEqual(self.servico.listar_tarefas(busca='tinta')['total'], 1)
        self.assertEqual(self.servico.listar_tarefas(categoria='casa')['total'], 1)
        self.assertEqual(self.servico.listar_tarefas(status='Concluída')['total'], 0)
        pendentes = self.servico.listar_tarefas(status='Pendente')
        self.assertEqual([t['data_meta'] for t in pendentes['tarefas']], ['2026-12-25', '2026-12-30'])
        with self.assertRaises(ValueError):
            self.servico.listar_tarefas(status='Feita')

    def test_listar_categorias_do_usuario(self):
        nomes = sorted(c['nome'] for c in self.servico.listar_categorias())
        self.assertEqual(nomes, ['Casa', 'Trabalho'])

    def test_nao_ve_nem_altera_tarefa_de_outro_usuario(self):
        with self.assertRaisesRegex(ValueError, 'não encontrada'):
            self.servico.ver_tarefa(self.tarefa_outro_id)
        with self.assertRaisesRegex(ValueError, 'não encontrada'):
            self.servico.alterar_tarefa(self.tarefa_outro_id, tarefa='Invadida')
        with self.assertRaisesRegex(ValueError, 'não encontrada'):
            self.servico.concluir_tarefa(self.tarefa_outro_id)
        outra = self._recarregar(self.tarefa_outro_id)
        self.assertEqual(outra.tarefa, 'Tarefa de outro')
        self.assertEqual(outra.status, 'Pendente')

    # ── criar ────────────────────────────────────────────────────

    def test_criar_tarefa_grava_campos_e_categoria_legado(self):
        criada = self.servico.criar_tarefa(
            tarefa='Revisar contrato', data_meta='2026-12-28', categoria='trabalho', prioridade='Importante',
            data_inicio='2026-12-22', hora_inicio='09:30', notif_canal='whatsapp', lembrete_1='2026-12-27T05:00',
        )
        tarefa = self._recarregar(criada['id'])
        self.assertEqual(tarefa.status, 'Pendente')
        self.assertEqual(tarefa.categoria_id, self.categoria_id)
        self.assertEqual(tarefa.categoria_legado, 'Trabalho')
        self.assertEqual(tarefa.data_inicio, date(2026, 12, 22))
        self.assertEqual(tarefa.hora_inicio, time(9, 30))
        self.assertEqual(tarefa.notif_canal, 'whatsapp')
        self.assertEqual(tarefa.notif_datetime_1, datetime(2026, 12, 27, 5, 0))
        self.assertEqual(tarefa.recorrencia, 'ESPORÁDICO')
        self.assertEqual(tarefa.user_id, db.session.get(User, tarefa.user_id).id)
        self.assertEqual(db.session.get(User, tarefa.user_id).username, 'mauricio')

    def test_criar_recusa_dados_invalidos_sem_gravar(self):
        casos = [
            dict(tarefa='', data_meta='2026-12-28', categoria='Trabalho'),
            dict(tarefa='X', data_meta='', categoria='Trabalho'),
            dict(tarefa='X', data_meta='28/12/2026', categoria='Trabalho'),
            dict(tarefa='X', data_meta='2026-12-28', categoria='Inexistente'),
            dict(tarefa='X', data_meta='2026-12-28', categoria='Trabalho', prioridade='Urgente'),
            dict(tarefa='X', data_meta='2026-12-28', categoria='Trabalho', recorrencia='Nunca'),
            dict(tarefa='X', data_meta='2026-12-28', categoria='Trabalho', data_inicio='2026-12-29'),
            dict(tarefa='X', data_meta='2026-12-28', categoria='Trabalho', notif_canal='sms'),
        ]
        for caso in casos:
            with self.subTest(caso=caso), self.assertRaises(ValueError):
                self.servico.criar_tarefa(**caso)
        self.assertEqual(Tarefa.query.count(), 2)

    def test_criar_nao_usa_categoria_de_outro_usuario(self):
        categoria_outro = Categoria.query.filter(
            Categoria.user_id != self._recarregar(self.tarefa_id).user_id
        ).first()
        with self.assertRaises(ValueError):
            self.servico.criar_tarefa(tarefa='X', data_meta='2026-12-28', categoria=str(categoria_outro.id))

    # ── alterar ──────────────────────────────────────────────────

    def test_alterar_muda_so_os_campos_informados(self):
        self.servico.alterar_tarefa(self.tarefa_id, prioridade='Muito Importante')
        tarefa = self._recarregar(self.tarefa_id)
        self.assertEqual(tarefa.prioridade, 'Muito Importante')
        self.assertEqual(tarefa.comentario, 'original')
        self.assertEqual(tarefa.notif_canal, 'email')
        self.assertEqual(tarefa.notif_datetime_1, datetime(2026, 12, 29, 5, 0))
        self.assertTrue(tarefa.notif_email_enviada_1, 'lembrete sem mudança mantém o "enviado"')

    def test_alterar_categoria_por_nome_e_limpar_campo_opcional(self):
        self.servico.alterar_tarefa(self.tarefa_id, categoria='Casa', comentario='', lembrete_1='')
        tarefa = self._recarregar(self.tarefa_id)
        self.assertEqual(tarefa.categoria.nome, 'Casa')
        self.assertEqual(tarefa.categoria_legado, 'Casa')
        self.assertEqual(tarefa.comentario, '')
        self.assertIsNone(tarefa.notif_datetime_1)

    def test_alterar_lembrete_volta_a_nao_enviado(self):
        self.servico.alterar_tarefa(self.tarefa_id, lembrete_1='2026-12-30T05:00')
        tarefa = self._recarregar(self.tarefa_id)
        self.assertFalse(tarefa.notif_email_enviada_1)

    def test_alterar_recusa_invalido_sem_gravar(self):
        with self.assertRaises(ValueError):
            self.servico.alterar_tarefa(self.tarefa_id, data_inicio='2027-01-05')  # depois da meta
        with self.assertRaises(ValueError):
            self.servico.alterar_tarefa(self.tarefa_id)
        with self.assertRaises(ValueError):
            self.servico.alterar_tarefa(self.tarefa_id, campo_estranho='x')
        tarefa = self._recarregar(self.tarefa_id)
        self.assertIsNone(tarefa.data_inicio)

    def test_alterar_data_realizado_conclui_e_limpar_reabre(self):
        self.servico.alterar_tarefa(self.tarefa_id, data_realizado='2026-12-20', hora_fim='18:00')
        self.assertEqual(self._recarregar(self.tarefa_id).status, 'Concluída')
        self.servico.alterar_tarefa(self.tarefa_id, data_realizado='', hora_fim='')
        self.assertEqual(self._recarregar(self.tarefa_id).status, 'Pendente')

    # ── concluir ─────────────────────────────────────────────────

    def test_concluir_grava_realizado_e_hora_fim(self):
        resultado = self.servico.concluir_tarefa(self.tarefa_id)
        tarefa = self._recarregar(self.tarefa_id)
        self.assertEqual(resultado['status'], 'Concluída')
        self.assertEqual(tarefa.status, 'Concluída')
        self.assertIsNotNone(tarefa.data_realizado)
        self.assertIsNotNone(tarefa.hora_fim)

    # ── configuração ─────────────────────────────────────────────

    def test_usuario_inexistente_e_recusado(self):
        with self.assertRaisesRegex(RuntimeError, 'não existe'):
            ServicoTarefasMCP(self.app, 'fantasma').listar_tarefas()


class VerificarAmbienteTestCase(unittest.TestCase):
    def test_recusa_fora_de_desenvolvimento(self):
        for ambiente in ('Producao', None, ''):
            with self.subTest(ambiente=ambiente), self.assertRaises(RuntimeError):
                verificar_ambiente(ambiente, 'mauricio')

    def test_recusa_sem_usuario(self):
        with self.assertRaises(RuntimeError):
            verificar_ambiente('Desenvolvimento', '')

    def test_aceita_desenvolvimento_com_usuario(self):
        verificar_ambiente('Desenvolvimento', 'mauricio')


if __name__ == '__main__':
    unittest.main()
