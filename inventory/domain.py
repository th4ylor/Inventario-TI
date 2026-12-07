import json
import re
import uuid
from datetime import date, datetime, timezone, timedelta
from flask import g
from .db import db, now
from .security import Problem, audit, require


def text(data, key, maximum=160, required=False, default=""):
    value = data.get(key, default)
    if not isinstance(value, str) or len(value.strip()) > maximum or (required and not value.strip()):
        raise Problem(f"Campo {key}: texto inválido ou acima de {maximum} caracteres.")
    return value.strip()


def integer(data, key, minimum=0, maximum=1000000, default=None):
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise Problem(f"Campo {key}: informe um inteiro entre {minimum} e {maximum}.")
    return value


def location(value):
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise Problem("Selecione uma localização válida.")
    if not db().execute("SELECT 1 FROM locations WHERE id=?", (value,)).fetchone():
        raise Problem("Selecione uma localização válida.")
    return value


def item_or_404(item_id):
    item = db().execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if not item:
        raise Problem("Item não encontrado.", 404)
    return dict(item)


def locations():
    rows = [dict(row) for row in db().execute("SELECT * FROM locations ORDER BY name COLLATE NOCASE")]
    by_id = {row["id"]: row for row in rows}
    for row in rows:
        names, parent = [row["name"]], row["parent_id"]
        while parent in by_id:
            names.insert(0, by_id[parent]["name"])
            parent = by_id[parent]["parent_id"]
        row["path"] = " / ".join(names)
    return sorted(rows, key=lambda row: row["path"].casefold())


def item_rows(query="", category="", only_low=False):
    rows = db().execute("""SELECT i.*,
     (SELECT cover_id FROM illustrations WHERE photo_id=i.photo_id) cover_id,
     CASE WHEN i.mode='bulk' THEN COALESCE((SELECT SUM(b.quantity) FROM balances b JOIN locations l ON l.id=b.location_id WHERE b.item_id=i.id AND l.usable=1),0)
       ELSE (SELECT COUNT(*) FROM assets a JOIN locations l ON l.id=a.location_id WHERE a.item_id=i.id AND a.state='available' AND l.usable=1) END available,
     CASE WHEN i.mode='bulk' THEN COALESCE((SELECT SUM(b.quantity) FROM balances b WHERE b.item_id=i.id),0)
       ELSE (SELECT COUNT(*) FROM assets a WHERE a.item_id=i.id AND a.state!='retired') END stored,
     CASE WHEN i.mode='bulk' THEN COALESCE((SELECT SUM(quantity-returned) FROM loans WHERE item_id=i.id),0)
       ELSE (SELECT COUNT(*) FROM assets WHERE item_id=i.id AND state='in_use') END assigned,
     (SELECT COUNT(*) FROM assets WHERE item_id=i.id AND state='maintenance') maintenance
     FROM items i ORDER BY i.name COLLATE NOCASE""").fetchall()
    result = []
    for row in rows:
        record = dict(row)
        record["low"] = record["available"] <= record["minimum"]
        record["replenish"] = max(0, record["target"] - record["available"])
        searchable = " ".join(str(record[k]) for k in ("sku", "name", "category", "manufacturer", "model", "specifications")).casefold()
        if query and not all(word in searchable for word in query.casefold().split()):
            continue
        if category and category != record["category"]:
            continue
        if only_low and not record["low"]:
            continue
        result.append(record)
    return result


def reconcile_alert(item_id):
    record = next(row for row in item_rows() if row["id"] == item_id)
    active = db().execute("SELECT * FROM alerts WHERE item_id=? AND resolved_at IS NULL", (item_id,)).fetchone()
    if not record["low"]:
        if active:
            db().execute("UPDATE alerts SET resolved_at=? WHERE id=?", (now(), active["id"]))
            db().execute("UPDATE deliveries SET status='cancelled' WHERE alert_id=? AND status IN ('pending','failed')", (active["id"],))
        return
    severity = "empty" if record["available"] == 0 else "low"
    if active:
        alert_id = active["id"]
        db().execute("UPDATE alerts SET severity=?,available=? WHERE id=?", (severity, record["available"], alert_id))
    else:
        alert_id = db().execute("INSERT INTO alerts(item_id,severity,available,opened_at) VALUES(?,?,?,?)", (item_id, severity, record["available"], now())).lastrowid
    db().execute("INSERT OR IGNORE INTO deliveries(alert_id,severity) VALUES(?,?)", (alert_id, severity))


