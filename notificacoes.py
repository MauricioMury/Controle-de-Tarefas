"""
notificacoes.py
================
Módulo responsável pelo envio de notificações por e-mail (Gmail SMTP)
e WhatsApp (CallMeBot).

Configuração necessária (variáveis de ambiente ou direto no código):
    NOTIF_EMAIL_REMETENTE  — seu Gmail, ex: seuemail@gmail.com
    NOTIF_EMAIL_SENHA_APP  — senha de app gerada no Google
                             (Conta Google → Segurança → Senhas de app)
"""

import smtplib
import logging
import os
import urllib.parse
import urllib.request
from datetime import time, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

logger = logging.getLogger(__name__)

# ── Configuração do remetente de e-mail ──────────────────────────
SMTP_HOST       = 'smtp.gmail.com'
SMTP_PORT       = 587



# ══════════════════════════════════════════════════════════════════
# E-MAIL
# ══════════════════════════════════════════════════════════════════

def enviar_email(destinatario: str, assunto: str, corpo_texto: str) -> bool:
    """
    Envia um e-mail via Gmail SMTP.

    Retorna:
        True  — envio confirmado
        False — falha (credenciais, timeout, destinatário inválido, etc.)

    Nunca lança exceção — erros são logados e retornam False.
    """
    if not destinatario:
        logger.warning('enviar_email: destinatário não configurado.')
        return False

    # Lidas na hora do envio: o .env só é carregado quando app.py é importado.
    EMAIL_REMETENTE = os.environ.get('NOTIF_EMAIL_REMETENTE', '').strip()
    EMAIL_SENHA_APP = os.environ.get('NOTIF_EMAIL_SENHA_APP', '').strip()
    if not EMAIL_REMETENTE or not EMAIL_SENHA_APP:
        logger.warning('enviar_email: remetente ou senha de app não configurados.')
        return False

    try:
        msg = MIMEMultipart('alternative')
        msg['Subject'] = assunto
        msg['From']    = f'Controle de Tarefas <{EMAIL_REMETENTE}>'
        msg['To']      = destinatario

        parte_texto = MIMEText(corpo_texto, 'plain', 'utf-8')
        corpo_html  = _texto_para_html(corpo_texto)
        parte_html  = MIMEText(corpo_html, 'html', 'utf-8')

        msg.attach(parte_texto)
        msg.attach(parte_html)

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as servidor:
            servidor.ehlo()
            servidor.starttls()
            servidor.login(EMAIL_REMETENTE, EMAIL_SENHA_APP)
            servidor.sendmail(EMAIL_REMETENTE, destinatario, msg.as_string())

        # Logs sem destinatario, numero ou apikey (Etapa 4).
        logger.info('E-mail enviado.')
        return True

    except smtplib.SMTPAuthenticationError:
        logger.error('enviar_email: falha de autenticação — verifique o Gmail e a senha de app.')
        return False
    except smtplib.SMTPException as e:
        logger.warning(f'enviar_email: erro SMTP ({type(e).__name__}).')
        return False
    except TimeoutError:
        logger.warning('enviar_email: timeout.')
        return False
    except Exception as e:
        logger.error(f'enviar_email: erro inesperado ({type(e).__name__}).')
        return False


# ══════════════════════════════════════════════════════════════════
# WHATSAPP (CallMeBot)
# ══════════════════════════════════════════════════════════════════

CALLMEBOT_URL = 'https://api.callmebot.com/whatsapp.php'


def enviar_whatsapp(numero: str, apikey: str, mensagem: str) -> bool:
    """
    Envia mensagem via WhatsApp usando a API do CallMeBot.

    Parâmetros:
        numero   — número no formato internacional, ex: +5521999999999
        apikey   — chave gerada pelo CallMeBot
        mensagem — texto da mensagem

    Retorna:
        True  — envio confirmado (HTTP 200)
        False — falha

    Nunca lança exceção — erros são logados e retornam False.
    """
    if not numero or not apikey:
        logger.warning('enviar_whatsapp: número ou apikey não configurados.')
        return False

    try:
        params = urllib.parse.urlencode({
            'phone':  numero,
            'text':   mensagem,
            'apikey': apikey,
        })
        url = f'{CALLMEBOT_URL}?{params}'

        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=10) as resp:
            status = resp.status
            body   = resp.read().decode('utf-8', errors='ignore')

        if status == 200:
            logger.info('WhatsApp enviado.')
            return True
        else:
            logger.warning(f'enviar_whatsapp: status inesperado {status}.')
            return False

    except TimeoutError:
        logger.warning('enviar_whatsapp: timeout.')
        return False
    except Exception as e:
        # A mensagem da excecao pode trazer a URL, com numero e apikey: registra so o tipo.
        logger.error(f'enviar_whatsapp: erro inesperado ({type(e).__name__}).')
        return False


# ══════════════════════════════════════════════════════════════════
# MONTAGEM DO CONTEÚDO
# ══════════════════════════════════════════════════════════════════

