"""Envio agendado de notificacoes (Etapa 4).

Uso:
    python enviar_notificacoes.py resumo --usuario Mauricio [--forcar] [--previa]
    python enviar_notificacoes.py lembretes [--usuario Mauricio]

Modo `lembretes` (Tarefa 4.4): lembretes 1 e 2 vencidos de tarefas pendentes, pelos canais da tarefa
(e-mail, WhatsApp ou ambos), para o perfil do dono. Marca enviado por canal; o que falhou é tentado
de novo na próxima execução, até 24 h depois do horário do lembrete. Agendar de hora em hora.

Modo `resumo` (Tarefa 4.3): resumo da manha com as tarefas de hoje, as atrasadas e o total dos
proximos 7 dias. Vai por WhatsApp (CallMeBot); se falhar ou nao estiver configurado, por e-mail.
Grava user.resumo_enviado_em para nao repetir no mesmo dia (use --forcar para reenviar).

No PythonAnywhere o agendador usa UTC: 05:00 em Sao Paulo = 08:00 UTC.
Codigo de saida: 0 enviado ou ja enviado hoje; 1 falha.
"""

import argparse
import logging
import sys
from datetime import datetime, timedelta

from sqlalchemy import or_

import notificacoes
from models import Tarefa, User, db
from routes.routes import FUSO_SAO_PAULO, hoje_sao_paulo

logger = logging.getLogger('enviar_notificacoes')

ENVIADO_WHATSAPP = 'whatsapp'
ENVIADO_EMAIL = 'email'
JA_ENVIADO = 'ja_enviado'
FALHOU = 'falhou'

# Lembrete vencido há mais tempo que isto não é enviado: a tela aceita lembrete no passado
# (decisão de 2026-11-26) e ele não deve disparar meses depois.
JANELA_LEMBRETE = timedelta(hours=24)
CANAIS_DA_TAREFA = {'email': ('email',), 'whatsapp': ('whatsapp',), 'ambos': ('email', 'whatsapp')}


def agora_sao_paulo():
    """Agora em São Paulo sem fuso, como os lembretes são gravados (datetime-local da tela)."""
    return datetime.now(FUSO_SAO_PAULO).replace(tzinfo=None)


def tarefas_pendentes(user):
    """Pendentes do proprio usuario: filtro por tenant_id e user_id, como no app."""
    return Tarefa.query.filter(
        Tarefa.tenant_id == user.tenant_id,
        Tarefa.user_id == user.id,
        Tarefa.status == 'Pendente',
    ).all()


def enviar_resumo(user, hoje, forcar=False,
                  enviar_whatsapp=notificacoes.enviar_whatsapp,
                  enviar_email=notificacoes.enviar_email):
    """Monta e envia o resumo do dia. Retorna o canal usado, JA_ENVIADO ou FALHOU."""
    if not forcar and user.resumo_enviado_em == hoje:
        return JA_ENVIADO

    assunto, texto = notificacoes.montar_resumo_diario(user.username, hoje, tarefas_pendentes(user))

    canal = None
    if user.whatsapp_numero and user.whatsapp_apikey:
        if enviar_whatsapp(user.whatsapp_numero, user.whatsapp_apikey, texto):
            canal = ENVIADO_WHATSAPP
        else:
            logger.warning('Resumo: WhatsApp falhou; tentando e-mail.')
    else:
        logger.info('Resumo: WhatsApp não configurado no perfil; tentando e-mail.')

    if canal is None and user.email_notif:
        if enviar_email(user.email_notif, assunto, texto):
            canal = ENVIADO_EMAIL

    if canal is None:
        return FALHOU

    user.resumo_enviado_em = hoje
    db.session.commit()
    return canal


def lembretes_vencidos(agora, user=None):
    """Tarefas pendentes com algum lembrete vencido. Com `user`, só as dele (tenant_id e user_id)."""
    query = Tarefa.query.filter(
        Tarefa.status == 'Pendente',
        or_(Tarefa.notif_datetime_1 <= agora, Tarefa.notif_datetime_2 <= agora),
    )
    if user is not None:
        query = query.filter(Tarefa.tenant_id == user.tenant_id, Tarefa.user_id == user.id)
    return query.order_by(Tarefa.id).all()