def movements(item_id=None, limit=100):
    sql = """SELECT m.*,i.name item_name,i.sku,i.unit,a.tag,l1.name source_name,l2.name destination_name
     FROM movements m JOIN items i ON i.id=m.item_id LEFT JOIN assets a ON a.id=m.asset_id
     LEFT JOIN locations l1 ON l1.id=m.source_id LEFT JOIN locations l2 ON l2.id=m.destination_id"""
    return [dict(row) for row in db().execute(sql + (" WHERE m.item_id=?" if item_id else "") + " ORDER BY m.id DESC LIMIT ?", (item_id, limit) if item_id else (limit,))]


def pending_deliveries():
    sql = """
        WITH pending AS (
            SELECT item_id, NULL AS asset_id, NULL AS tag, assignee, due_date, quantity-returned AS quantity
            FROM loans WHERE quantity > returned
            UNION ALL
            SELECT item_id, id, tag, assignee, due_date, 1
            FROM assets WHERE state = 'in_use'
        )
        SELECT p.*, i.name, i.sku, i.unit, p.due_date < date('now', '-3 hours') AS overdue
        FROM pending p JOIN items i ON i.id = p.item_id
        ORDER BY p.due_date IS NULL, p.due_date, i.name COLLATE NOCASE, p.assignee
    """
    return [dict(row) for row in db().execute(sql)]


