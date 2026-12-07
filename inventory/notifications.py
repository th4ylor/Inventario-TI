import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import getaddresses
from .db import db, transaction, now


def deliver(config, message):
    mode = config["SMTP_SECURITY"]
    if mode not in ("starttls", "ssl"):
        raise ValueError("SMTP exige starttls ou ssl")
    factory = smtplib.SMTP_SSL if mode == "ssl" else smtplib.SMTP
    options = {"timeout": 20}
    if mode == "ssl":
        options["context"] = ssl.create_default_context()
    with factory(config["SMTP_HOST"], config["SMTP_PORT"], **options) as smtp:
        if mode == "starttls":
            smtp.starttls(context=ssl.create_default_context())
        if config["SMTP_USER"]:
            smtp.login(config["SMTP_USER"], config["SMTP_PASSWORD"])
        smtp.send_message(message)


def notify_pending(config, transport=deliver):
    """One bounded worker run. No daemon or task is installed automatically."""
    if not all(config[key] for key in ("SMTP_HOST", "ALERT_FROM", "ALERT_TO")):
        return {"configured": False, "sent": 0, "failed": 0}
    sent = failed = 0
    for _ in range(100):
        timestamp = int(time.time())
        with transaction():
            row = db().execute("""SELECT d.*,a.item_id,a.resolved_at,a.available,a.severity current_severity,
              i.name,i.sku,i.minimum,i.target FROM deliveries d JOIN alerts a ON a.id=d.alert_id
              JOIN items i ON i.id=a.item_id WHERE d.status='pending'
              OR (d.status='failed' AND d.locked_at<?) OR (d.status='sending' AND d.locked_at<?)
              ORDER BY d.id LIMIT 1""", (timestamp - 300, timestamp - 600)).fetchone()
            if not row:
                break
            if row["resolved_at"] or row["severity"] != row["current_severity"]:
                db().execute("UPDATE deliveries SET status='cancelled' WHERE id=?", (row["id"],))
                continue
            db().execute("UPDATE deliveries SET status='sending',locked_at=?,attempts=attempts+1 WHERE id=?", (timestamp, row["id"]))
        message = EmailMessage()
        message["From"] = config["ALERT_FROM"]
        message["To"] = config["ALERT_TO"]
        message["Subject"] = "[Inventário TI] " + ("Estoque esgotado: " if row["available"] == 0 else "Estoque baixo: ") + row["name"].replace("\r", " ").replace("\n", " ")
        message["Message-ID"] = f"<inventory-alert-{row['alert_id']}-{row['severity']}@inventario-ti.local>"
        message.set_content(f"{row['name']} ({row['sku']})\nDisponíveis: {row['available']}\nMínimo: {row['minimum']}\nMeta: {row['target']}\nSugestão de reposição: {max(0,row['target']-row['available'])}\n\nConsulte o painel do inventário para registrar a reposição.\n")
        try:
            transport(config, message)
        except Exception as error:
            db().execute("UPDATE deliveries SET status='failed',error=? WHERE id=?", (type(error).__name__, row["id"]))
            failed += 1
        else:
            db().execute("UPDATE deliveries SET status='sent',sent_at=?,error=NULL WHERE id=?", (now(), row["id"]))
            sent += 1
    return {"configured": True, "sent": sent, "failed": failed}