def enviar_lembretes(agora, user=None,
                     enviar_whatsapp=notificacoes.enviar_whatsapp,
                     enviar_email=notificacoes.enviar_email):
    """Envia os lembretes vencidos pelos canais de cada tarefa, para o perfil do dono da tarefa.

    Marca enviado por canal e por lembrete; o canal que falhou é tentado de novo na próxima
    execução (dentro da janela). Retorna contadores: enviados, falhas, sem_canal, fora_da_janela.
    """
    contadores = {'enviados': 0, 'falhas': 0, 'sem_canal': 0, 'fora_da_janela': 0}

    for tarefa in lembretes_vencidos(agora, user):
        dono = tarefa.usuario
        if dono is None or dono.tenant_id != tarefa.tenant_id:
            logger.warning('Lembrete: tarefa %s sem dono no mesmo tenant; ignorada.', tarefa.id)
            continue

        assunto, texto = notificacoes.montar_notificacao(tarefa)
        canais = CANAIS_DA_TAREFA.get(tarefa.notif_canal, CANAIS_DA_TAREFA['ambos'])

        for numero in (1, 2):
            quando = getattr(tarefa, f'notif_datetime_{numero}')
            if quando is None or quando > agora:
                continue
            if agora - quando > JANELA_LEMBRETE:
                contadores['fora_da_janela'] += 1
                continue

            for canal in canais:
                campo = f'notif_{canal}_enviada_{numero}'
                if getattr(tarefa, campo):
                    continue

                if canal == 'whatsapp':
                    if not (dono.whatsapp_numero and dono.whatsapp_apikey):
                        contadores['sem_canal'] += 1
                        logger.warning('Lembrete: tarefa %s, WhatsApp não configurado no perfil.', tarefa.id)
                        continue
                    ok = enviar_whatsapp(dono.whatsapp_numero, dono.whatsapp_apikey, texto)
                else:
                    if not dono.email_notif:
                        contadores['sem_canal'] += 1
                        logger.warning('Lembrete: tarefa %s, e-mail não configurado no perfil.', tarefa.id)
                        continue
                    ok = enviar_email(dono.email_notif, assunto, texto)

                if ok:
                    setattr(tarefa, campo, True)
                    contadores['enviados'] += 1
                    logger.info('Lembrete %s da tarefa %s enviado por %s.', numero, tarefa.id, canal)
                else:
                    contadores['falhas'] += 1
                    logger.warning('Lembrete %s da tarefa %s falhou por %s.', numero, tarefa.id, canal)

        # Grava a cada tarefa: uma falha adiante não desfaz o que já foi enviado.
        db.session.commit()

    return contadores


def main(argv=None):
    parser = argparse.ArgumentParser(description='Envio agendado de notificações do Controle de Tarefas.')
    sub = parser.add_subparsers(dest='modo', required=True)
    resumo = sub.add_parser('resumo', help='Resumo da manhã (WhatsApp, com e-mail como plano B).')
    resumo.add_argument('--usuario', required=True, help='Nome de usuário que recebe o resumo.')
    resumo.add_argument('--forcar', action='store_true', help='Envia mesmo que o resumo de hoje já tenha saído.')
    resumo.add_argument('--previa', action='store_true', help='Só mostra a mensagem, sem enviar nem marcar.')
    lembretes = sub.add_parser('lembretes', help='Lembretes vencidos das tarefas (agendar de hora em hora).')
    lembretes.add_argument('--usuario', help='Só as tarefas deste usuário (padrão: todos).')
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')

    # Importar app.py carrega o .env (SECRET_KEY, credenciais do e-mail) e escolhe o banco pelo APP_ENV.
    from app import app

    with app.app_context():
        if args.modo == 'lembretes':
            user = None
            if args.usuario:
                user = User.query.filter_by(username=args.usuario).first()
                if user is None:
                    logger.error('Lembretes: usuário não encontrado.')
                    return 1
            contadores = enviar_lembretes(agora_sao_paulo(), user)
            logger.info('Lembretes: %s (ambiente %s).', contadores, app.config.get('APP_ENV'))
            return 1 if contadores['falhas'] else 0

        user = User.query.filter_by(username=args.usuario).first()
        if user is None:
            logger.error('Resumo: usuário não encontrado.')
            return 1

        if args.previa:
            _, texto = notificacoes.montar_resumo_diario(user.username, hoje_sao_paulo(), tarefas_pendentes(user))
            sys.stdout.reconfigure(encoding='utf-8')
            print(texto)
            return 0

        resultado = enviar_resumo(user, hoje_sao_paulo(), forcar=args.forcar)
        logger.info('Resumo: %s (ambiente %s).', resultado, app.config.get('APP_ENV'))
        return 1 if resultado == FALHOU else 0


if __name__ == '__main__':
    sys.exit(main())
