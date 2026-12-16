import json
import math
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from flask import g
from .db import obter_banco, agora_utc
from .security import ErroDaAplicacao, exigir_permissao, registrar_auditoria


def ler_texto(dados, campo, limite=160, obrigatorio=False, padrao=""):
    """Lê, valida e normaliza um campo de texto recebido pela API."""
    valor = dados.get(campo, padrao)
    if (
        not isinstance(valor, str)
        or len(valor.strip()) > limite
        or (obrigatorio and not valor.strip())
    ):
        raise ErroDaAplicacao(
            f"Campo {campo}: texto inválido ou acima de {limite} caracteres."
        )
    return valor.strip()


def ler_foco_da_foto(dados, campo, minimo, maximo, padrao):
    valor = dados.get(campo, padrao)
    if isinstance(valor, bool):
        raise ErroDaAplicacao("Ajuste de imagem inválido.")
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        raise ErroDaAplicacao("Ajuste de imagem inválido.")
    if not math.isfinite(numero) or not minimo <= numero <= maximo:
        raise ErroDaAplicacao("Ajuste de imagem fora do limite permitido.")
    return round(numero, 2)


def ler_modo_de_recorte(dados, padrao=False):
    valor = dados.get("photo_crop_enabled", padrao)
    if not isinstance(valor, bool):
        raise ErroDaAplicacao("Ajuste de imagem inválido.")
    return int(valor)


def ler_inteiro(dados, campo, minimo=0, maximo=1000000, padrao=None):
    """Lê um número inteiro e verifica se está dentro dos limites permitidos."""
    valor = dados.get(campo, padrao)
    if isinstance(valor, bool) or not isinstance(valor, int) or not minimo <= valor <= maximo:
        raise ErroDaAplicacao(f"Campo {campo}: informe um inteiro entre {minimo} e {maximo}.")
    return valor


def validar_localizacao(valor):
    """Confirma que o identificador informado pertence a uma localização existente."""
    if type(valor) is not int or not 1 <= valor <= 2**63 - 1:
        raise ErroDaAplicacao("Selecione uma localização válida.")
    if not obter_banco().execute("SELECT 1 FROM locations WHERE id=?", (valor,)).fetchone():
        raise ErroDaAplicacao("Selecione uma localização válida.")
    return valor


def validar_categoria_oficial(valor):
    """Aceita apenas categorias ativas do catálogo."""
    if not isinstance(valor, str) or not obter_banco().execute(
        "SELECT 1 FROM categories WHERE name=? COLLATE NOCASE AND active=1", (valor,)
    ).fetchone():
        categorias_disponiveis = ", ".join(categoria["name"] for categoria in listar_categorias())
        raise ErroDaAplicacao(
            f"Selecione uma categoria oficial: {categorias_disponiveis}."
        )
    return obter_banco().execute(
        "SELECT name FROM categories WHERE name=? COLLATE NOCASE AND active=1", (valor,)
    ).fetchone()["name"]


def listar_categorias(incluir_inativas=False):
    """Lista categorias ativas para o catálogo e a administração."""
    filtro = "" if incluir_inativas else "WHERE active=1"
    return [dict(linha) for linha in obter_banco().execute(
        f"SELECT id,name,active FROM categories {filtro} ORDER BY name COLLATE NOCASE"
    )]


def buscar_item_ou_erro(item_id):
    """Busca um item ou informa à rota que ele não existe."""
    item = obter_banco().execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if item is None:
        raise ErroDaAplicacao("Item não encontrado.", 404)
    return dict(item)


def listar_localizacoes():
    """Lista localizações e monta o caminho completo de cada uma."""
    locais = [dict(linha) for linha in obter_banco().execute(
        "SELECT * FROM locations ORDER BY name COLLATE NOCASE"
    )]
    local_por_id = {local["id"]: local for local in locais}
    for local in locais:
        partes_do_caminho = [local["name"]]
        id_pai = local["parent_id"]
        while id_pai in local_por_id:
            partes_do_caminho.insert(0, local_por_id[id_pai]["name"])
            id_pai = local_por_id[id_pai]["parent_id"]
        local["path"] = " / ".join(partes_do_caminho)
    return sorted(locais, key=lambda local: local["path"].casefold())


