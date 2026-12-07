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
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from inventory.app import create_app
from inventory.db import db, init_db, transaction
from inventory.notifications import notify_pending
from inventory.security import create_user


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.app = create_app({"TESTING": True, "DATA_DIR": str(self.root),
            "DATABASE": str(self.root / "test.sqlite3"), "PHOTO_DIR": str(self.root / "photos"),
            "SECRET_KEY": "test-only-session-key-" * 3, "INTEGRATION_ENABLED": True,
            "INTEGRATION_SHARED_KEY": "test-integration-key-" * 3,
            "OPENAI_API_KEY": "", "SMTP_HOST": "", "APP_ENV": "development"})
        self.client = self.app.test_client()
        self.csrf = self.client.get('/api/public-status').json['csrf']
        result = self.client.post('/api/auth/setup', json={'username':'test-admin','name':'Administrador de teste','password':'temporary-testing-password'}, headers={'X-CSRF-Token':self.csrf})
        self.assertEqual(result.status_code,201,result.json)
        self.csrf=result.json['csrf']
        self.location = self.client.get('/api/locations').json['locations'][0]['id']

    def tearDown(self):
        self.temp.cleanup()

    def write(self,path,data,method='POST',key=None,client=None,csrf=None):
        return (client or self.client).open(path,method=method,json=data,headers={'X-CSRF-Token':csrf or self.csrf,'Idempotency-Key':key or secrets.token_hex(16)})

    def item(self,quantity=10,mode='bulk',minimum=3,target=10,**extras):
        payload={'name':'Adaptador de teste','category':'Rede','mode':mode,'minimum':minimum,'target':target,'quantity':quantity,'location_id':self.location}
        if mode=='individual':payload['assets']=[{'serial':f'TEST-{secrets.token_hex(4)}'} for _ in range(quantity)]
        payload.update(extras)
        response=self.write('/api/items',payload)
        self.assertEqual(response.status_code,201,response.json)
        return response.json['id']

    def move(self,item_id,kind,quantity=1,**extras):
        return self.write(f'/api/items/{item_id}/movements',{'kind':kind,'quantity':quantity,'source_id':self.location,'destination_id':self.location,'reason':'Movimentação de teste','assignee':'Colaborador de teste',**extras})

    def detail(self,item_id):
        return self.client.get(f'/api/items/{item_id}').json

    def signed(self,path,method='GET',payload=None,scopes=None,nonce=None,timestamp=None,key=None):
        identity=base64.urlsafe_b64encode(json.dumps({'id':'erp:123','name':'Operador de teste','scopes':scopes or ['read','write','move']}).encode()).decode().rstrip('=')
        content=json.dumps(payload).encode() if payload is not None else b''
        stamp=str(timestamp or int(time.time())); nonce=nonce or secrets.token_hex(16)
        canonical='\n'.join((method,path,stamp,nonce,identity,hashlib.sha256(content).hexdigest()))
        signature=hmac.new(self.app.config['INTEGRATION_SHARED_KEY'].encode(),canonical.encode(),hashlib.sha256).hexdigest()
        headers={'X-Inventory-Time':stamp,'X-Inventory-Nonce':nonce,'X-Inventory-Identity':identity,'X-Inventory-Signature':signature,'Idempotency-Key':key or secrets.token_hex(16),'Content-Type':'application/json'}
        return headers,content

    def test_inventory_starts_empty_and_setup_cannot_repeat(self):
        self.assertEqual(self.client.get('/api/summary').json['catalog_count'],0)
        self.assertEqual(self.write('/api/auth/setup',{'username':'another','name':'Outra conta','password':'temporary-testing-password'}).status_code,409)

    def test_cli_database_recovers_missing_location_on_restart(self):
        database = self.app.config['DATABASE']
        with self.app.app_context(), transaction():
            db().execute('DELETE FROM locations')
        init_db(database)
        init_db(database)
        locations = self.client.get('/api/locations').json['locations']
        self.assertEqual([loc['name'] for loc in locations], ['Sala de TI'])
        self.location = locations[0]['id']
        item = self.item(quantity=2)
        self.assertEqual(self.detail(item)['balances'][0]['location_id'], self.location)
        self.assertEqual(self.move(item, 'in', destination_id=2**64).status_code, 400)
        self.assertEqual(self.detail(item)['item']['available'], 2)
        with self.app.app_context(), transaction():
            db().execute('UPDATE locations SET name=? WHERE id=?', ('Almoxarifado', self.location))
        init_db(database)
        self.assertEqual([loc['name'] for loc in self.client.get('/api/locations').json['locations']], ['Almoxarifado'])

    def test_entry_without_reason_adds_stock_and_records_history(self):
        item = self.item(quantity=0)
        entry = {'kind':'in', 'quantity':10, 'destination_id':self.location}
        self.assertEqual(self.write(f'/api/items/{item}/movements', entry).status_code, 201)
        detail = self.detail(item)
        self.assertEqual(detail['item']['available'], 10)
        self.assertEqual(detail['movements'][0]['reason'], 'Entrada de estoque')
        self.assertEqual(self.move(item, 'in', reason=' ').status_code, 201)
        self.assertEqual(self.move(item, 'out', reason='').status_code, 400)

    def test_stock_overdraw_rolls_back_and_identical_retry_is_once(self):
        item=self.item(10); payload={'kind':'out','quantity':4,'source_id':self.location,'reason':'Entrega de teste'}
        key=secrets.token_hex(16)
        first=self.write(f'/api/items/{item}/movements',payload,key=key)
        self.assertEqual(first.status_code,201)
        second=self.write(f'/api/items/{item}/movements',payload,key=key)
        self.assertEqual(second.json,first.json)
        self.assertEqual(self.detail(item)['item']['available'],6)
        self.assertEqual(self.move(item,'out',7).status_code,409)
        self.assertEqual(self.detail(item)['item']['available'],6)
        changed=self.write(f'/api/items/{item}/movements',{**payload,'quantity':2},key=key)
        self.assertEqual(changed.status_code,409)

    def test_loans_return_cannot_create_stock(self):
        item=self.item(5)
        self.assertEqual(self.move(item,'loan',3).status_code,201)
        detail=self.detail(item);loan=detail['loans'][0]['id']
        self.assertEqual(detail['item']['available'],2)
        self.assertEqual(detail['item']['assigned'],3)
        self.assertEqual(self.move(item,'return',4,loan_id=loan).status_code,409)
        self.assertEqual(self.move(item,'return',2,loan_id=loan).status_code,201)
        self.assertEqual(self.move(item,'return',2,loan_id=loan).status_code,409)
        self.assertEqual(self.detail(item)['item']['available'],4)

    def test_failed_loan_does_not_leave_a_loan_record(self):
        item=self.item(1)
        self.assertEqual(self.move(item,'loan',2).status_code,409)
        self.assertEqual(self.detail(item)['loans'],[])

    def test_pending_view_matches_summary_after_partial_and_full_returns(self):
        cable = self.item(8, unit='m')
        device = self.item(1, mode='individual', minimum=0, target=1)
        asset = self.detail(device)['assets'][0]['id']
        self.assertEqual(self.move(cable, 'loan', 5).status_code, 201)
        self.assertEqual(self.move(device, 'loan', asset_id=asset).status_code, 201)
        loan = self.detail(cable)['loans'][0]['id']
        self.assertEqual(self.move(cable, 'return', 2, loan_id=loan).status_code, 201)
        rows = self.client.get('/api/movements?view=pending').json['deliveries']
        self.assertEqual(len(rows), self.client.get('/api/summary').json['active_loans'])
        self.assertEqual({(r['item_id'], r['quantity'], r['unit'], r['asset_id']) for r in rows},
                         {(cable, 3, 'm', None), (device, 1, 'un', asset)})
        self.assertEqual(self.move(cable, 'return', 3, loan_id=loan).status_code, 201)
        self.assertEqual(self.move(device, 'return', asset_id=asset).status_code, 201)
        self.assertEqual(self.client.get('/api/movements?view=pending').json['deliveries'], [])

    def test_transfers_quarantine_and_hierarchical_locations(self):
        quarantine=self.write('/api/locations',{'name':'Quarentena','parent_id':self.location,'usable':False}).json['id']
        child=self.write('/api/locations',{'name':'Caixa','parent_id':quarantine,'usable':True}).json['id']
        locations=self.client.get('/api/locations').json['locations']
        self.assertEqual(next(row for row in locations if row['id']==child)['usable'],0)
        item=self.item(5)
        self.assertEqual(self.move(item,'transfer',4,destination_id=child).status_code,201)
        detail=self.detail(item)
        self.assertEqual(detail['item']['available'],1)
        self.assertEqual(sum(row['quantity'] for row in detail['balances']),5)
        self.assertEqual(self.move(item,'transfer',1).status_code,400)

    def test_asset_lifecycle_and_no_double_assignment(self):
        item=self.item(1,'individual',minimum=0,target=1)
        asset=self.detail(item)['assets'][0]['id']
        self.assertEqual(self.move(item,'loan',asset_id=asset).status_code,201)
        self.assertEqual(self.move(item,'loan',asset_id=asset).status_code,409)
        self.assertEqual(self.detail(item)['item']['available'],0)
        self.assertEqual(self.move(item,'maintenance',asset_id=asset).status_code,201)
        self.assertEqual(self.move(item,'return',asset_id=asset).status_code,409)
        self.assertEqual(self.move(item,'restore',asset_id=asset).status_code,201)
        self.assertEqual(self.detail(item)['item']['available'],1)
        self.assertEqual(self.move(item,'retire',asset_id=asset).status_code,201)
        self.assertEqual(self.move(item,'restore',asset_id=asset).status_code,409)

    def test_quarantined_assets_cannot_be_assigned_and_unit_cannot_change(self):
        quarantine=self.write('/api/locations',{'name':'Quarentena','usable':False}).json['id']
        item=self.item(1,'individual',minimum=0,target=1)
        asset=self.detail(item)['assets'][0]['id']
        self.assertEqual(self.move(item,'transfer',asset_id=asset,destination_id=quarantine).status_code,201)
        self.assertEqual(self.move(item,'loan',asset_id=asset).status_code,409)
        self.assertEqual(self.write(f'/api/items/{item}',{'unit':'m'},method='PATCH').status_code,400)
        bulk=self.item(2,minimum=0,target=1)
        self.assertEqual(self.move(bulk,'transfer',2,destination_id=quarantine).status_code,201)
        self.assertEqual(self.move(bulk,'loan',1,source_id=quarantine).status_code,409)

    def test_duplicate_serial_rolls_back_item_and_all_units(self):
        self.item(1,'individual',assets=[{'serial':'SERIAL-UNICO'}])
        before=self.client.get('/api/summary').json['catalog_count']
        response=self.write('/api/items',{'name':'Outro modelo','category':'Rede','mode':'individual','location_id':self.location,'assets':[{'serial':'NOVA-SERIE'},{'serial':'serial-unico'}]})
        self.assertEqual(response.status_code,409)
        self.assertEqual(self.client.get('/api/summary').json['catalog_count'],before)
        with self.app.app_context():self.assertIsNone(db().execute("SELECT 1 FROM assets WHERE serial='NOVA-SERIE'").fetchone())

    def test_alert_lifecycle_deduplication_acknowledgment_and_rearm(self):
        item=self.item(4,minimum=3,target=8)
        self.assertEqual(len(self.client.get('/api/alerts').json['alerts']),0)
        self.move(item,'out',1)
        alert=self.client.get('/api/alerts').json['alerts'][0]
        self.assertEqual(alert['replenish'],5)
        self.assertEqual(self.write(f"/api/alerts/{alert['id']}/acknowledge",{}).status_code,200)
        self.move(item,'out',1)
        self.assertEqual(len(self.client.get('/api/alerts').json['alerts']),1)
        self.move(item,'in',8)
        self.assertEqual(self.client.get('/api/alerts').json['alerts'],[])
        self.move(item,'out',8)
        new=self.client.get('/api/alerts').json['alerts'][0]
        self.assertNotEqual(new['id'],alert['id'])

    def test_photo_validation_private_access_and_metadata_removal(self):
        image=Image.new('RGB',(80,80),'white');stream=io.BytesIO();image.save(stream,format='PNG')
        response=self.write('/api/photos',{'data_url':'data:image/png;base64,'+base64.b64encode(stream.getvalue()).decode()})
        self.assertEqual(response.status_code,201,response.json)
        photo_id=response.json['id'];photo=self.client.get('/api/photos/'+photo_id)
        self.assertEqual(photo.mimetype,'image/jpeg')
        photo.close()
        self.assertEqual(self.app.test_client().get('/api/photos/'+photo_id).status_code,401)
        self.assertEqual(self.write('/api/photos',{'data_url':'data:image/png;base64,'+base64.b64encode(b'not-an-image').decode()}).status_code,400)
        self.assertEqual(self.write('/api/photos/'+photo_id+'/analyze',{}).status_code,503)

    def test_gallery_appends_to_legacy_item_and_rejects_partial_batch(self):
        stream = io.BytesIO()
        Image.new("RGB", (32, 32)).save(stream, "JPEG")
        data = {"data_url":"data:image/jpeg;base64,"+base64.b64encode(stream.getvalue()).decode()}
        a,b,c = [self.write("/api/photos", data).json["id"] for _ in range(3)]
        item = self.item(photo_id=a)
        url = f"/api/items/{item}"
        self.assertEqual(self.write(url, {"photo_ids":[b,c,b]}, method="PATCH").status_code, 200)
        self.assertEqual(self.detail(item)["photo_ids"], [a,b,c])
        new = self.item(photo_ids=[b,a])
        self.assertEqual(self.detail(new)["item"]["photo_id"], b)
        self.assertEqual(self.write(f"/api/items/{new}", {"photo_ids":[c,"invalid"]}, method="PATCH").status_code, 404)
        self.assertEqual(self.detail(new)["photo_ids"], [b,a])

    def test_catalog_cover_for_existing_item_keeps_source_and_retries(self):
        stream = io.BytesIO()
        Image.new("RGB", (32, 32), "blue").save(stream, format="JPEG")
        raw = stream.getvalue()
        photo = self.write('/api/photos', {'data_url':'data:image/jpeg;base64,'+base64.b64encode(raw).decode()}).json['id']
        item = self.item()
        self.assertEqual(self.write(f'/api/items/{item}', {'photo_id':photo}, method='PATCH').status_code, 200)
        endpoint = f'/api/photos/{photo}/illustrate'
        self.assertEqual(self.write(endpoint, {}).status_code, 503)
        self.app.config['OPENAI_API_KEY'] = 'test'
        with patch('inventory.illustration.edit_image', return_value=b'invalid'):
            self.assertEqual(self.write(endpoint, {}).status_code, 502)
        with patch('inventory.illustration.edit_image', return_value=raw) as provider:
            cover = self.write(endpoint, {}).json['cover_id']
            self.assertEqual(self.write(endpoint, {}).json['cover_id'], cover)
            provider.assert_called_once()
        record = self.client.get('/api/items').json['items'][0]
        self.assertEqual((record['photo_id'],record['cover_id']), (photo,cover))
        self.assertNotEqual(photo, cover)
        self.assertEqual(self.app.test_client().get('/api/photos/'+cover).status_code, 401)

    def test_ai_draft_does_not_change_inventory_and_reuses_cached_result(self):
        stream=io.BytesIO();Image.new('RGB',(50,50)).save(stream,format='JPEG')
        photo_id=self.write('/api/photos',{'data_url':'data:image/jpeg;base64,'+base64.b64encode(stream.getvalue()).decode()}).json['id']
        self.app.config['OPENAI_API_KEY']='test-key-only'
        draft={'name':'Adaptador','category':'Rede','manufacturer':None,'model':None,'serial':None,'specifications':None,'evidence':['Conector visível'],'needs_label':True}
        with patch('inventory.vision.request_analysis',return_value=draft) as provider:
            self.assertEqual(self.write('/api/photos/'+photo_id+'/analyze',{}).json['draft'],draft)
            self.assertTrue(self.write('/api/photos/'+photo_id+'/analyze',{}).json['cached'])
            self.assertEqual(provider.call_count,1)
        self.assertEqual(self.client.get('/api/summary').json['catalog_count'],0)

    def test_csrf_viewer_authorization_and_user_revocation(self):
        item=self.item()
        self.assertEqual(self.client.post('/api/items',json={}).status_code,403)
        user=self.write('/api/users',{'username':'reader','name':'Consulta de teste','password':'temporary-viewer-password','role':'viewer'}).json['id']
        viewer=self.app.test_client();token=viewer.get('/api/public-status').json['csrf']
        token=viewer.post('/api/auth/login',json={'username':'reader','password':'temporary-viewer-password'},headers={'X-CSRF-Token':token}).json['csrf']
        self.assertEqual(viewer.get('/api/items').status_code,200)
        self.assertEqual(self.write(f'/api/items/{item}/movements',{'kind':'out'},client=viewer,csrf=token).status_code,403)
        self.assertEqual(self.write('/api/users/'+str(user),{'active':False},method='PATCH').status_code,200)
        self.assertEqual(viewer.get('/api/items').status_code,401)
        self.assertEqual(self.write('/api/users/1',{'active':False},method='PATCH').status_code,409)

    def test_login_is_limited(self):
        attacker=self.app.test_client();token=attacker.get('/api/public-status').json['csrf']
        for _ in range(10):
            result=attacker.post('/api/auth/login',json={'username':'someone','password':'wrong'},headers={'X-CSRF-Token':token})
            self.assertEqual(result.status_code,401)
        self.assertEqual(attacker.post('/api/auth/login',json={'username':'someone','password':'wrong'},headers={'X-CSRF-Token':token}).status_code,429)

    def test_signed_integration_rejects_tampering_expiration_and_replay(self):
        external=self.app.test_client()
        headers,content=self.signed('/api/items?q=Rede')
        self.assertEqual(external.get('/api/items?q=Rede',headers=headers).status_code,200)
        self.assertEqual(external.get('/api/items?q=Rede',headers=headers).status_code,409)
        headers,_=self.signed('/api/items')
        self.assertEqual(external.get('/api/summary',headers=headers).status_code,403)
        headers,_=self.signed('/api/items',timestamp=int(time.time())-120)
        self.assertEqual(external.get('/api/items',headers=headers).status_code,403)
        headers,content=self.signed('/api/locations','POST',{'name':'Test'},scopes=['read'])
        self.assertEqual(external.post('/api/locations',data=content,headers=headers).status_code,403)
        headers,content=self.signed('/api/locations','POST',{'name':'Test'})
        self.assertEqual(external.post('/api/locations',data=content+b' ',headers=headers).status_code,403)

    def test_concurrent_withdrawals_do_not_overdraw(self):
        item=self.item(1)
        path=f'/api/items/{item}/movements'
        def withdraw(_):
            headers,content=self.signed(path,'POST',{'kind':'out','quantity':1,'source_id':self.location,'reason':'Teste de concorrência'})
            with self.app.test_client() as client:return client.post(path,data=content,headers=headers).status_code
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(withdraw,range(2)))
        self.assertEqual(sorted(results),[201,409])
        self.assertEqual(self.detail(item)['item']['available'],0)

    def test_email_outbox_retry_once_per_incident_and_no_real_email(self):
        item=self.item(1,minimum=1,target=5)
        sent=[]
        config={**self.app.config,'SMTP_HOST':'test.invalid','ALERT_FROM':'test@example.invalid','ALERT_TO':'test@example.invalid'}
        with self.app.app_context():
            first=notify_pending(config,transport=lambda _,message:sent.append(message))
            second=notify_pending(config,transport=lambda _,message:sent.append(message))
            self.assertEqual(first['sent'],1)
            self.assertEqual(second['sent'],0)
        self.assertEqual(len(sent),1)
        self.move(item,'out',1)
        with self.app.app_context():
            self.assertEqual(notify_pending(config,transport=lambda _,message:sent.append(message))['sent'],1)
        self.assertEqual(len(sent),2)

    def test_csv_neutralizes_formulas_qr_requires_login_and_history_is_immutable(self):
        item=self.item(name='=HYPERLINK("test")')
        output=self.client.get('/api/export')
        self.assertIn("'=HYPERLINK",output.data.decode())
        self.assertEqual(self.client.get(f'/api/items/{item}/qr').mimetype,'image/png')
        self.assertEqual(self.app.test_client().get(f'/api/items/{item}/qr').status_code,401)
        with self.app.app_context():
            with self.assertRaises(sqlite3.IntegrityError):db().execute('DELETE FROM movements')


if __name__=='__main__':unittest.main()
