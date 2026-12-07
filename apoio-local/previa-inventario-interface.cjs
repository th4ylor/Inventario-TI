const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
(async()=>{
 const browser = await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try {
  const base='http://127.0.0.1:8792';
  const page=await browser.newPage({viewport:{width:1360,height:820},locale:'pt-BR'});
  page.setDefaultTimeout(8000);
  await page.goto(base);
  await page.locator('[name=username]').fill('qa-interface');
  await page.locator('[name=password]').fill('exclusivo-ambiente-de-teste');
  await page.locator('#auth-submit').click();
  await page.locator('.summary-card').first().waitFor();
  const output=path.resolve(__dirname,'../inventario-ti/dist');
  await page.screenshot({path:path.join(output,'interface-computador.png')});
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:path.join(output,'interface-celular.png')});
  await page.route('**/api/session',async route=>{
   const res=await route.fetch(),data=await res.json();
   data.features.vision=true;
   await route.fulfill({response:res,json:data});
  });
  await page.route('**/api/photos/*/analyze',route=>route.fulfill({json:{draft:{name:'Switch Ethernet', category:'Rede', manufacturer:'Marca de teste', model:'Modelo de teste', serial:'QA-SIMULADO', specifications:'Oito portas', evidence:['Etiqueta de teste'],needs_label:false}}}));
  await page.reload();
  await page.getByRole('button',{name:'Preencher manualmente'}).click();
  const form=page.locator('#item-form');
  await form.getByLabel('Nome técnico').fill('Nome já revisado');
  const sample=await page.evaluate(()=>{const c=document.createElement('canvas');return c.toDataURL().split(',')[1]});
  await form.locator('input[type=file]').setInputFiles({name:'qa.png',mimeType:'image/png',buffer:Buffer.from(sample,'base64')});
  await form.getByText('Foto anexada.',{exact:true}).waitFor();
  await form.getByRole('button',{name:'Sugerir dados com IA'}).click();
  await form.getByText('Revise a sugestão da IA.',{exact:true}).waitFor();
  assert.equal(await form.getByLabel('Nome técnico').inputValue(),'Nome já revisado');
  assert.equal(await form.getByLabel('Fabricante').inputValue(),'Marca de teste');
  await form.getByRole('button',{name:'Continuar'}).click();
  assert.equal(await form.getByLabel('Números de série').inputValue(),'QA-SIMULADO');
  assert.equal(await form.getByLabel('Quantidade inicial').inputValue(),'1');
  await page.getByRole('button',{name:'Fechar janela'}).click();
  await page.setViewportSize({width:320,height:680});
  for(const view of ['inventory','movements','alerts','locations','settings','users','dashboard']){
   await page.locator('#menu-toggle').click();await page.locator('.sidebar [data-view='+view+']').click();
   await page.locator('#view-content:not(:has(.loading))').waitFor();
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),view);
  }
  console.log('Prévias gravadas. Sugestões simuladas preservaram os dados revisados. As sete abas couberam em 320 px.');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