def listar_itens(consulta="", categoria="", somente_abaixo_do_minimo=False):
    """Lista itens com saldos calculados e filtros do catálogo aplicados."""
    linhas_do_banco = obter_banco().execute(
        """
        SELECT
            i.*,
            CASE
                WHEN i.mode = 'bulk' THEN COALESCE((
                    SELECT SUM(b.quantity)
                    FROM balances b
                    JOIN locations l ON l.id = b.location_id
                    WHERE b.item_id = i.id AND l.usable = 1
                ), 0)
                ELSE (
                    SELECT COUNT(*)
                    FROM assets a
                    JOIN locations l ON l.id = a.location_id
                    WHERE a.item_id = i.id
                      AND a.state = 'available'
                      AND l.usable = 1
                )
            END AS available,
            CASE
                WHEN i.mode = 'bulk' THEN COALESCE((
                    SELECT SUM(b.quantity)
                    FROM balances b
                    WHERE b.item_id = i.id
                ), 0)
                ELSE (
                    SELECT COUNT(*)
                    FROM assets a
                    WHERE a.item_id = i.id AND a.state != 'retired'
                )
            END AS stored,
            CASE
                WHEN i.mode = 'bulk' THEN COALESCE((
                    SELECT SUM(quantity - returned)
                    FROM loans
                    WHERE item_id = i.id
                ), 0)
                ELSE (
                    SELECT COUNT(*)
                    FROM assets
                    WHERE item_id = i.id AND state = 'in_use'
                )
            END AS assigned,
            (
                SELECT COUNT(*)
                FROM assets
                WHERE item_id = i.id AND state = 'maintenance'
            ) AS maintenance
        FROM items i
        ORDER BY i.name COLLATE NOCASE
        """
    ).fetchall()
    itens = []
    for linha in linhas_do_banco:
        item = dict(linha)
        item["low"] = item["available"] <= item["minimum"]
        item["replenish"] = max(0, item["target"] - item["available"])
        campos_de_busca = (
            "sku",
            "name",
            "category",
            "manufacturer",
            "model",
            "specifications",
        )
        texto_de_busca = " ".join(
            str(item[campo]) for campo in campos_de_busca
        ).casefold()
        if consulta and not all(termo in texto_de_busca for termo in consulta.casefold().split()):
            continue
        if categoria and categoria != item["category"]:
            continue
        if somente_abaixo_do_minimo and not item["low"]:
            continue
        itens.append(item)
    return itens


def atualizar_alerta_de_estoque(item_id):
    """Abre, atualiza ou encerra o alerta conforme o saldo atual do item."""
    item = next(item for item in listar_itens() if item["id"] == item_id)
    alerta_ativo = obter_banco().execute(
        "SELECT * FROM alerts WHERE item_id=? AND resolved_at IS NULL", (item_id,)
    ).fetchone()
    if not item["low"]:
        if alerta_ativo:
            obter_banco().execute("UPDATE alerts SET resolved_at=? WHERE id=?", (agora_utc(), alerta_ativo["id"]))
            obter_banco().execute("UPDATE deliveries SET status='cancelled' WHERE alert_id=? AND status IN ('pending','failed')", (alerta_ativo["id"],))
        return
    gravidade = "empty" if item["available"] == 0 else "low"
    if alerta_ativo:
        id_alerta = alerta_ativo["id"]
        obter_banco().execute("UPDATE alerts SET severity=?,available=? WHERE id=?", (gravidade, item["available"], id_alerta))
    else:
        id_alerta = obter_banco().execute("INSERT INTO alerts(item_id,severity,available,opened_at) VALUES(?,?,?,?)", (item_id, gravidade, item["available"], agora_utc())).lastrowid
    obter_banco().execute("INSERT OR IGNORE INTO deliveries(alert_id,severity) VALUES(?,?)", (id_alerta, gravidade))


