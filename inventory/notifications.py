import smtplib
import ssl
import time
from email.message import EmailMessage
from .db import obter_banco, transacao, agora_utc


def enviar_email(configuracao, mensagem):
    """Envia uma mensagem usando a segurança SMTP configurada."""
    modo = configuracao["SMTP_SECURITY"]
    if modo not in ("starttls", "ssl"):
        raise ValueError("SMTP exige starttls ou ssl")
    fabrica_smtp = smtplib.SMTP_SSL if modo == "ssl" else smtplib.SMTP
    opcoes = {"timeout": 20}
    if modo == "ssl":
        opcoes["context"] = ssl.create_default_context()
    with fabrica_smtp(
        configuracao["SMTP_HOST"], configuracao["SMTP_PORT"], **opcoes
    ) as smtp:
        if modo == "starttls":
            smtp.starttls(context=ssl.create_default_context())
        if configuracao["SMTP_USER"]:
            smtp.login(configuracao["SMTP_USER"], configuracao["SMTP_PASSWORD"])
        smtp.send_message(mensagem)


def processar_alertas_pendentes(configuracao, transporte=enviar_email):
    """Processa uma leva limitada da fila de avisos, sem criar tarefa automática."""
    if not all(configuracao[chave] for chave in ("SMTP_HOST", "ALERT_FROM", "ALERT_TO")):
        return {"configured": False, "sent": 0, "failed": 0}
    emails_enviados = falhas = 0
    for _ in range(100):
        instante = int(time.time())
        with transacao():
            entrega = obter_banco().execute("""SELECT d.*,a.item_id,a.resolved_at,a.available,a.severity current_severity,
              i.name,i.sku,i.minimum,i.target FROM deliveries d JOIN alerts a ON a.id=d.alert_id
              JOIN items i ON i.id=a.item_id WHERE d.status='pending'
              OR (d.status='failed' AND d.locked_at<?) OR (d.status='sending' AND d.locked_at<?)
              ORDER BY d.id LIMIT 1""", (instante - 300, instante - 600)).fetchone()
            if not entrega:
                break
            if entrega["resolved_at"] or entrega["severity"] != entrega["current_severity"]:
                obter_banco().execute("UPDATE deliveries SET status='cancelled' WHERE id=?", (entrega["id"],))
                continue
            obter_banco().execute("UPDATE deliveries SET status='sending',locked_at=?,attempts=attempts+1 WHERE id=?", (instante, entrega["id"]))
        mensagem = EmailMessage()
        mensagem["From"] = configuracao["ALERT_FROM"]
        mensagem["To"] = configuracao["ALERT_TO"]
        prefixo_do_assunto = "Estoque esgotado: " if entrega["available"] == 0 else "Estoque baixo: "
        nome_seguro = entrega["name"].replace("\r", " ").replace("\n", " ")
        mensagem["Subject"] = "[Inventário TI] " + prefixo_do_assunto + nome_seguro
        mensagem["Message-ID"] = f"<inventory-alert-{entrega['alert_id']}-{entrega['severity']}@inventario-ti.local>"
        mensagem.set_content(
            f"{entrega['name']} ({entrega['sku']})\n"
            f"Disponíveis: {entrega['available']}\n"
            f"Mínimo: {entrega['minimum']}\n"
            f"Meta: {entrega['target']}\n"
            f"Sugestão de reposição: {max(0, entrega['target'] - entrega['available'])}\n\n"
            "Consulte o painel do inventário para registrar a reposição.\n"
        )
        try:
            transporte(configuracao, mensagem)
        except Exception as erro:
            obter_banco().execute("UPDATE deliveries SET status='failed',error=? WHERE id=?", (type(erro).__name__, entrega["id"]))
            falhas += 1
        else:
            obter_banco().execute("UPDATE deliveries SET status='sent',sent_at=?,error=NULL WHERE id=?", (agora_utc(), entrega["id"]))
            emails_enviados += 1
    return {"configured": True, "sent": emails_enviados, "failed": falhas}
