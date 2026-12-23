"""Testes do resumo diario (Etapa 4, Tarefa 4.3). Envio simulado: sem SMTP nem HTTP real."""

import sqlite3
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest import mock

from werkzeug.security import generate_password_hash

import notificacoes
from enviar_notificacoes import (
    ENVIADO_EMAIL, ENVIADO_WHATSAPP, FALHOU, JA_ENVIADO, enviar_lembretes, enviar_resumo,
)
from local_migrations import run_local_migrations
from models import Categoria, Tarefa, Tenant, User, db
from tests_e2e_crud import create_test_app

HOJE = date(2026, 12, 20)  # domingo


class FakeTarefa:
    """Tarefa sem banco, para testar a montagem do texto."""

    _proximo_id = 1

    def __init__(self, tarefa, data_meta, prioridade='Normal', data_inicio=None, hora_inicio=None):
        self.id = FakeTarefa._proximo_id
        FakeTarefa._proximo_id += 1
        self.tarefa = tarefa
        self.data_meta = data_meta
        self.prioridade = prioridade
        self.data_inicio = data_inicio
        self.hora_inicio = hora_inicio
        self.data_realizado = None

    dias_atraso = Tarefa.dias_atraso


class MontarResumoDiarioTestCase(unittest.TestCase):
    def montar(self, tarefas, **kwargs):
        return notificacoes.montar_resumo_diario('Mauricio', HOJE, tarefas, **kwargs)

    def test_cabecalho_e_assunto(self):
        assunto, texto = self.montar([FakeTarefa('A', HOJE)])
        self.assertEqual(assunto, '☀️ Resumo do dia — 20/12')
        self.assertTrue(texto.startswith('☀️ Bom dia, Mauricio — domingo, 20/12'))
        self.assertTrue(texto.endswith('Controle de Tarefas'))

    def test_hoje_pela_hora_de_inicio_e_prioridade(self):
        tarefas = [
            FakeTarefa('Normal sem hora', HOJE),
            FakeTarefa('Urgente sem hora', HOJE, 'Muito Importante'),
            FakeTarefa('Reunião', HOJE + timedelta(days=3), data_inicio=HOJE, hora_inicio=time(9, 0)),
            FakeTarefa('Hora de outro dia', HOJE, data_inicio=HOJE - timedelta(days=1), hora_inicio=time(7, 0)),
        ]
        _, texto = self.montar(tarefas)
        linhas = texto.split('\n')
        inicio = linhas.index('📌 Hoje (4)')
        self.assertEqual(linhas[inicio + 1], '• 09:00 Reunião')
        self.assertEqual(linhas[inicio + 2], '• Urgente sem hora — Muito Importante')
        # Hora de inicio de outro dia nao aparece.
        self.assertIn('• Hora de outro dia', linhas)
        self.assertNotIn('07:00', texto)
        # Tarefa com inicio hoje nao conta nos proximos 7 dias.
        self.assertNotIn('Próximos 7 dias', texto)

    def test_atrasadas_total_mais_antiga_e_as_5_mais_importantes(self):
        tarefas = [FakeTarefa(f'Normal {i}', HOJE - timedelta(days=i)) for i in range(1, 8)]
        tarefas.append(FakeTarefa('Importante recente', HOJE - timedelta(days=1), 'Importante'))
        tarefas.append(FakeTarefa('Urgente', HOJE - timedelta(days=2), 'Muito Importante'))
        _, texto = self.montar(tarefas)
        linhas = texto.split('\n')
        inicio = linhas.index('⚠️ Atrasadas: 9 (mais antiga: 7 dias)')
        self.assertEqual(linhas[inicio + 1:inicio + 7], [
            '• Urgente (2 d) — Muito Importante',
            '• Importante recente (1 d) — Importante',
            '• Normal 7 (7 d)',
            '• Normal 6 (6 d)',
            '• Normal 5 (5 d)',
            '  … e mais 4',
        ])
        self.assertIn('📌 Hoje: nenhuma tarefa', linhas)

    def test_proximos_7_dias(self):
        tarefas = [
            FakeTarefa('Amanhã', HOJE + timedelta(days=1)),
            FakeTarefa('Daqui a 7', HOJE + timedelta(days=7)),
            FakeTarefa('Daqui a 8', HOJE + timedelta(days=8)),
        ]
        _, texto = self.montar(tarefas)
        self.assertIn('📅 Próximos 7 dias: 2', texto)
        self.assertNotIn('Amanhã', texto)

    def test_limite_de_hoje_e_titulo_longo(self):
        tarefas = [FakeTarefa(f'Tarefa {i:02d}', HOJE) for i in range(12)]
        tarefas.append(FakeTarefa('X' * 80, HOJE, 'Muito Importante'))
        _, texto = self.montar(tarefas)
        self.assertIn('📌 Hoje (13)', texto)
        self.assertIn('• ' + 'X' * 59 + '… — Muito Importante', texto)
        self.assertIn('  … e mais 3', texto)

    def test_sem_pendentes(self):
        _, texto = self.montar([])
        self.assertIn('Nenhuma tarefa pendente. 🎉', texto)
        self.assertNotIn('Hoje', texto)