def listar_movimentacoes(item_id=None, limite=100):
    """Lista o histórico, opcionalmente filtrado por item e quantidade de linhas."""
    consulta_sql = """SELECT m.*,i.name item_name,i.sku,i.unit,a.tag,l1.name source_name,l2.name destination_name
     FROM movements m JOIN items i ON i.id=m.item_id LEFT JOIN assets a ON a.id=m.asset_id
     LEFT JOIN locations l1 ON l1.id=m.source_id LEFT JOIN locations l2 ON l2.id=m.destination_id"""
    filtro_item = " WHERE m.item_id=?" if item_id else ""
    parametros = (item_id, limite) if item_id else (limite,)
    consulta = consulta_sql + filtro_item + " ORDER BY m.id DESC LIMIT ?"
    return [dict(linha) for linha in obter_banco().execute(consulta, parametros)]


def listar_devolucoes_pendentes():
    """Lista empréstimos ainda não devolvidos e indica prazos vencidos."""
    consulta_sql = """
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
    return [dict(linha) for linha in obter_banco().execute(consulta_sql)]


def registrar_movimentacao(
    item_id,
    tipo,
    quantidade,
    motivo,
    origem=None,
    destino=None,
    patrimonio_id=None,
    responsavel="",
    chamado_id=None,
):
    """Grava a movimentação com a identidade do usuário e o horário atual."""
    obter_banco().execute(
        "INSERT INTO movements(item_id,asset_id,kind,quantity,source_id,destination_id,actor,actor_name,assignee,reason,ticket_id,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            item_id,
            patrimonio_id,
            tipo,
            quantidade,
            origem,
            destino,
            g.actor["id"],
            g.actor["name"],
            responsavel,
            motivo,
            chamado_id,
            agora_utc(),
        ),
    )


def alterar_saldo(item_id, localizacao_id, variacao):
    """Soma ou subtrai unidades sem permitir saldo negativo."""
    if variacao > 0:
        obter_banco().execute("INSERT INTO balances VALUES(?,?,?) ON CONFLICT(item_id,location_id) DO UPDATE SET quantity=quantity+excluded.quantity", (item_id, localizacao_id, variacao))
    else:
        linhas_alteradas = obter_banco().execute("UPDATE balances SET quantity=quantity+? WHERE item_id=? AND location_id=? AND quantity>=?", (variacao, item_id, localizacao_id, -variacao)).rowcount
        if linhas_alteradas != 1:
            raise ErroDaAplicacao("Saldo insuficiente nesta localização. Confira o estoque.", 409)


def validar_prazo_devolucao(dados):
    """Valida a data de devolução opcional de um empréstimo."""
    prazo = dados.get("due_date") or None
    if prazo:
        try:
            if not isinstance(prazo, str) or date.fromisoformat(prazo) < datetime.now(timezone(timedelta(hours=-3))).date():
                raise ValueError()
        except (ValueError, TypeError):
            raise ErroDaAplicacao("Prazo de devolução inválido ou anterior a hoje.")
    return prazo


def adicionar_patrimonio(item_id, dados, destino, motivo, chamado_id=None):
    """Cadastra um equipamento individual e registra sua entrada no estoque."""
    numero_de_serie = ler_texto(dados, "serial", 160) or None
    etiqueta = ler_texto(dados, "tag", 80) or "TI-" + uuid.uuid4().hex[:10].upper()
    condicao = ler_texto(dados, "condition", 100, padrao="Não testado") or "Não testado"
    id_do_patrimonio = obter_banco().execute(
        "INSERT INTO assets(item_id,tag,serial,state,location_id,condition,created_at) VALUES(?,?,?,'available',?,?,?)",
        (item_id, etiqueta, numero_de_serie, destino, condicao, agora_utc()),
    ).lastrowid
    registrar_movimentacao(
        item_id,
        "in",
        1,
        motivo,
        destino=destino,
        patrimonio_id=id_do_patrimonio,
        chamado_id=chamado_id,
    )
    return id_do_patrimonio


def anexar_fotos(item_id, ids_das_fotos):
    """Associa fotos à ficha sem duplicar imagens já cadastradas."""
    if not isinstance(ids_das_fotos, list):
        raise ErroDaAplicacao("Lista de fotos inválida.")
    for id_da_foto in ids_das_fotos:
        if not isinstance(id_da_foto, str) or not obter_banco().execute("SELECT 1 FROM photos WHERE id=?", (id_da_foto,)).fetchone():
            raise ErroDaAplicacao("Foto não encontrada.", 404)
        obter_banco().execute("INSERT OR IGNORE INTO item_photos(item_id,photo_id) VALUES(?,?)", (item_id, id_da_foto))
    if ids_das_fotos:
        obter_banco().execute("UPDATE items SET photo_id=COALESCE(photo_id,?) WHERE id=?", (ids_das_fotos[0], item_id))


def listar_fotos(item):
    """Retorna a foto principal e as demais fotos da ficha sem repetição."""
    fotos = [item["photo_id"]] if item["photo_id"] else []
    fotos.extend(linha["photo_id"] for linha in obter_banco().execute(
        "SELECT photo_id FROM item_photos WHERE item_id=? ORDER BY id", (item["id"],)))
    return list(dict.fromkeys(fotos))


def cadastrar_item(dados):
    """Cria a ficha do item e registra seu saldo inicial na mesma operação."""
    tipo_de_controle = dados.get("mode")
    if tipo_de_controle not in ("bulk", "individual"):
        raise ErroDaAplicacao("Selecione controle por quantidade ou individual.")
    campos = {chave: ler_texto(dados, chave, limite, obrigatorio) for chave, limite, obrigatorio in (
        ("name", 180, True), ("category", 80, True), ("manufacturer", 100, False),
        ("model", 120, False), ("specifications", 3000, False))}
    campos["category"] = validar_categoria_oficial(campos["category"])
    sku = ler_texto(dados, "sku", 80) or "IT-" + uuid.uuid4().hex[:8].upper()
    minimo = ler_inteiro(dados, "minimum", padrao=0)
    meta = ler_inteiro(dados, "target", minimo=minimo, padrao=minimo)
    unidade = ler_texto(dados, "unit", 20, padrao="un") or "un"
    if tipo_de_controle == "individual" and unidade != "un":
        raise ErroDaAplicacao("Equipamentos individuais devem usar a unidade 'un'.")
    id_da_foto = dados.get("photo_id") or None
    foco_x = ler_foco_da_foto(dados, "photo_crop_x", 0, 100, 50)
    foco_y = ler_foco_da_foto(dados, "photo_crop_y", 0, 100, 50)
    zoom = ler_foco_da_foto(dados, "photo_zoom", 1, 3, 1)
    recorte_ativo = ler_modo_de_recorte(dados)
    if id_da_foto and not obter_banco().execute("SELECT 1 FROM photos WHERE id=?", (str(id_da_foto),)).fetchone():
        raise ErroDaAplicacao("Foto não encontrada.")
    instante = agora_utc()
    id_do_item = obter_banco().execute(
        "INSERT INTO items(sku,name,category,manufacturer,model,specifications,mode,unit,minimum,target,photo_id,photo_crop_x,photo_crop_y,photo_zoom,photo_crop_enabled,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (sku, campos["name"], campos["category"], campos["manufacturer"], campos["model"], campos["specifications"], tipo_de_controle, unidade, minimo, meta, id_da_foto, foco_x, foco_y, zoom, recorte_ativo, instante, instante),
    ).lastrowid
    if tipo_de_controle == "bulk":
        quantidade = ler_inteiro(dados, "quantity", padrao=0)
        if quantidade:
            localizacao_destino = validar_localizacao(dados.get("location_id"))
            alterar_saldo(id_do_item, localizacao_destino, quantidade)
            registrar_movimentacao(id_do_item, "in", quantidade, "Contagem inicial confirmada", destino=localizacao_destino)
    else:
        patrimonios = dados.get("assets", [])
        if not isinstance(patrimonios, list) or len(patrimonios) > 100 or any(not isinstance(patrimonio, dict) for patrimonio in patrimonios):
            raise ErroDaAplicacao("Envie até 100 equipamentos por cadastro.")
        if patrimonios:
            localizacao_destino = validar_localizacao(dados.get("location_id"))
            for patrimonio in patrimonios:
                adicionar_patrimonio(id_do_item, patrimonio, localizacao_destino, "Contagem inicial confirmada")
    anexar_fotos(id_do_item, dados.get("photo_ids", []))
    registrar_auditoria("item_created", id_do_item, {"mode": tipo_de_controle})
    atualizar_alerta_de_estoque(id_do_item)
    return {"id": id_do_item, "message": "Item cadastrado e estoque registrado."}, 201


def atualizar_item(item_id, dados):
    cadastro_atual = buscar_item_ou_erro(item_id)
    campos_atualizados = {}
    if "photo_id" in dados:
        id_da_foto = ler_texto(dados, "photo_id", 32, True)
        if not obter_banco().execute("SELECT 1 FROM photos WHERE id=?", (id_da_foto,)).fetchone():
            raise ErroDaAplicacao("Foto não encontrada.", 404)
        campos_atualizados["photo_id"] = id_da_foto
    campos_atualizados["photo_crop_x"] = ler_foco_da_foto(dados, "photo_crop_x", 0, 100, cadastro_atual["photo_crop_x"])
    campos_atualizados["photo_crop_y"] = ler_foco_da_foto(dados, "photo_crop_y", 0, 100, cadastro_atual["photo_crop_y"])
    campos_atualizados["photo_zoom"] = ler_foco_da_foto(dados, "photo_zoom", 1, 3, cadastro_atual["photo_zoom"])
    campos_atualizados["photo_crop_enabled"] = ler_modo_de_recorte(dados, bool(cadastro_atual["photo_crop_enabled"]))
    for chave, limite in (("name", 180), ("category", 80), ("manufacturer", 100), ("model", 120), ("specifications", 3000), ("unit", 20)):
        campos_atualizados[chave] = ler_texto(dados, chave, limite, chave in ("name", "category", "unit"), padrao=cadastro_atual[chave])
    campos_atualizados["category"] = validar_categoria_oficial(campos_atualizados["category"])
    campos_atualizados["minimum"] = ler_inteiro(dados, "minimum", padrao=cadastro_atual["minimum"])
    campos_atualizados["target"] = ler_inteiro(dados, "target", minimo=campos_atualizados["minimum"], padrao=cadastro_atual["target"])
    if campos_atualizados["unit"] != cadastro_atual["unit"]:
        raise ErroDaAplicacao("A unidade de um item com histórico deve ser mantida. Cadastre outra variante para mudar a unidade.")
    obter_banco().execute("UPDATE items SET " + ",".join(f"{chave}=?" for chave in campos_atualizados) + ",updated_at=? WHERE id=?", (*campos_atualizados.values(), agora_utc(), item_id))
    anexar_fotos(item_id, dados.get("photo_ids", []))
    registrar_auditoria("item_updated", item_id, campos_atualizados)
    atualizar_alerta_de_estoque(item_id)
    return {"message": "Cadastro atualizado."}


def excluir_item(item_id):
    """Remove o item e seus registros dependentes; retorna fotos exclusivas para apagar do disco."""
    item = buscar_item_ou_erro(item_id)
    banco = obter_banco()
    fotos_do_item = listar_fotos(item)
    if fotos_do_item:
        marcas = ",".join("?" for _ in fotos_do_item)
        fotos_exclusivas = banco.execute(
            f"""SELECT id,filename FROM photos WHERE id IN ({marcas})
                AND NOT EXISTS (SELECT 1 FROM items WHERE photo_id=photos.id AND id<>?)
                AND NOT EXISTS (SELECT 1 FROM item_photos WHERE photo_id=photos.id AND item_id<>?)""",
            (*fotos_do_item, item_id, item_id),
        ).fetchall()
    else:
        fotos_exclusivas = []

    banco.execute("DELETE FROM deliveries WHERE alert_id IN (SELECT id FROM alerts WHERE item_id=?)", (item_id,))
    banco.execute("DELETE FROM alerts WHERE item_id=?", (item_id,))
    banco.execute("DELETE FROM loans WHERE item_id=?", (item_id,))
    # O histórico é imutável durante o uso normal, mas precisa acompanhar a exclusão integral do item.
    banco.execute("DROP TRIGGER IF EXISTS movements_no_delete")
    banco.execute("DELETE FROM movements WHERE item_id=?", (item_id,))
    banco.execute("CREATE TRIGGER movements_no_delete BEFORE DELETE ON movements BEGIN SELECT RAISE(ABORT,'Histórico imutável'); END")
    banco.execute("DELETE FROM assets WHERE item_id=?", (item_id,))
    banco.execute("DELETE FROM balances WHERE item_id=?", (item_id,))
    banco.execute("DELETE FROM item_photos WHERE item_id=?", (item_id,))
    banco.execute("DELETE FROM items WHERE id=?", (item_id,))
    for foto in fotos_exclusivas:
        banco.execute("DELETE FROM analyses WHERE photo_id=?", (foto["id"],))
        banco.execute("DELETE FROM photos WHERE id=?", (foto["id"],))
    registrar_auditoria("item_deleted", item_id)
    return {"message": "Item e dados associados excluídos."}, [foto["filename"] for foto in fotos_exclusivas]


def movimentar_item(item_id, dados):
    item = buscar_item_ou_erro(item_id)
    tipo = ler_texto(dados, "kind", 30, True)
    motivo = ler_texto(dados, "reason", 1000, obrigatorio=tipo != "in")
    if tipo == "in" and not motivo:
        motivo = "Entrada de estoque"
    if tipo != "in" and len(motivo) < 3:
        raise ErroDaAplicacao("Descreva o motivo com pelo menos 3 caracteres.")
    responsavel = ler_texto(dados, "assignee", 160)
    chamado_id = dados.get("ticket_id") or None
    if chamado_id is not None:
        chamado_id = ler_inteiro({"ticket_id": chamado_id}, "ticket_id", 1, 2147483647)
    origem, destino = None, None
    if item["mode"] == "bulk":
        if tipo not in ("in", "out", "loan", "return", "transfer", "adjust_in", "adjust_out"):
            raise ErroDaAplicacao("Movimentação inválida para controle por quantidade.")
        if tipo.startswith("adjust"):
            exigir_permissao("admin")
        quantidade = ler_inteiro(dados, "quantity", 1)
        if tipo in ("out", "loan", "transfer", "adjust_out"):
            origem = validar_localizacao(dados.get("source_id"))
        if tipo in ("in", "return", "transfer", "adjust_in"):
            destino = validar_localizacao(dados.get("destination_id"))
        if tipo == "transfer" and origem == destino:
            raise ErroDaAplicacao("Origem e destino devem ser diferentes.")
        if tipo == "loan":
            if not obter_banco().execute("SELECT usable FROM locations WHERE id=?", (origem,)).fetchone()[0]:
                raise ErroDaAplicacao("Materiais em local indisponível não podem ser emprestados.", 409)
            if not responsavel:
                raise ErroDaAplicacao("Informe quem recebeu o empréstimo.")
            prazo = validar_prazo_devolucao(dados)
            obter_banco().execute("INSERT INTO loans(item_id,quantity,assignee,due_date,created_at) VALUES(?,?,?,?,?)", (item_id, quantidade, responsavel, prazo, agora_utc()))
        if tipo == "return":
            id_do_emprestimo = ler_inteiro(dados, "loan_id", 1)
            emprestimo = obter_banco().execute("SELECT * FROM loans WHERE id=? AND item_id=?", (id_do_emprestimo, item_id)).fetchone()
            if not emprestimo or quantidade > emprestimo["quantity"] - emprestimo["returned"]:
                raise ErroDaAplicacao("Quantidade de devolução superior ao empréstimo pendente.", 409)
            responsavel = emprestimo["assignee"]
            obter_banco().execute("UPDATE loans SET returned=returned+? WHERE id=?", (quantidade, id_do_emprestimo))
        if origem:
            alterar_saldo(item_id, origem, -quantidade)
        if destino:
            alterar_saldo(item_id, destino, quantidade)
        registrar_movimentacao(item_id, tipo, quantidade, motivo, origem, destino, responsavel=responsavel, chamado_id=chamado_id)
    else:
        if tipo == "in":
            destino = validar_localizacao(dados.get("destination_id"))
            adicionar_patrimonio(item_id, dados, destino, motivo, chamado_id)
        else:
            id_do_patrimonio = ler_inteiro(dados, "asset_id", 1)
            patrimonio = obter_banco().execute("SELECT * FROM assets WHERE id=? AND item_id=?", (id_do_patrimonio, item_id)).fetchone()
            if not patrimonio:
                raise ErroDaAplicacao("Equipamento não encontrado.", 404)
            origem = patrimonio["location_id"]
            situacao = patrimonio["state"]
            prazo = None
            if tipo in ("loan", "out") and situacao == "available":
                if not obter_banco().execute("SELECT usable FROM locations WHERE id=?", (origem,)).fetchone()[0]:
                    raise ErroDaAplicacao("Equipamento em local indisponível não pode ser entregue para uso.", 409)
                if not responsavel:
                    raise ErroDaAplicacao("Informe o responsável pelo equipamento.")
                situacao = "in_use"
                prazo = validar_prazo_devolucao(dados)
            elif tipo == "return" and situacao == "in_use":
                situacao, destino = "available", validar_localizacao(dados.get("destination_id"))
            elif tipo == "transfer" and situacao == "available":
                destino = validar_localizacao(dados.get("destination_id"))
                if origem == destino:
                    raise ErroDaAplicacao("Origem e destino devem ser diferentes.")
            elif tipo == "maintenance" and situacao in ("available", "in_use"):
                situacao, destino = "maintenance", validar_localizacao(dados.get("destination_id"))
            elif tipo == "restore" and situacao == "maintenance":
                situacao, destino = "available", validar_localizacao(dados.get("destination_id"))
            elif tipo == "retire" and situacao != "retired":
                situacao = "retired"
            else:
                raise ErroDaAplicacao("O estado atual do equipamento não permite esta movimentação.", 409)
            obter_banco().execute(
                "UPDATE assets SET state=?,location_id=?,assignee=?,due_date=?,condition=? WHERE id=?",
                (situacao, destino if destino is not None else origem, responsavel if situacao == "in_use" else "", prazo,
                 ler_texto(dados, "condition", 100, padrao=patrimonio["condition"]), id_do_patrimonio),
            )
            registrar_movimentacao(item_id, tipo, 1, motivo, origem, destino, id_do_patrimonio, responsavel, chamado_id)
    obter_banco().execute("UPDATE items SET updated_at=? WHERE id=?", (agora_utc(), item_id))
    atualizar_alerta_de_estoque(item_id)
    return {"message": "Movimentação registrada."}, 201