def montar_notificacao(tarefa) -> tuple[str, str]:
    """
    Monta assunto e corpo do texto de notificação.
    Usado tanto para e-mail quanto para WhatsApp.

    Retorna:
        (assunto, corpo_texto)
    """
    # Etapa 4 (decisão de 2026-11-26): 🎯 Meta e ▶️ Início, este só com data de início.
    # A hora de início pertence à data de início e é opcional.
    assunto = f'🔔 Lembrete: {tarefa.tarefa}'

    linhas = [
        '🔔 Lembrete de Tarefa',
        '',
        f'📌 {tarefa.tarefa}',
        f'🎯 Meta: {tarefa.data_meta.strftime("%d/%m/%Y")}',
    ]
    if tarefa.data_inicio:
        inicio = tarefa.data_inicio.strftime('%d/%m/%Y')
        if tarefa.hora_inicio:
            inicio += f' às {tarefa.hora_inicio.strftime("%H:%M")}'
        linhas.append(f'▶️ Início: {inicio}')

    categoria = getattr(tarefa.categoria, 'nome', None) or tarefa.categoria_legado
    linhas += [
        f'🏷️ Categoria: {categoria}',
        f'⚡ Prioridade: {tarefa.prioridade}',
    ]

    if tarefa.comentario:
        linhas.append(f'💬 {tarefa.comentario}')

    linhas += [
        '',
        '—',
        'Controle de Tarefas',
    ]

    return assunto, '\n'.join(linhas)


DIAS_SEMANA = ('segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira',
               'sexta-feira', 'sábado', 'domingo')
RANK_PRIORIDADE = {'Muito Importante': 0, 'Importante': 1}
TAMANHO_TITULO = 60


def montar_resumo_diario(nome: str, hoje, tarefas, limite_hoje: int = 10,
                         limite_atrasadas: int = 5) -> tuple[str, str]:
    """
    Monta o resumo da manhã (Etapa 4, Tarefa 4.3).

    `tarefas` são as pendentes do usuário (o filtro por tenant/usuário e status fica com quem chama).
    Hoje: meta ou início hoje, pela hora de início e prioridade. Atrasadas: meta antes de hoje,
    as mais importantes e mais antigas primeiro. Próximos 7 dias: só o total.

    Retorna:
        (assunto, corpo_texto)
    """
    def rank(tarefa):
        return RANK_PRIORIDADE.get(tarefa.prioridade, 2)

    def hora_de_hoje(tarefa):
        if tarefa.data_inicio == hoje and tarefa.hora_inicio:
            return tarefa.hora_inicio
        return None

    def rotulo(tarefa):
        titulo = (tarefa.tarefa or '').strip()
        if len(titulo) > TAMANHO_TITULO:
            titulo = titulo[:TAMANHO_TITULO - 1].rstrip() + '…'
        return titulo

    def sufixo_prioridade(tarefa):
        return f' — {tarefa.prioridade}' if rank(tarefa) < 2 else ''

    de_hoje = [t for t in tarefas if t.data_meta == hoje or t.data_inicio == hoje]
    ids_hoje = {t.id for t in de_hoje}
    atrasadas = [t for t in tarefas if t.data_meta < hoje and t.id not in ids_hoje]
    limite_semana = hoje + timedelta(days=7)
    proximas = [t for t in tarefas if hoje < t.data_meta <= limite_semana and t.id not in ids_hoje]

    de_hoje.sort(key=lambda t: (hora_de_hoje(t) or time.max, rank(t), rotulo(t).lower()))
    atrasadas.sort(key=lambda t: (rank(t), -t.dias_atraso(hoje), t.id))

    data_curta = hoje.strftime('%d/%m')
    assunto = f'☀️ Resumo do dia — {data_curta}'
    linhas = [f'☀️ Bom dia, {nome} — {DIAS_SEMANA[hoje.weekday()]}, {data_curta}', '']

    if not tarefas:
        linhas.append('Nenhuma tarefa pendente. 🎉')
    else:
        if de_hoje:
            linhas.append(f'📌 Hoje ({len(de_hoje)})')
            for tarefa in de_hoje[:limite_hoje]:
                hora = hora_de_hoje(tarefa)
                prefixo = f'{hora.strftime("%H:%M")} ' if hora else ''
                linhas.append(f'• {prefixo}{rotulo(tarefa)}{sufixo_prioridade(tarefa)}')
            if len(de_hoje) > limite_hoje:
                linhas.append(f'  … e mais {len(de_hoje) - limite_hoje}')
        else:
            linhas.append('📌 Hoje: nenhuma tarefa')

        if atrasadas:
            mais_antiga = max(t.dias_atraso(hoje) for t in atrasadas)
            linhas += ['', f'⚠️ Atrasadas: {len(atrasadas)} (mais antiga: {mais_antiga} dias)']
            for tarefa in atrasadas[:limite_atrasadas]:
                linhas.append(f'• {rotulo(tarefa)} ({tarefa.dias_atraso(hoje)} d){sufixo_prioridade(tarefa)}')
            if len(atrasadas) > limite_atrasadas:
                linhas.append(f'  … e mais {len(atrasadas) - limite_atrasadas}')

        if proximas:
            linhas += ['', f'📅 Próximos 7 dias: {len(proximas)}']

    linhas += ['', '—', 'Controle de Tarefas']
    return assunto, '\n'.join(linhas)


# ══════════════════════════════════════════════════════════════════
# UTILITÁRIOS INTERNOS
# ══════════════════════════════════════════════════════════════════

def _texto_para_html(texto: str) -> str:
    """Converte texto puro em HTML simples para melhor renderização."""
    linhas_html = []
    for linha in texto.split('\n'):
        if linha.strip() == '—':
            linhas_html.append('<hr style="border:none;border-top:1px solid #ddd;margin:16px 0;">')
        elif linha == '':
            linhas_html.append('<br>')
        else:
            linha_escaped = (linha
                .replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;'))
            linhas_html.append(f'<p style="margin:4px 0;">{linha_escaped}</p>')

    return f"""
    <div style="font-family: Arial, sans-serif; max-width: 480px;
                padding: 24px; border: 1px solid #e0e0e0; border-radius: 8px;">
        {''.join(linhas_html)}
    </div>
    """