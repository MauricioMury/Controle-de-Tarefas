"""Envio agendado de notificacoes (Etapa 4).

Uso:
    python enviar_notificacoes.py resumo --usuario Mauricio [--forcar] [--previa]

Modo `resumo` (Tarefa 4.3): resumo da manha com as tarefas de hoje, as atrasadas e o total dos
proximos 7 dias. Vai por WhatsApp (CallMeBot); se falhar ou nao estiver configurado, por e-mail.
Grava user.resumo_enviado_em para nao repetir no mesmo dia (use --forcar para reenviar).

No PythonAnywhere o agendador usa UTC: 05:00 em Sao Paulo = 08:00 UTC.
Codigo de saida: 0 enviado ou ja enviado hoje; 1 falha.
"""

import argparse
import logging
import sys

import notificacoes
from models import Tarefa, User, db
from routes.routes import hoje_sao_paulo

logger = logging.getLogger('enviar_notificacoes')

ENVIADO_WHATSAPP = 'whatsapp'
ENVIADO_EMAIL = 'email'
JA_ENVIADO = 'ja_enviado'
FALHOU = 'falhou'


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


def main(argv=None):
    parser = argparse.ArgumentParser(description='Envio agendado de notificações do Controle de Tarefas.')
    sub = parser.add_subparsers(dest='modo', required=True)
    resumo = sub.add_parser('resumo', help='Resumo da manhã (WhatsApp, com e-mail como plano B).')
    resumo.add_argument('--usuario', required=True, help='Nome de usuário que recebe o resumo.')
    resumo.add_argument('--forcar', action='store_true', help='Envia mesmo que o resumo de hoje já tenha saído.')
    resumo.add_argument('--previa', action='store_true', help='Só mostra a mensagem, sem enviar nem marcar.')
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')

    # Importar app.py carrega o .env (SECRET_KEY, credenciais do e-mail) e escolhe o banco pelo APP_ENV.
    from app import app

    with app.app_context():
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
