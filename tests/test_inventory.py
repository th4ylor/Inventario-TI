import base64
import concurrent.futures
import hashlib
import hmac
import io
import json
import secrets
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from inventory.app import create_app
from inventory.db import obter_banco, inicializar_banco, transacao
from inventory.notifications import processar_alertas_pendentes
from inventory.security import criar_usuario


class TestesDoInventario(unittest.TestCase):
    def setUp(self):
        self.diretorio_temporario = tempfile.TemporaryDirectory()
        self.raiz_temporaria = Path(self.diretorio_temporario.name)
        self.aplicacao = create_app({"TESTING": True, "DATA_DIR": str(self.raiz_temporaria),
            "DATABASE": str(self.raiz_temporaria / "test.sqlite3"), "PHOTO_DIR": str(self.raiz_temporaria / "photos"),
            "SECRET_KEY": "test-only-session-key-" * 3, "INTEGRATION_ENABLED": True,
            "INTEGRATION_SHARED_KEY": "test-integration-key-" * 3,
            "OPENAI_API_KEY": "", "GROQ_API_KEY": "", "SMTP_HOST": "", "APP_ENV": "development"})
        self.cliente = self.aplicacao.test_client()
        self.token_csrf = self.cliente.get('/api/public-status').json['csrf']
        resultado = self.cliente.post('/api/auth/setup', json={'username':'test-admin','name':'Administrador de teste','password':'temporary-testing-password'}, headers={'X-CSRF-Token':self.token_csrf})
        self.assertEqual(resultado.status_code,201,resultado.json)
        self.token_csrf=resultado.json['csrf']
        self.localizacao = self.cliente.get('/api/locations').json['locations'][0]['id']

    def tearDown(self):
        self.diretorio_temporario.cleanup()

    def enviar_requisicao(self,caminho,dados,metodo='POST',chave=None,cliente_http=None,token_csrf=None):
        cliente_da_requisicao = cliente_http or self.cliente
        cabecalhos = {
            'X-CSRF-Token': token_csrf or self.token_csrf,
            'Idempotency-Key': chave or secrets.token_hex(16),
        }
        return cliente_da_requisicao.open(caminho,method=metodo,json=dados,headers=cabecalhos)

    def cadastrar_item_teste(self,quantidade=10,modo='bulk',minimo=3,meta=10,**campos_extras):
        dados_do_item={
            'name':'Adaptador de teste','category':'Rede','mode':modo,
            'minimum':minimo,'target':meta,'quantity':quantidade,
            'location_id':self.localizacao,
        }
        if modo=='individual':
            dados_do_item['assets']=[{'serial':f'TEST-{secrets.token_hex(4)}'} for _ in range(quantidade)]
        dados_do_item.update(campos_extras)
        resposta=self.enviar_requisicao('/api/items',dados_do_item)
        self.assertEqual(resposta.status_code,201,resposta.json)
        return resposta.json['id']

    def movimentar_item_teste(self,id_do_item,tipo_da_movimentacao,quantidade=1,**campos_extras):
        dados_da_movimentacao = {
            'kind':tipo_da_movimentacao,'quantity':quantidade,
            'source_id':self.localizacao,'destination_id':self.localizacao,
            'reason':'Movimentação de teste','assignee':'Colaborador de teste',
            **campos_extras,
        }
        return self.enviar_requisicao(f'/api/items/{id_do_item}/movements',dados_da_movimentacao)

    def consultar_detalhe(self,id_do_item):
        return self.cliente.get(f'/api/items/{id_do_item}').json

    def criar_cabecalhos_assinados(self,path,method='GET',payload=None,scopes=None,nonce=None,timestamp=None,key=None):
        identity=base64.urlsafe_b64encode(json.dumps({'id':'erp:123','name':'Operador de teste','scopes':scopes or ['read','write','move']}).encode()).decode().rstrip('=')
        content=json.dumps(payload).encode() if payload is not None else b''
        stamp=str(timestamp or int(time.time())); nonce=nonce or secrets.token_hex(16)
        canonical='\n'.join((method,path,stamp,nonce,identity,hashlib.sha256(content).hexdigest()))
        signature=hmac.new(self.aplicacao.config['INTEGRATION_SHARED_KEY'].encode(),canonical.encode(),hashlib.sha256).hexdigest()
        headers={'X-Inventory-Time':stamp,'X-Inventory-Nonce':nonce,'X-Inventory-Identity':identity,'X-Inventory-Signature':signature,'Idempotency-Key':key or secrets.token_hex(16),'Content-Type':'application/json'}
        return headers,content

    def test_inventario_comeca_vazio_e_configuracao_nao_pode_se_repetir(self):
        self.assertEqual(self.cliente.get('/api/summary').json['catalog_count'],0)
        self.assertEqual(self.enviar_requisicao('/api/auth/setup',{'username':'another','name':'Outra conta','password':'temporary-testing-password'}).status_code,409)

    def test_banco_recupera_localizacao_ausente_ao_reiniciar(self):
        database = self.aplicacao.config['DATABASE']
        with self.aplicacao.app_context(), transacao():
            obter_banco().execute('DELETE FROM locations')
        inicializar_banco(database)
        inicializar_banco(database)
        locations = self.cliente.get('/api/locations').json['locations']
        self.assertEqual([loc['name'] for loc in locations], ['Sala de TI'])
        self.localizacao = locations[0]['id']
        item = self.cadastrar_item_teste(quantidade=2)
        self.assertEqual(self.consultar_detalhe(item)['balances'][0]['location_id'], self.localizacao)
        self.assertEqual(self.movimentar_item_teste(item, 'in', destination_id=2**64).status_code, 400)
        self.assertEqual(self.consultar_detalhe(item)['item']['available'], 2)
        with self.aplicacao.app_context(), transacao():
            obter_banco().execute('UPDATE locations SET name=? WHERE id=?', ('Almoxarifado', self.localizacao))
        inicializar_banco(database)
        self.assertEqual([loc['name'] for loc in self.cliente.get('/api/locations').json['locations']], ['Almoxarifado'])

    def test_migracao_v1_remove_vinculos_de_capas_e_preserva_fotos_e_itens(self):
        database = self.raiz_temporaria / 'legacy.sqlite3'
        inicializar_banco(str(database))
        with closing(sqlite3.connect(database)) as conexao, conexao:
            conexao.execute(
                'INSERT INTO photos VALUES(?,?,?,?)',
                ('a' * 32, 'original.jpg', 'test-admin', '2026-01-01T00:00:00+00:00'),
            )
            conexao.execute(
                'INSERT INTO photos VALUES(?,?,?,?)',
                ('b' * 32, 'cover.jpg', 'test-admin', '2026-01-01T00:00:00+00:00'),
            )
            conexao.execute(
                "INSERT INTO items(sku,name,category,mode,photo_id,created_at,updated_at) "
                "VALUES('LEGACY-1','Item legado','Rede','bulk',?,?,?)",
                ('a' * 32, '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00'),
            )
            conexao.execute(
                'CREATE TABLE illustrations ('
                'photo_id TEXT PRIMARY KEY REFERENCES photos(id), '
                'cover_id TEXT REFERENCES photos(id), lease TEXT, started INTEGER NOT NULL)'
            )
            conexao.execute(
                'INSERT INTO illustrations(photo_id,cover_id,lease,started) VALUES(?,?,?,?)',
                ('a' * 32, 'b' * 32, None, 0),
            )
            conexao.execute('PRAGMA user_version=1')

        inicializar_banco(str(database))

        with closing(sqlite3.connect(database)) as conexao, conexao:
            self.assertEqual(conexao.execute('PRAGMA user_version').fetchone()[0], 3)
            self.assertIsNone(
                conexao.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='illustrations'"
                ).fetchone()
            )
            self.assertEqual(
                conexao.execute("SELECT photo_id FROM items WHERE sku='LEGACY-1'").fetchone()[0],
                'a' * 32,
            )
            self.assertEqual(conexao.execute('SELECT COUNT(*) FROM photos').fetchone()[0], 2)

    def test_migracao_v2_para_v3_preserva_itens_e_adiciona_enquadramento(self):
        database = self.raiz_temporaria / 'version-2.sqlite3'
        with closing(sqlite3.connect(database)) as conexao, conexao:
            conexao.execute(
                'CREATE TABLE items ('
                'id INTEGER PRIMARY KEY, sku TEXT NOT NULL UNIQUE, name TEXT NOT NULL, '
                'category TEXT NOT NULL, manufacturer TEXT NOT NULL DEFAULT \'\', '
                'model TEXT NOT NULL DEFAULT \'\', specifications TEXT NOT NULL DEFAULT \'\', '
                'mode TEXT NOT NULL, unit TEXT NOT NULL DEFAULT \'un\', '
                'minimum INTEGER NOT NULL DEFAULT 0, target INTEGER NOT NULL DEFAULT 0, '
                'photo_id TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)'
            )
            conexao.execute(
                "INSERT INTO items(sku,name,category,mode,created_at,updated_at) "
                "VALUES('PRESERVE-1','Item preservado','Rede','bulk','created','updated')"
            )
            conexao.execute('PRAGMA user_version=2')

        inicializar_banco(str(database))

        with closing(sqlite3.connect(database)) as conexao, conexao:
            self.assertEqual(conexao.execute('PRAGMA user_version').fetchone()[0], 3)
            self.assertEqual(
                conexao.execute(
                    'SELECT sku,name,photo_crop_x,photo_crop_y,photo_zoom,photo_crop_enabled '
                    'FROM items'
                ).fetchone(),
                ('PRESERVE-1', 'Item preservado', 50.0, 50.0, 1.0, 0),
            )

    def test_banco_v3_existente_e_aceito_sem_perder_enquadramento(self):
        database = self.raiz_temporaria / 'version-3.sqlite3'
        inicializar_banco(str(database))
        with closing(sqlite3.connect(database)) as conexao, conexao:
            conexao.execute(
                "INSERT INTO items(sku,name,category,mode,created_at,updated_at,"
                "photo_crop_x,photo_crop_y,photo_zoom,photo_crop_enabled) "
                "VALUES('PRESERVE-3','Item com enquadramento','Rede','bulk','created','updated',"
                "25,75,2,1)"
            )

        inicializar_banco(str(database))

        with closing(sqlite3.connect(database)) as conexao, conexao:
            self.assertEqual(conexao.execute('PRAGMA user_version').fetchone()[0], 3)
            self.assertEqual(
                conexao.execute(
                    'SELECT photo_crop_x,photo_crop_y,photo_zoom,photo_crop_enabled '
                    'FROM items WHERE sku=?',
                    ('PRESERVE-3',),
                ).fetchone(),
                (25.0, 75.0, 2.0, 1),
            )

    def test_entrada_sem_motivo_adiciona_estoque_e_registra_historico(self):
        item = self.cadastrar_item_teste(quantidade=0)
        entry = {'kind':'in', 'quantity':10, 'destination_id':self.localizacao}
        self.assertEqual(self.enviar_requisicao(f'/api/items/{item}/movements', entry).status_code, 201)
        detail = self.consultar_detalhe(item)
        self.assertEqual(detail['item']['available'], 10)
        self.assertEqual(detail['movements'][0]['reason'], 'Entrada de estoque')
        self.assertEqual(self.movimentar_item_teste(item, 'in', reason=' ').status_code, 201)
        self.assertEqual(self.movimentar_item_teste(item, 'out', reason='').status_code, 400)

    def test_excesso_de_saida_reverte_e_repeticao_identica_ocorre_uma_vez(self):
        item=self.cadastrar_item_teste(10); payload={'kind':'out','quantity':4,'source_id':self.localizacao,'reason':'Entrega de teste'}
        key=secrets.token_hex(16)
        first=self.enviar_requisicao(f'/api/items/{item}/movements',payload,chave=key)
        self.assertEqual(first.status_code,201)
        second=self.enviar_requisicao(f'/api/items/{item}/movements',payload,chave=key)
        self.assertEqual(second.json,first.json)
        self.assertEqual(self.consultar_detalhe(item)['item']['available'],6)
        self.assertEqual(self.movimentar_item_teste(item,'out',7).status_code,409)
        self.assertEqual(self.consultar_detalhe(item)['item']['available'],6)
        changed=self.enviar_requisicao(f'/api/items/{item}/movements',{**payload,'quantity':2},chave=key)
        self.assertEqual(changed.status_code,409)

    def test_devolucao_de_emprestimo_nao_cria_estoque(self):
        item=self.cadastrar_item_teste(5)
        self.assertEqual(self.movimentar_item_teste(item,'loan',3).status_code,201)
        detail=self.consultar_detalhe(item);loan=detail['loans'][0]['id']
        self.assertEqual(detail['item']['available'],2)
        self.assertEqual(detail['item']['assigned'],3)
        self.assertEqual(self.movimentar_item_teste(item,'return',4,loan_id=loan).status_code,409)
        self.assertEqual(self.movimentar_item_teste(item,'return',2,loan_id=loan).status_code,201)
        self.assertEqual(self.movimentar_item_teste(item,'return',2,loan_id=loan).status_code,409)
        self.assertEqual(self.consultar_detalhe(item)['item']['available'],4)

    def test_emprestimo_falho_nao_deixa_registro(self):
        item=self.cadastrar_item_teste(1)
        self.assertEqual(self.movimentar_item_teste(item,'loan',2).status_code,409)
        self.assertEqual(self.consultar_detalhe(item)['loans'],[])

    def test_pendencias_correspondem_ao_resumo_apos_devolucoes_parciais_e_totais(self):
        cable = self.cadastrar_item_teste(8, unit='m')
        device = self.cadastrar_item_teste(1, modo='individual', minimo=0, meta=1)
        asset = self.consultar_detalhe(device)['assets'][0]['id']
        self.assertEqual(self.movimentar_item_teste(cable, 'loan', 5).status_code, 201)
        self.assertEqual(self.movimentar_item_teste(device, 'loan', asset_id=asset).status_code, 201)
        loan = self.consultar_detalhe(cable)['loans'][0]['id']
        self.assertEqual(self.movimentar_item_teste(cable, 'return', 2, loan_id=loan).status_code, 201)
        rows = self.cliente.get('/api/movements?view=pending').json['deliveries']
        self.assertEqual(len(rows), self.cliente.get('/api/summary').json['active_loans'])
        self.assertEqual({(r['item_id'], r['quantity'], r['unit'], r['asset_id']) for r in rows},
                         {(cable, 3, 'm', None), (device, 1, 'un', asset)})
        self.assertEqual(self.movimentar_item_teste(cable, 'return', 3, loan_id=loan).status_code, 201)
        self.assertEqual(self.movimentar_item_teste(device, 'return', asset_id=asset).status_code, 201)
        self.assertEqual(self.cliente.get('/api/movements?view=pending').json['deliveries'], [])

    def test_transferencias_quarentena_e_localizacoes_hierarquicas(self):
        quarantine=self.enviar_requisicao('/api/locations',{'name':'Quarentena','parent_id':self.localizacao,'usable':False}).json['id']
        child=self.enviar_requisicao('/api/locations',{'name':'Caixa','parent_id':quarantine,'usable':True}).json['id']
        locations=self.cliente.get('/api/locations').json['locations']
        self.assertEqual(next(row for row in locations if row['id']==child)['usable'],0)
        item=self.cadastrar_item_teste(5)
        self.assertEqual(self.movimentar_item_teste(item,'transfer',4,destination_id=child).status_code,201)
        detail=self.consultar_detalhe(item)
        self.assertEqual(detail['item']['available'],1)
        self.assertEqual(sum(row['quantity'] for row in detail['balances']),5)
        self.assertEqual(self.movimentar_item_teste(item,'transfer',1).status_code,400)

    def test_ciclo_de_vida_do_patrimonio_e_impede_dupla_atribuicao(self):
        item=self.cadastrar_item_teste(1,'individual',minimo=0,meta=1)
        asset=self.consultar_detalhe(item)['assets'][0]['id']
        self.assertEqual(self.movimentar_item_teste(item,'loan',asset_id=asset).status_code,201)
        self.assertEqual(self.movimentar_item_teste(item,'loan',asset_id=asset).status_code,409)
        self.assertEqual(self.consultar_detalhe(item)['item']['available'],0)
        self.assertEqual(self.movimentar_item_teste(item,'maintenance',asset_id=asset).status_code,201)
        self.assertEqual(self.movimentar_item_teste(item,'return',asset_id=asset).status_code,409)
        self.assertEqual(self.movimentar_item_teste(item,'restore',asset_id=asset).status_code,201)
        self.assertEqual(self.consultar_detalhe(item)['item']['available'],1)
        self.assertEqual(self.movimentar_item_teste(item,'retire',asset_id=asset).status_code,201)
        self.assertEqual(self.movimentar_item_teste(item,'restore',asset_id=asset).status_code,409)

    def test_patrimonio_em_quarentena_nao_pode_ser_atribuido_e_unidade_nao_pode_mudar(self):
        quarantine=self.enviar_requisicao('/api/locations',{'name':'Quarentena','usable':False}).json['id']
        item=self.cadastrar_item_teste(1,'individual',minimo=0,meta=1)
        asset=self.consultar_detalhe(item)['assets'][0]['id']
        self.assertEqual(self.movimentar_item_teste(item,'transfer',asset_id=asset,destination_id=quarantine).status_code,201)
        self.assertEqual(self.movimentar_item_teste(item,'loan',asset_id=asset).status_code,409)
        self.assertEqual(self.enviar_requisicao(f'/api/items/{item}',{'unit':'m'},metodo='PATCH').status_code,400)
        bulk=self.cadastrar_item_teste(2,minimo=0,meta=1)
        self.assertEqual(self.movimentar_item_teste(bulk,'transfer',2,destination_id=quarantine).status_code,201)
        self.assertEqual(self.movimentar_item_teste(bulk,'loan',1,source_id=quarantine).status_code,409)

    def test_numero_de_serie_duplicado_reverte_item_e_unidades(self):
        self.cadastrar_item_teste(1,'individual',assets=[{'serial':'SERIAL-UNICO'}])
        before=self.cliente.get('/api/summary').json['catalog_count']
        response=self.enviar_requisicao('/api/items',{'name':'Outro modelo','category':'Rede','mode':'individual','location_id':self.localizacao,'assets':[{'serial':'NOVA-SERIE'},{'serial':'serial-unico'}]})
        self.assertEqual(response.status_code,409)
        self.assertEqual(self.cliente.get('/api/summary').json['catalog_count'],before)
        with self.aplicacao.app_context():self.assertIsNone(obter_banco().execute("SELECT 1 FROM assets WHERE serial='NOVA-SERIE'").fetchone())

    def test_ciclo_de_alertas_deduplica_registra_ciencia_e_rearma(self):
        item=self.cadastrar_item_teste(4,minimo=3,meta=8)
        self.assertEqual(len(self.cliente.get('/api/alerts').json['alerts']),0)
        self.movimentar_item_teste(item,'out',1)
        alert=self.cliente.get('/api/alerts').json['alerts'][0]
        self.assertEqual(alert['replenish'],5)
        self.assertEqual(self.enviar_requisicao(f"/api/alerts/{alert['id']}/acknowledge",{}).status_code,200)
        self.movimentar_item_teste(item,'out',1)
        self.assertEqual(len(self.cliente.get('/api/alerts').json['alerts']),1)
        self.movimentar_item_teste(item,'in',8)
        self.assertEqual(self.cliente.get('/api/alerts').json['alerts'],[])
        self.movimentar_item_teste(item,'out',8)
        new=self.cliente.get('/api/alerts').json['alerts'][0]
        self.assertNotEqual(new['id'],alert['id'])

    def test_validacao_de_fotos_acesso_privado_e_remocao_de_metadados(self):
        image=Image.new('RGB',(80,80),'white');stream=io.BytesIO();image.save(stream,format='PNG')
        response=self.enviar_requisicao('/api/photos',{'data_url':'data:image/png;base64,'+base64.b64encode(stream.getvalue()).decode()})
        self.assertEqual(response.status_code,201,response.json)
        photo_id=response.json['id'];photo=self.cliente.get('/api/photos/'+photo_id)
        self.assertEqual(photo.mimetype,'image/jpeg')
        photo.close()
        self.assertEqual(self.aplicacao.test_client().get('/api/photos/'+photo_id).status_code,401)
        self.assertEqual(self.enviar_requisicao('/api/photos',{'data_url':'data:image/png;base64,'+base64.b64encode(b'not-an-image').decode()}).status_code,400)
        self.assertEqual(self.enviar_requisicao('/api/photos/'+photo_id+'/analyze',{}).status_code,503)

    def test_galeria_adiciona_fotos_a_item_antigo_e_rejeita_lote_parcial(self):
        stream = io.BytesIO()
        Image.new("RGB", (32, 32)).save(stream, "JPEG")
        data = {"data_url":"data:image/jpeg;base64,"+base64.b64encode(stream.getvalue()).decode()}
        a,b,c = [self.enviar_requisicao("/api/photos", data).json["id"] for _ in range(3)]
        item = self.cadastrar_item_teste(photo_id=a)
        url = f"/api/items/{item}"
        self.assertEqual(self.enviar_requisicao(url, {"photo_ids":[b,c,b]}, metodo="PATCH").status_code, 200)
        self.assertEqual(self.consultar_detalhe(item)["photo_ids"], [a,b,c])
        new = self.cadastrar_item_teste(photo_ids=[b,a])
        self.assertEqual(self.consultar_detalhe(new)["item"]["photo_id"], b)
        self.assertEqual(self.enviar_requisicao(f"/api/items/{new}", {"photo_ids":[c,"invalid"]}, metodo="PATCH").status_code, 404)
        self.assertEqual(self.consultar_detalhe(new)["photo_ids"], [b,a])

    def test_css_legado_continua_disponivel_para_paginas_em_cache(self):
        response = self.cliente.get('/app.css')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, 'text/css')
        response.close()

    def test_analise_de_ia_nao_altera_inventario_e_reutiliza_resultado(self):
        stream=io.BytesIO();Image.new('RGB',(50,50)).save(stream,format='JPEG')
        photo_id=self.enviar_requisicao('/api/photos',{'data_url':'data:image/jpeg;base64,'+base64.b64encode(stream.getvalue()).decode()}).json['id']
        self.aplicacao.config['OPENAI_API_KEY']='test-key-only'
        draft={'name':'Adaptador','category':'Rede','manufacturer':None,'model':None,'serial':None,'specifications':None,'evidence':['Conector visível'],'needs_label':True}
        with patch('inventory.vision.solicitar_analise',return_value=draft) as provider:
            inicio=time.monotonic()
            resposta=self.enviar_requisicao('/api/photos/'+photo_id+'/analyze',{})
            self.assertEqual(resposta.status_code,202,resposta.json)
            while time.monotonic()-inicio < 5:
                estado=self.cliente.get('/api/photos/'+photo_id+'/analysis')
                if estado.json['status'] != 'processing':
                    break
                time.sleep(0.01)
            self.assertEqual(estado.json['status'],'succeeded',estado.json)
            self.assertEqual(estado.json['draft'],draft)
            resposta_em_cache=self.enviar_requisicao('/api/photos/'+photo_id+'/analyze',{})
            self.assertEqual(resposta_em_cache.status_code,200,resposta_em_cache.json)
            self.assertTrue(resposta_em_cache.json['cached'])
            self.assertEqual(resposta_em_cache.json['draft'],draft)
            self.assertEqual(provider.call_count,1)
        self.assertEqual(self.cliente.get('/api/summary').json['catalog_count'],0)

    def test_csrf_autorizacao_de_consulta_e_revogacao_de_usuario(self):
        item=self.cadastrar_item_teste()
        self.assertEqual(self.cliente.post('/api/items',json={}).status_code,403)
        user=self.enviar_requisicao('/api/users',{'username':'reader','name':'Consulta de teste','password':'temporary-viewer-password','role':'viewer'}).json['id']
        viewer=self.aplicacao.test_client();token=viewer.get('/api/public-status').json['csrf']
        token=viewer.post('/api/auth/login',json={'username':'reader','password':'temporary-viewer-password'},headers={'X-CSRF-Token':token}).json['csrf']
        self.assertEqual(viewer.get('/api/items').status_code,200)
        self.assertEqual(self.enviar_requisicao(f'/api/items/{item}/movements',{'kind':'out'},cliente_http=viewer,token_csrf=token).status_code,403)
        self.assertEqual(self.enviar_requisicao('/api/users/'+str(user),{'active':False},metodo='PATCH').status_code,200)
        self.assertEqual(viewer.get('/api/items').status_code,401)
        self.assertEqual(self.enviar_requisicao('/api/users/1',{'active':False},metodo='PATCH').status_code,409)

    def test_acesso_tem_limite_de_tentativas(self):
        attacker=self.aplicacao.test_client();token=attacker.get('/api/public-status').json['csrf']
        for _ in range(10):
            result=attacker.post('/api/auth/login',json={'username':'someone','password':'wrong'},headers={'X-CSRF-Token':token})
            self.assertEqual(result.status_code,401)
        self.assertEqual(attacker.post('/api/auth/login',json={'username':'someone','password':'wrong'},headers={'X-CSRF-Token':token}).status_code,429)

    def test_integracao_assinada_rejeita_adulteracao_expiracao_e_repeticao(self):
        external=self.aplicacao.test_client()
        headers,content=self.criar_cabecalhos_assinados('/api/items?q=Rede')
        self.assertEqual(external.get('/api/items?q=Rede',headers=headers).status_code,200)
        self.assertEqual(external.get('/api/items?q=Rede',headers=headers).status_code,409)
        headers,_=self.criar_cabecalhos_assinados('/api/items')
        self.assertEqual(external.get('/api/summary',headers=headers).status_code,403)
        headers,_=self.criar_cabecalhos_assinados('/api/items',timestamp=int(time.time())-120)
        self.assertEqual(external.get('/api/items',headers=headers).status_code,403)
        headers,content=self.criar_cabecalhos_assinados('/api/locations','POST',{'name':'Test'},scopes=['read'])
        self.assertEqual(external.post('/api/locations',data=content,headers=headers).status_code,403)
        headers,content=self.criar_cabecalhos_assinados('/api/locations','POST',{'name':'Test'})
        self.assertEqual(external.post('/api/locations',data=content+b' ',headers=headers).status_code,403)

    def test_saidas_concorrentes_nao_excedem_o_saldo_disponivel(self):
        item=self.cadastrar_item_teste(1)
        path=f'/api/items/{item}/movements'
        def retirar_estoque(_):
            headers,content=self.criar_cabecalhos_assinados(path,'POST',{'kind':'out','quantity':1,'source_id':self.localizacao,'reason':'Teste de concorrência'})
            with self.aplicacao.test_client() as client:return client.post(path,data=content,headers=headers).status_code
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(retirar_estoque,range(2)))
        self.assertEqual(sorted(results),[201,409])
        self.assertEqual(self.consultar_detalhe(item)['item']['available'],0)

    def test_fila_de_email_reenvia_uma_vez_por_incidente_sem_email_real(self):
        item=self.cadastrar_item_teste(1,minimo=1,meta=5)
        sent=[]
        config={**self.aplicacao.config,'SMTP_HOST':'test.invalid','ALERT_FROM':'test@example.invalid','ALERT_TO':'test@example.invalid'}
        with self.aplicacao.app_context():
            first=processar_alertas_pendentes(config,transporte=lambda _,message:sent.append(message))
            second=processar_alertas_pendentes(config,transporte=lambda _,message:sent.append(message))
            self.assertEqual(first['sent'],1)
            self.assertEqual(second['sent'],0)
        self.assertEqual(len(sent),1)
        self.movimentar_item_teste(item,'out',1)
        with self.aplicacao.app_context():
            self.assertEqual(processar_alertas_pendentes(config,transporte=lambda _,message:sent.append(message))['sent'],1)
        self.assertEqual(len(sent),2)

    def test_csv_neutraliza_formulas_qr_exige_login_e_historico_e_imutavel(self):
        item=self.cadastrar_item_teste(name='=HYPERLINK("test")')
        output=self.cliente.get('/api/export')
        self.assertIn("'=HYPERLINK",output.data.decode())
        self.assertEqual(self.cliente.get(f'/api/items/{item}/qr').mimetype,'image/png')
        self.assertEqual(self.aplicacao.test_client().get(f'/api/items/{item}/qr').status_code,401)
        with self.aplicacao.app_context():
            with self.assertRaises(sqlite3.IntegrityError):obter_banco().execute('DELETE FROM movements')


if __name__=='__main__':unittest.main()