def record_movement(item_id, kind, quantity, reason, source=None, destination=None, asset_id=None, assignee="", ticket_id=None):
    db().execute("INSERT INTO movements(item_id,asset_id,kind,quantity,source_id,destination_id,actor,actor_name,assignee,reason,ticket_id,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                 (item_id, asset_id, kind, quantity, source, destination, g.actor["id"], g.actor["name"], assignee, reason, ticket_id, now()))


def change_balance(item_id, location_id, delta):
    if delta > 0:
        db().execute("INSERT INTO balances VALUES(?,?,?) ON CONFLICT(item_id,location_id) DO UPDATE SET quantity=quantity+excluded.quantity", (item_id, location_id, delta))
    else:
        changed = db().execute("UPDATE balances SET quantity=quantity+? WHERE item_id=? AND location_id=? AND quantity>=?", (delta, item_id, location_id, -delta)).rowcount
        if changed != 1:
            raise Problem("Saldo insuficiente nesta localização. Confira o estoque.", 409)


def due_date(data):
    value = data.get("due_date") or None
    if value:
        try:
            if not isinstance(value, str) or date.fromisoformat(value) < datetime.now(timezone(timedelta(hours=-3))).date():
                raise ValueError()
        except (ValueError, TypeError):
            raise Problem("Prazo de devolução inválido ou anterior a hoje.")
    return value


def add_asset(item_id, data, destination, reason, ticket_id=None):
    serial = text(data, "serial", 160) or None
    tag = text(data, "tag", 80) or "TI-" + uuid.uuid4().hex[:10].upper()
    condition = text(data, "condition", 100, default="Não testado") or "Não testado"
    asset_id = db().execute("INSERT INTO assets(item_id,tag,serial,state,location_id,condition,created_at) VALUES(?,?,?,'available',?,?,?)", (item_id, tag, serial, destination, condition, now())).lastrowid
    record_movement(item_id, "in", 1, reason, destination=destination, asset_id=asset_id, ticket_id=ticket_id)
    return asset_id


def append_photos(item_id, photo_ids):
    if not isinstance(photo_ids, list):
        raise Problem("Lista de fotos inválida.")
    for photo_id in photo_ids:
        if not isinstance(photo_id, str) or not db().execute("SELECT 1 FROM photos WHERE id=?", (photo_id,)).fetchone():
            raise Problem("Foto não encontrada.", 404)
        db().execute("INSERT OR IGNORE INTO item_photos(item_id,photo_id) VALUES(?,?)", (item_id, photo_id))
    if photo_ids:
        db().execute("UPDATE items SET photo_id=COALESCE(photo_id,?) WHERE id=?", (photo_ids[0], item_id))


def gallery(item):
    photos = [item["photo_id"]] if item["photo_id"] else []
    photos.extend(row["photo_id"] for row in db().execute(
        "SELECT photo_id FROM item_photos WHERE item_id=? ORDER BY id", (item["id"],)))
    return list(dict.fromkeys(photos))


def create_item(data):
    mode = data.get("mode")
    if mode not in ("bulk", "individual"):
        raise Problem("Selecione controle por quantidade ou individual.")
    fields = {key: text(data, key, maximum, required) for key, maximum, required in (
        ("name", 180, True), ("category", 80, True), ("manufacturer", 100, False),
        ("model", 120, False), ("specifications", 3000, False))}
    sku = text(data, "sku", 80) or "IT-" + uuid.uuid4().hex[:8].upper()
    minimum = integer(data, "minimum", default=0)
    target = integer(data, "target", minimum=minimum, default=minimum)
    unit = text(data, "unit", 20, default="un") or "un"
    if mode == "individual" and unit != "un":
        raise Problem("Equipamentos individuais devem usar a unidade 'un'.")
    photo_id = data.get("photo_id") or None
    if photo_id and not db().execute("SELECT 1 FROM photos WHERE id=?", (str(photo_id),)).fetchone():
        raise Problem("Foto não encontrada.")
    timestamp = now()
    item_id = db().execute("INSERT INTO items(sku,name,category,manufacturer,model,specifications,mode,unit,minimum,target,photo_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (sku, fields["name"], fields["category"], fields["manufacturer"], fields["model"], fields["specifications"], mode, unit, minimum, target, photo_id, timestamp, timestamp)).lastrowid
    if mode == "bulk":
        quantity = integer(data, "quantity", default=0)
        if quantity:
            destination = location(data.get("location_id"))
            change_balance(item_id, destination, quantity)
            record_movement(item_id, "in", quantity, "Contagem inicial confirmada", destination=destination)
    else:
        assets = data.get("assets", [])
        if not isinstance(assets, list) or len(assets) > 100 or any(not isinstance(asset, dict) for asset in assets):
            raise Problem("Envie até 100 equipamentos por cadastro.")
        if assets:
            destination = location(data.get("location_id"))
            for asset in assets:
                add_asset(item_id, asset, destination, "Contagem inicial confirmada")
    append_photos(item_id, data.get("photo_ids", []))
    audit("item_created", item_id, {"mode": mode})
    reconcile_alert(item_id)
    return {"id": item_id, "message": "Item cadastrado e estoque registrado."}, 201


def update_item(item_id, data):
    original = item_or_404(item_id)
    values = {}
    if "photo_id" in data:
        photo_id = text(data, "photo_id", 32, True)
        if not db().execute("SELECT 1 FROM photos WHERE id=?", (photo_id,)).fetchone():
            raise Problem("Foto não encontrada.", 404)
        values["photo_id"] = photo_id
    for key, maximum in (("name", 180), ("category", 80), ("manufacturer", 100), ("model", 120), ("specifications", 3000), ("unit", 20)):
        values[key] = text(data, key, maximum, key in ("name", "category", "unit"), default=original[key])
    values["minimum"] = integer(data, "minimum", default=original["minimum"])
    values["target"] = integer(data, "target", minimum=values["minimum"], default=original["target"])
    if values["unit"] != original["unit"]:
        raise Problem("A unidade de um item com histórico deve ser mantida. Cadastre outra variante para mudar a unidade.")
    db().execute("UPDATE items SET " + ",".join(f"{key}=?" for key in values) + ",updated_at=? WHERE id=?", (*values.values(), now(), item_id))
    append_photos(item_id, data.get("photo_ids", []))
    audit("item_updated", item_id, values)
    reconcile_alert(item_id)
    return {"message": "Cadastro atualizado."}


def move(item_id, data):
    item = item_or_404(item_id)
    kind = text(data, "kind", 30, True)
    reason = text(data, "reason", 1000, required=kind != "in")
    if kind == "in" and not reason:
        reason = "Entrada de estoque"
    if kind != "in" and len(reason) < 3:
        raise Problem("Descreva o motivo com pelo menos 3 caracteres.")
    assignee = text(data, "assignee", 160)
    ticket_id = data.get("ticket_id") or None
    if ticket_id is not None:
        ticket_id = integer({"ticket_id": ticket_id}, "ticket_id", 1, 2147483647)
    source, destination = None, None
    if item["mode"] == "bulk":
        if kind not in ("in", "out", "loan", "return", "transfer", "adjust_in", "adjust_out"):
            raise Problem("Movimentação inválida para controle por quantidade.")
        if kind.startswith("adjust"):
            require("admin")
        quantity = integer(data, "quantity", 1)
        if kind in ("out", "loan", "transfer", "adjust_out"):
            source = location(data.get("source_id"))
        if kind in ("in", "return", "transfer", "adjust_in"):
            destination = location(data.get("destination_id"))
        if kind == "transfer" and source == destination:
            raise Problem("Origem e destino devem ser diferentes.")
        if kind == "loan":
            if not db().execute("SELECT usable FROM locations WHERE id=?", (source,)).fetchone()[0]:
                raise Problem("Materiais em local indisponível não podem ser emprestados.", 409)
            if not assignee:
                raise Problem("Informe quem recebeu o empréstimo.")
            deadline = due_date(data)
            db().execute("INSERT INTO loans(item_id,quantity,assignee,due_date,created_at) VALUES(?,?,?,?,?)", (item_id, quantity, assignee, deadline, now()))
        if kind == "return":
            loan_id = integer(data, "loan_id", 1)
            loan = db().execute("SELECT * FROM loans WHERE id=? AND item_id=?", (loan_id, item_id)).fetchone()
            if not loan or quantity > loan["quantity"] - loan["returned"]:
                raise Problem("Quantidade de devolução superior ao empréstimo pendente.", 409)
            assignee = loan["assignee"]
            db().execute("UPDATE loans SET returned=returned+? WHERE id=?", (quantity, loan_id))
        if source:
            change_balance(item_id, source, -quantity)
        if destination:
            change_balance(item_id, destination, quantity)
        record_movement(item_id, kind, quantity, reason, source, destination, assignee=assignee, ticket_id=ticket_id)
    else:
        if kind == "in":
            destination = location(data.get("destination_id"))
            add_asset(item_id, data, destination, reason, ticket_id)
        else:
            asset_id = integer(data, "asset_id", 1)
            asset = db().execute("SELECT * FROM assets WHERE id=? AND item_id=?", (asset_id, item_id)).fetchone()
            if not asset:
                raise Problem("Equipamento não encontrado.", 404)
            source = asset["location_id"]
            state = asset["state"]
            deadline = None
            if kind in ("loan", "out") and state == "available":
                if not db().execute("SELECT usable FROM locations WHERE id=?", (source,)).fetchone()[0]:
                    raise Problem("Equipamento em local indisponível não pode ser entregue para uso.", 409)
                if not assignee:
                    raise Problem("Informe o responsável pelo equipamento.")
                state = "in_use"
                deadline = due_date(data)
            elif kind == "return" and state == "in_use":
                state, destination = "available", location(data.get("destination_id"))
            elif kind == "transfer" and state == "available":
                destination = location(data.get("destination_id"))
                if source == destination:
                    raise Problem("Origem e destino devem ser diferentes.")
            elif kind == "maintenance" and state in ("available", "in_use"):
                state, destination = "maintenance", location(data.get("destination_id"))
            elif kind == "restore" and state == "maintenance":
                state, destination = "available", location(data.get("destination_id"))
            elif kind == "retire" and state != "retired":
                state = "retired"
            else:
                raise Problem("O estado atual do equipamento não permite esta movimentação.", 409)
            db().execute("UPDATE assets SET state=?,location_id=?,assignee=?,due_date=?,condition=? WHERE id=?", (state, destination if destination is not None else source, assignee if state == "in_use" else "", deadline,
                         text(data, "condition", 100, default=asset["condition"]), asset_id))
            record_movement(item_id, kind, 1, reason, source, destination, asset_id, assignee, ticket_id)
    db().execute("UPDATE items SET updated_at=? WHERE id=?", (now(), item_id))
    reconcile_alert(item_id)
    return {"message": "Movimentação registrada."}, 201