class BancoNotificacoesTestCase(unittest.TestCase):
    """Base: banco temporario com usuarios, categoria e tarefas."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_test_app(Path(self.temp_dir.name) / 'notif.db')
        self.app_context = self.app.app_context()
        self.app_context.push()
        db.create_all()
        self.whatsapp = mock.Mock(return_value=True)
        self.email = mock.Mock(return_value=True)

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.app_context.pop()
        self.temp_dir.cleanup()

    def _criar_usuario(self, username, whatsapp=False, email=False, numero='+5521999999999'):
        tenant = Tenant(nome=username, slug=username)
        db.session.add(tenant)
        db.session.flush()
        user = User(
            username=username, password=generate_password_hash('SenhaForte!123'), tenant_id=tenant.id,
            whatsapp_numero=numero if whatsapp else None,
            whatsapp_apikey='123456' if whatsapp else None,
            email_notif=f'{username}@example.com' if email else None,
        )
        db.session.add(user)
        db.session.flush()
        categoria = Categoria(nome='Trabalho', cor='primary', tenant_id=tenant.id, user_id=user.id)
        db.session.add(categoria)
        db.session.flush()
        user._categoria = categoria
        return user

    def _criar_tarefa(self, user, titulo, meta, status='Pendente', realizado=None, **campos):
        tarefa = Tarefa(
            tarefa=titulo, data_meta=meta, data_realizado=realizado, prioridade='Normal',
            recorrencia='ESPORÁDICO', categoria_legado='Trabalho', categoria_id=user._categoria.id,
            status=status, tenant_id=user.tenant_id, user_id=user.id, **campos,
        )
        db.session.add(tarefa)
        db.session.flush()
        return tarefa


class EnviarResumoTestCase(BancoNotificacoesTestCase):
    def setUp(self):
        super().setUp()
        self.user = self._criar_usuario('mauricio', whatsapp=True, email=True)
        outro = self._criar_usuario('outro', whatsapp=True, email=True)
        self._criar_tarefa(self.user, 'Minha de hoje', HOJE)
        self._criar_tarefa(self.user, 'Minha concluída', HOJE, status='Concluída', realizado=HOJE)
        self._criar_tarefa(outro, 'Tarefa do outro', HOJE)
        db.session.commit()

    def enviar(self, **kwargs):
        return enviar_resumo(self.user, HOJE, enviar_whatsapp=self.whatsapp, enviar_email=self.email, **kwargs)

    def test_envia_por_whatsapp_so_as_pendentes_do_usuario(self):
        self.assertEqual(self.enviar(), ENVIADO_WHATSAPP)
        numero, apikey, texto = self.whatsapp.call_args.args
        self.assertEqual((numero, apikey), ('+5521999999999', '123456'))
        self.assertIn('📌 Hoje (1)', texto)
        self.assertIn('Minha de hoje', texto)
        self.assertNotIn('Minha concluída', texto)
        self.assertNotIn('Tarefa do outro', texto)
        self.email.assert_not_called()
        self.assertEqual(db.session.get(User, self.user.id).resumo_enviado_em, HOJE)

    def test_nao_repete_no_mesmo_dia_e_forcar_reenvia(self):
        self.enviar()
        self.whatsapp.reset_mock()
        self.assertEqual(self.enviar(), JA_ENVIADO)
        self.whatsapp.assert_not_called()
        self.email.assert_not_called()
        self.assertEqual(self.enviar(forcar=True), ENVIADO_WHATSAPP)
        self.whatsapp.assert_called_once()

    def test_dia_seguinte_envia_de_novo(self):
        self.user.resumo_enviado_em = HOJE - timedelta(days=1)
        db.session.commit()
        self.assertEqual(self.enviar(), ENVIADO_WHATSAPP)

    def test_whatsapp_falha_vai_por_email(self):
        self.whatsapp.return_value = False
        self.assertEqual(self.enviar(), ENVIADO_EMAIL)
        destinatario, assunto, texto = self.email.call_args.args
        self.assertEqual(destinatario, 'mauricio@example.com')
        self.assertEqual(assunto, '☀️ Resumo do dia — 20/12')
        self.assertIn('Minha de hoje', texto)
        self.assertEqual(self.user.resumo_enviado_em, HOJE)

    def test_sem_whatsapp_no_perfil_vai_por_email(self):
        self.user.whatsapp_apikey = None
        db.session.commit()
        self.assertEqual(self.enviar(), ENVIADO_EMAIL)
        self.whatsapp.assert_not_called()

    def test_os_dois_falham_nao_marca_enviado(self):
        self.whatsapp.return_value = False
        self.email.return_value = False
        self.assertEqual(self.enviar(), FALHOU)
        self.assertIsNone(db.session.get(User, self.user.id).resumo_enviado_em)

    def test_sem_canal_configurado_falha(self):
        self.user.whatsapp_numero = None
        self.user.email_notif = None
        db.session.commit()
        self.assertEqual(self.enviar(), FALHOU)
        self.whatsapp.assert_not_called()
        self.email.assert_not_called()


AGORA = datetime(2026, 12, 20, 9, 30)  # Sao Paulo, sem fuso


class MontarNotificacaoTestCase(BancoNotificacoesTestCase):
    def setUp(self):
        super().setUp()
        self.user = self._criar_usuario('mauricio')

    def test_com_inicio_e_hora(self):
        tarefa = self._criar_tarefa(
            self.user, 'Reunião', date(2026, 12, 22), data_inicio=date(2026, 12, 21),
            hora_inicio=time(9, 0), comentario='Levar relatório')
        assunto, texto = notificacoes.montar_notificacao(tarefa)
        self.assertEqual(assunto, '🔔 Lembrete: Reunião')
        self.assertIn('🎯 Meta: 22/12/2026', texto)
        self.assertIn('▶️ Início: 21/12/2026 às 09:00', texto)
        self.assertIn('🏷️ Categoria: Trabalho', texto)
        self.assertIn('⚡ Prioridade: Normal', texto)
        self.assertIn('💬 Levar relatório', texto)

    def test_sem_data_de_inicio_nao_mostra_inicio_nem_hora_antiga(self):
        tarefa = self._criar_tarefa(self.user, 'Pagar conta', date(2026, 12, 22), hora_inicio=time(7, 0))
        _, texto = notificacoes.montar_notificacao(tarefa)
        self.assertIn('🎯 Meta: 22/12/2026', texto)
        self.assertNotIn('Início', texto)
        self.assertNotIn('07:00', texto)

    def test_inicio_sem_hora(self):
        tarefa = self._criar_tarefa(self.user, 'Ler', date(2026, 12, 22), data_inicio=date(2026, 12, 21))
        _, texto = notificacoes.montar_notificacao(tarefa)
        self.assertIn('▶️ Início: 21/12/2026\n', texto)


class EnviarLembretesTestCase(BancoNotificacoesTestCase):
    def setUp(self):
        super().setUp()
        self.user = self._criar_usuario('mauricio', whatsapp=True, email=True)

    def tarefa(self, titulo='Com lembrete', **campos):
        tarefa = self._criar_tarefa(self.user, titulo, date(2026, 12, 21), **campos)
        db.session.commit()
        return tarefa

    def enviar(self, agora=AGORA, user=None):
        return enviar_lembretes(agora, user, enviar_whatsapp=self.whatsapp, enviar_email=self.email)

    def test_vencido_canal_ambos_envia_nos_dois_e_marca(self):
        tarefa = self.tarefa(notif_datetime_1=AGORA - timedelta(minutes=30))
        contadores = self.enviar()
        self.assertEqual(contadores['enviados'], 2)
        numero, apikey, texto = self.whatsapp.call_args.args
        self.assertEqual((numero, apikey), ('+5521999999999', '123456'))
        self.assertIn('📌 Com lembrete', texto)
        destinatario, assunto, _ = self.email.call_args.args
        self.assertEqual((destinatario, assunto), ('mauricio@example.com', '🔔 Lembrete: Com lembrete'))
        tarefa = db.session.get(Tarefa, tarefa.id)
        self.assertTrue(tarefa.notif_email_enviada_1)
        self.assertTrue(tarefa.notif_whatsapp_enviada_1)

    def test_nao_reenvia(self):
        self.tarefa(notif_datetime_1=AGORA - timedelta(minutes=30))
        self.enviar()
        self.whatsapp.reset_mock()
        self.email.reset_mock()
        self.assertEqual(self.enviar()['enviados'], 0)
        self.whatsapp.assert_not_called()
        self.email.assert_not_called()

    def test_respeita_o_canal_da_tarefa(self):
        so_email = self.tarefa('Só e-mail', notif_canal='email', notif_datetime_1=AGORA)
        so_zap = self.tarefa('Só WhatsApp', notif_canal='whatsapp', notif_datetime_1=AGORA)
        self.enviar()
        self.assertEqual(self.email.call_count, 1)
        self.assertEqual(self.whatsapp.call_count, 1)
        self.assertIn('Só e-mail', self.email.call_args.args[1])
        self.assertIn('Só WhatsApp', self.whatsapp.call_args.args[2])
        self.assertFalse(db.session.get(Tarefa, so_email.id).notif_whatsapp_enviada_1)
        self.assertFalse(db.session.get(Tarefa, so_zap.id).notif_email_enviada_1)

    def test_falha_num_canal_nao_marca_e_tenta_de_novo_so_nele(self):
        tarefa = self.tarefa(notif_datetime_1=AGORA - timedelta(hours=1))
        self.whatsapp.return_value = False
        contadores = self.enviar()
        self.assertEqual((contadores['enviados'], contadores['falhas']), (1, 1))
        tarefa = db.session.get(Tarefa, tarefa.id)
        self.assertTrue(tarefa.notif_email_enviada_1)
        self.assertFalse(tarefa.notif_whatsapp_enviada_1)

        self.whatsapp.reset_mock(return_value=True)
        self.whatsapp.return_value = True
        self.email.reset_mock()
        self.enviar(AGORA + timedelta(hours=1))
        self.whatsapp.assert_called_once()
        self.email.assert_not_called()
        self.assertTrue(db.session.get(Tarefa, tarefa.id).notif_whatsapp_enviada_1)

    def test_concluida_futuro_e_fora_da_janela_sao_ignorados(self):
        self.tarefa('Concluída', status='Concluída', realizado=date(2026, 12, 20), notif_datetime_1=AGORA)
        self.tarefa('Futuro', notif_datetime_1=AGORA + timedelta(minutes=1))
        antiga = self.tarefa('Antiga', notif_datetime_1=AGORA - timedelta(hours=25))
        contadores = self.enviar()
        self.assertEqual(contadores['enviados'], 0)
        self.assertEqual(contadores['fora_da_janela'], 1)
        self.whatsapp.assert_not_called()
        self.email.assert_not_called()
        self.assertFalse(db.session.get(Tarefa, antiga.id).notif_whatsapp_enviada_1)

    def test_lembrete_2_independente_do_1(self):
        tarefa = self.tarefa(
            notif_datetime_1=AGORA - timedelta(hours=2), notif_email_enviada_1=True, notif_whatsapp_enviada_1=True,
            notif_datetime_2=AGORA - timedelta(minutes=5),
        )
        self.assertEqual(self.enviar()['enviados'], 2)
        tarefa = db.session.get(Tarefa, tarefa.id)
        self.assertTrue(tarefa.notif_email_enviada_2)
        self.assertTrue(tarefa.notif_whatsapp_enviada_2)

    def test_canal_sem_configuracao_no_perfil_nao_marca(self):
        self.user.whatsapp_apikey = None
        tarefa = self.tarefa(notif_datetime_1=AGORA)
        contadores = self.enviar()
        self.assertEqual((contadores['enviados'], contadores['sem_canal']), (1, 1))
        self.whatsapp.assert_not_called()
        self.assertFalse(db.session.get(Tarefa, tarefa.id).notif_whatsapp_enviada_1)

    def test_cada_tarefa_vai_para_o_perfil_do_dono(self):
        outro = self._criar_usuario('outro', whatsapp=True, email=True, numero='+5511888888888')
        self._criar_tarefa(outro, 'Tarefa do outro', date(2026, 12, 21), notif_canal='whatsapp', notif_datetime_1=AGORA)
        self.tarefa('Minha', notif_canal='whatsapp', notif_datetime_1=AGORA)
        db.session.commit()
        self.enviar()
        envios = {chamada.args[0]: chamada.args[2] for chamada in self.whatsapp.call_args_list}
        self.assertIn('Minha', envios['+5521999999999'])
        self.assertNotIn('Tarefa do outro', envios['+5521999999999'])
        self.assertIn('Tarefa do outro', envios['+5511888888888'])

    def test_filtrar_por_usuario(self):
        outro = self._criar_usuario('outro', whatsapp=True, email=True, numero='+5511888888888')
        self._criar_tarefa(outro, 'Tarefa do outro', date(2026, 12, 21), notif_datetime_1=AGORA)
        self.tarefa('Minha', notif_datetime_1=AGORA)
        db.session.commit()
        self.enviar(user=self.user)
        numeros = {chamada.args[0] for chamada in self.whatsapp.call_args_list}
        self.assertEqual(numeros, {'+5521999999999'})


class LogsSemDadosPessoaisTestCase(unittest.TestCase):
    def test_whatsapp_com_erro_nao_registra_numero_nem_apikey(self):
        erro = Exception('falhou https://api.callmebot.com/whatsapp.php?phone=%2B5521999999999&apikey=987654')
        with mock.patch('notificacoes.urllib.request.urlopen', side_effect=erro):
            with self.assertLogs('notificacoes', level='INFO') as logs:
                self.assertFalse(notificacoes.enviar_whatsapp('+5521999999999', '987654', 'oi'))
        registro = '\n'.join(logs.output)
        self.assertNotIn('999999999', registro)
        self.assertNotIn('987654', registro)

    def test_whatsapp_enviado_nao_registra_numero(self):
        resposta = mock.MagicMock()
        resposta.__enter__.return_value.status = 200
        resposta.__enter__.return_value.read.return_value = b'Message queued'
        with mock.patch('notificacoes.urllib.request.urlopen', return_value=resposta):
            with self.assertLogs('notificacoes', level='INFO') as logs:
                self.assertTrue(notificacoes.enviar_whatsapp('+5521999999999', '987654', 'oi'))
        self.assertNotIn('999999999', '\n'.join(logs.output))

    def test_email_sem_remetente_nao_tenta_enviar(self):
        with mock.patch.dict('os.environ', {'NOTIF_EMAIL_REMETENTE': '', 'NOTIF_EMAIL_SENHA_APP': ''}):
            with mock.patch('notificacoes.smtplib.SMTP') as smtp:
                self.assertFalse(notificacoes.enviar_email('a@example.com', 'x', 'y'))
        smtp.assert_not_called()


class ResumoEnviadoMigracaoTestCase(unittest.TestCase):
    def test_banco_antigo_recebe_a_coluna_e_migracao_idempotente(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / 'antigo.db'
            con = sqlite3.connect(caminho)
            con.execute('CREATE TABLE user (id INTEGER PRIMARY KEY, username VARCHAR(80), password VARCHAR(200))')
            con.commit()
            con.close()

            run_local_migrations(str(caminho))
            run_local_migrations(str(caminho))

            con = sqlite3.connect(caminho)
            try:
                con.execute("INSERT INTO user (username, password, resumo_enviado_em) VALUES ('m', 'x', '2026-12-20')")
                colunas = [c[1] for c in con.execute('PRAGMA table_info(user)')]
                valor = con.execute('SELECT resumo_enviado_em FROM user').fetchone()[0]
            finally:
                con.close()
            self.assertEqual(colunas.count('resumo_enviado_em'), 1)
            self.assertEqual(valor, '2026-12-20')


if __name__ == '__main__':
    unittest.main()
