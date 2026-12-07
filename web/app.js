'use strict';
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const icons = {
 arrow:'<path d="M5 12h14m-6-6 6 6-6 6"/>',
 bolt:'<path d="m13 2-3 8h7l-6 12 1-9H5l8-11Z"/>',
 chevron:'<path d="m6 9 6 6 6-6"/>',
 filter:'<path d="M3 7h8m5 0h5M3 17h3m5 0h10"/><circle cx="13.5" cy="7" r="2.5"/><circle cx="8.5" cy="17" r="2.5"/>',
 dashboard:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
 box:'<path d="m12 3 9 5v9l-9 5-9-5V8Z"/><path d="m3 8 9 5 9-5M12 13v9M7.5 5.5l9 5v4"/>',
 activity:'<path d="M4 7h15m-4-4 4 4-4 4M20 17H5m4-4-4 4 4 4"/>',
 bell:'<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/>',
 location:'<path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>',
 settings:'<path d="m10 3-1 3-3 1-2 3 2 2-1 3 2 3 3-1 2 2 3-1 1-3 3-1 1-3-2-2 1-3-3-2-2 1-2-2Z"/><circle cx="12" cy="11" r="3"/>',
 users:'<circle cx="9" cy="7" r="3"/><path d="M3 21v-3a6 6 0 0 1 12 0v3M17 4a3 3 0 0 1 0 6m4 11v-3a6 6 0 0 0-4-5"/>',
 scan:'<path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5M3 12h18M8 7v3m4-3v3m4-3v3M8 15v2m4-2v2m4-2v2"/>',
 logout:'<path d="M9 4H4v16h5m5-12 4 4-4 4m-6-4h10"/>',
 menu:'<path d="M4 6h16M4 12h16M4 18h16"/>',
 close:'<path d="m6 6 12 12M6 18 18 6"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',
 camera:'<path d="M3 7h4l2-3h6l2 3h4v14H3Z"/><circle cx="12" cy="13" r="4"/>',
 search:'<circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/>',
 check:'<path d="m5 12 4 4L19 6"/>',
 download:'<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',
 monitor:'<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8m-4-4v4"/>',
 tool:'<path d="M14 6a5 5 0 0 0-6 6L2 18a3 3 0 0 0 4 4l6-6a5 5 0 0 0 6-6l-4 2-2-2Z"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 edit:'<path d="m15 4 5 5M4 20l5-1L21 7l-5-5L4 14Z"/>',
 print:'<path d="M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6Z"/>',
 shield:'<path d="M12 2 3 6v6c0 5 9 10 9 10s9-5 9-10V6Z"/><path d="m8 12 3 3 5-6"/>'
};
const icon = name => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${icons[name] || icons.box}</svg>`;
const iconize = (root = document) => $$('[data-icon]', root).forEach(node => { node.innerHTML = icon(node.dataset.icon); });
const kindNames = {in:'Entrada',out:'Retirada',loan:'Empréstimo',return:'Devolução',transfer:'Transferência',maintenance:'Em manutenção',restore:'Volta da manutenção',retire:'Baixa definitiva',adjust_in:'Ajuste de entrada',adjust_out:'Ajuste de saída'};
const stateNames = {available:'Disponível',in_use:'Em uso',maintenance:'Manutenção',retired:'Baixado'};
const roleNames = {admin:'Administrador',operator:'Operador de TI',viewer:'Consulta'};
const apiBase = $('meta[name="inventory-api"]').content;
const integrated = apiBase.includes('?resource=');
const state = {view:'dashboard',user:null,features:{},summary:{},alerts:[],locations:[],query:'',category:'',low:false,page:1,version:0,focusMode:false,csrf:$('meta[name="inventory-csrf"]').content};
let cameraStream = null, cameraTimer = null;
const apiURL = path => integrated ? apiBase + encodeURIComponent('/api' + path) : apiBase + path;
const key = () => crypto.randomUUID();
const can = scope => state.user?.scopes.includes(scope);
const dateTime = value => value ? new Intl.DateTimeFormat('pt-BR',{dateStyle:'short',timeStyle:'short',timeZone:'America/Sao_Paulo'}).format(new Date(value)) : '—';
const dateOnly = value => value ? value.split('-').reverse().join('/') : 'Sem prazo';

async function api(path, options = {}) {
 const method = options.method || 'GET';
 const headers = {};
 if (options.data !== undefined) headers['Content-Type'] = 'application/json';
 if (method !== 'GET') { headers['X-CSRF-Token'] = state.csrf; headers['Idempotency-Key'] = options.key || key(); }
 const response = await fetch(apiURL(path), {method, headers, credentials:'same-origin', body:options.data !== undefined ? JSON.stringify(options.data) : undefined});
 const data = await response.json().catch(() => ({error:'Resposta inesperada do servidor.'}));
 if (!response.ok) { const error = new Error(data.error || 'Não foi possível concluir.'); error.status = response.status; throw error; }
 return data;
}
function toast(message, error = false) {
 const node = document.createElement('div'); node.className = 'toast' + (error ? ' error' : ''); node.textContent = message;
 node.setAttribute('data-liquid-glass', ''); node.dataset.lgDepth = '6'; node.dataset.lgStrength = '22'; node.dataset.lgCab = '1.0'; node.dataset.lgBlur = '12';
 $('#toasts').append(node); window.LiquidGlassEngine?.initLiquidGlass($('#toasts')); setTimeout(() => node.remove(), error ? 8500 : 5000);
}
const safe = callback => (...args) => Promise.resolve().then(() => callback(...args)).catch(error => toast(error.message, true));
function button(label, action, whichIcon = '', primary = false, extra = '') {
 return `<button class="button${primary ? ' primary' : ''}" data-action="${action}" ${extra}>${whichIcon ? icon(whichIcon) : ''}${esc(label)}</button>`;
}
function badge(item) { return item.available === 0 ? '<span class="badge red">Sem estoque</span>' : item.low ? '<span class="badge warn">Repor estoque</span>' : '<span class="badge">Em dia</span>'; }
function empty(title, message, action = '') { return `<div class="empty"><div class="empty-icon">${icon('box')}</div><h3>${esc(title)}</h3><p>${esc(message)}</p>${action}</div>`; }
function locationOptions(selected = '', locations = state.locations, preferUsable = false) {
 const chosen = locations.find(loc => loc.id === Number(selected))
  || (preferUsable ? locations.find(loc => loc.usable) : null)
  || locations[0];
 const placeholder = locations.length ? 'Selecione uma localização' : 'Nenhuma localização disponível';
 return `<option value="">${placeholder}</option>` + locations.map(loc =>
  `<option value="${loc.id}" ${loc.id === chosen?.id ? 'selected' : ''}>${esc(loc.path)}${loc.usable ? '' : ' (indisponível)'}</option>`
 ).join('');
}
function modal(title, content, wide = false) {
 stopCamera(); const dialog = $('#modal'); if (dialog.open) dialog.close();
 dialog.classList.toggle('wide', wide); $('#modal-title').textContent = title; $('#modal-content').innerHTML = content; iconize(dialog); dialog.showModal();
 delete dialog.dataset.lgLastSize; window.LiquidGlassEngine?.initLiquidGlass(dialog.parentElement);
 $$('form', dialog).forEach(form => { form.addEventListener('input', () => { delete form.dataset.requestKey; }); form.addEventListener('change', () => { delete form.dataset.requestKey; }); });
 return dialog;
}
function closeModal() { stopCamera(); $('#modal').close(); }
function formKey(form) { return form.dataset.requestKey ||= key(); }
async function submit(form, callback) {
 const buttonNode = $('button[type="submit"]', form), errorNode = $('.error', form); buttonNode.disabled = true;
 if (errorNode) errorNode.textContent = '';
 try { await callback(new FormData(form)); }
 catch (error) { if (errorNode) errorNode.textContent = error.message; else toast(error.message, true); }
 finally { buttonNode.disabled = false; }
}

async function authenticateView() {
 $('#boot').hidden = true; $('#workspace').hidden = true;
 if (integrated) { $('#auth').hidden = true; $('#boot').hidden = false; $('#boot').textContent = 'A sessão do Casa Nova não está disponível. Entre novamente pelo sistema principal.'; return; }
 const status = await api('/public-status'); state.csrf = status.csrf;
 $('#auth').hidden = false;
 if (status.integration_only) { $('#auth-form').hidden = true; $('#auth-description').textContent = 'Este inventário é acessado pelo Casa Nova.'; return; }
 const setup = status.setup_required, form = $('#auth-form'); form.dataset.setup = setup ? '1' : '0';
 $('#auth-title').textContent = setup ? 'Configurar inventário' : 'Acessar inventário';
 $('#auth-description').textContent = setup ? 'Crie a conta de administrador para começar.' : 'Entre com sua conta da equipe de TI.';
 $('#name-label').hidden = !setup; form.elements.name.required = setup;
 $('#password-confirm-label').hidden = !setup; form.elements.password_confirm.required = setup;
 form.elements.password.minLength = setup ? 12 : 1; form.elements.password.autocomplete = setup ? 'new-password' : 'current-password';
 $('#auth-submit').textContent = setup ? 'Criar administrador e começar' : 'Entrar';
 $('#setup-note').hidden = !setup;
 $('#setup-note').textContent = 'Use pelo menos 12 caracteres na senha.';
}
async function start() {
 try {
  const data = await api('/session'); state.user = data.user; state.features = data.features; state.ticketURL = data.ticket_url;
  if (!integrated) state.csrf = data.csrf;
 } catch (error) { if (error.status === 401 || error.status === 403) return authenticateView(); throw error; }
 $('#boot').hidden = true; $('#auth').hidden = true; $('#workspace').hidden = false;
 $('#user-name').textContent = state.user.name.split(/\s+/)[0];
 $('#users-nav').hidden = !can('admin') || state.user.source === 'erp';
 if (integrated) { $$('.brand').forEach(link => { link.href = '/'; }); }
 await refresh(); await render();
 const params = new URLSearchParams(location.search); if (/^[1-9]\d*$/.test(params.get('item') || '')) await openDetail(Number(params.get('item')),Number(params.get('asset')) || null);
}
async function refresh() {
 const [summary, alerts, locationsData] = await Promise.all([api('/summary'),api('/alerts'),api('/locations')]);
 state.summary = summary; state.alerts = alerts.alerts; state.locations = locationsData.locations;
 $('#nav-alert-count').textContent = state.alerts.length; $('#nav-alert-count').hidden = !state.alerts.length;
 $('#mobile-alert-dot').hidden = !state.alerts.length;
}
 function syncSidebar() {
 const sidebar = $('.sidebar'), toggle = $('#menu-toggle');
 const mobile = matchMedia('(max-width:900px)').matches;
 if (!mobile) sidebar.classList.remove('open');
 const open = sidebar.classList.contains('open');
 sidebar.inert = mobile && !open;
 $('#main').inert = mobile && open;
 $('.mobile-nav').inert = mobile && open;
 $('#menu-shade').hidden = !mobile || !open;
 toggle.setAttribute('aria-expanded', String(open));
 toggle.setAttribute('aria-label', open ? 'Fechar menu' : 'Abrir menu');
 if (!mobile || open) { delete sidebar.dataset.lgLastSize; window.LiquidGlassEngine?.initLiquidGlass(); }
}
const titles = {dashboard:'Visão geral', inventory:'Catálogo', movements:'Movimentações', alerts:'Reposição', locations:'Localizações', settings:'Configurações', users:'Usuários e acessos'};
let searchTimer;
function navigate(view, movementView = 'history') {
 clearTimeout(searchTimer);
 state.view = view;
 state.movementView = movementView;
 state.page = 1; state.query = ''; state.category = ''; state.low = false;
 $('.sidebar').classList.remove('open'); syncSidebar();
 window.scrollTo({top:0, behavior:'instant'});
 $('#main').focus({preventScroll:true});
 return render();
}
function pageActions(view) {
 let actions = '';
 if (view === 'dashboard') actions += `<button class="focus-toggle" id="focus-toggle" type="button" data-action="focus-mode" aria-pressed="${state.focusMode}">${icon('bolt')}<span>${state.focusMode?'Sair do foco':'Modo Foco'}</span><span class="focus-indicator" aria-hidden="true"></span></button>
   <button class="notification-button" type="button" data-view="alerts" aria-label="Notificações${state.alerts.length?`: ${state.alerts.length} reposições pendentes`:''}">${icon('bell')}${state.alerts.length?`<span class="notification-count">${state.alerts.length}</span>`:''}</button>
   ${button('Localizar por código','lookup','scan')}`;
 if (view === 'inventory') actions += button('Ler código','lookup','scan') + (can('write') ? button('Cadastrar item','new-item','plus',true) : '');
 if (view === 'locations' && can('write')) actions += button('Nova localização','new-location','plus',true);
 if (view === 'users' && can('admin')) actions += button('Novo usuário','new-user','plus',true);
 if (state.user?.source !== 'erp') actions += `<button class="logout-button" type="button" data-action="logout" aria-label="Sair" title="Sair">${icon('logout')}</button>`;
 return actions;
}
function summaryCard(view, label, value, hint, symbol, warning = false, mode = '') {
 return `<button class="summary-card${warning?' attention':''}" data-view="${view}" data-mode="${mode}" data-liquid-glass data-lg-depth="8" data-lg-strength="24" data-lg-cab="1.0" data-lg-blur="12" data-lg-saturate="1.35" data-lg-brightness="1.03">
   <span class="metric-icon">${icon(symbol)}</span>
   <span class="metric-name">${label}</span><strong>${value}</strong><small>${hint}</small>
 </button>`;
}
function recentActivity(rows) {
 const entries = (rows || []).slice(0,4);
 const list = entries.length ? `<ul class="activity-list">${entries.map(row=>`<li>
   <button class="activity-link" data-action="detail" data-id="${row.item_id}" data-asset="${row.asset_id||''}">
     <span class="tile-icon">${icon('activity')}</span>
     <span class="activity-item"><strong>${esc(row.item_name)}</strong><small>${esc(kindNames[row.kind]||row.kind)} · ${row.quantity} ${esc(row.unit)}</small></span>
     <small class="activity-time">${esc(dateTime(row.created_at))}</small>
     <span class="badge activity-status">${icon('check')}Registrado</span>
   </button>
 </li>`).join('')}</ul>` : `<div class="activity-empty"><span class="tile-icon">${icon('clock')}</span><div><strong>Nenhuma movimentação recente</strong><small>Entradas, retiradas e devoluções aparecem aqui.</small></div></div>`;
 return `<section class="panel recent-panel" aria-labelledby="recent-heading"><div class="recent-header">
   <h2 id="recent-heading"><span class="recent-heading-icon">${icon('clock')}</span>Movimentações recentes</h2>
   <button class="text-button" data-view="movements">Ver histórico ${icon('arrow')}</button>
 </div>${list}</section>`;
}
function dashboard() {
 const s = state.summary;
 const create = can('write');
 const hero = `<section class="feature" data-liquid-glass data-lg-depth="12" data-lg-strength="34" data-lg-cab="1.6" data-lg-blur="14" data-lg-saturate="1.5" data-lg-brightness="1.05">
   <div class="feature-copy"><span class="feature-icon">${icon(create?'camera':'search')}</span>
     <h2>${create?'Cadastro por foto':'Consultar inventário'}</h2>
     <p>${create?(state.features.vision?'Fotografe o equipamento ou a etiqueta. A IA sugere a identificação para você revisar.':'Anexe uma foto do equipamento ou da etiqueta e confirme os dados do item.'):'Encontre um equipamento pelo nome, código ou modelo.'}</p>
     <div class="feature-actions">${create?button('Ler uma foto','new-photo','camera',true) + '<button class="feature-link" data-action="photo-help">Aprender mais</button>':button('Abrir inventário','all-items','box')}</div>
   </div>
   <div class="feature-art" aria-hidden="true"><span class="feature-art-frame">${icon('box')}</span></div>
 </section>`;
 return `<div class="dashboard-grid">${hero}<section class="stock-summary" aria-labelledby="summary-heading"><header class="stock-summary-header"><h2 id="summary-heading">${icon('box')}Resumo do estoque</h2><button class="text-button" data-view="inventory">Ver detalhes ${icon('arrow')}</button></header><div class="summary-grid">
  ${summaryCard('inventory','Itens no catálogo',s.catalog_count,`${s.available_items} com saldo disponível`,'box')}
  ${summaryCard('movements','Entregas em aberto',s.active_loans,s.overdue?`${s.overdue} com prazo vencido`:'Aguardando devolução','activity',s.overdue>0,'pending')}
  ${summaryCard('alerts','Reposição pendente',s.low_count,s.empty_count?`${s.empty_count} sem estoque`:(s.low_count?'No estoque mínimo ou abaixo':'Nenhum item abaixo do mínimo'),'bell',s.low_count>0)}
 </div></section>${recentActivity(s.recent)}</div>`;
}
async function render() {
 const version = ++state.version, view = state.view;
 $('#page-title').innerHTML = view==='dashboard'?'Visão <span class="title-gradient">geral</span>':titles[view];
 $('#user-greeting').hidden = view!=='dashboard';
 $('#user-greeting').setAttribute('aria-label',`Olá, ${state.user.name}`);
 $('#workspace').classList.toggle('focus-mode',state.focusMode);
 $('#workspace').classList.toggle('dashboard-mode',view==='dashboard');
 document.title = titles[view] + ' · Inventário de TI';
 $$('.nav-item, .mobile-tab[data-view]').forEach(node => {
  const active = node.dataset.view === view;
  node.classList.toggle('active',active);
  if(active) node.setAttribute('aria-current','page'); else node.removeAttribute('aria-current');
 });
 const dock = $('.nav-dock'); if (dock) delete dock.dataset.lgLastSize;
 const mobileNav = $('.mobile-nav'); if (mobileNav) delete mobileNav.dataset.lgLastSize;
 $('#heading-actions').innerHTML = pageActions(view);
 const content = $('#view-content');
 if (content.dataset.view !== view) content.innerHTML = '<div class="loading" role="status">Carregando…</div>';
 content.dataset.view = view;
 let html;
 if (view === 'dashboard') html = dashboard();
 if (view === 'inventory') {
  const data = await fetchItems();
  html = `<section class="panel">${toolbar()}<div id="items-table">${itemTable(data)}</div></section>`;
 }
 if (view === 'movements') {
  const pending = state.movementView === 'pending';
  const data = await api(pending ? '/movements?view=pending' : '/movements');
  html = `<section class="panel"><div class="section-switch" role="group" aria-label="Exibição de movimentações">
   <button data-movement-view="history" aria-pressed="${!pending}">Histórico</button>
   <button data-movement-view="pending" aria-pressed="${pending}">Entregas em aberto</button>
   </div>${pending ? pendingTable(data.deliveries) : historyTable(data.movements)}${!pending && data.movements.length ? '<div class="table-footer">Até 300 registros recentes</div>' : ''}</section>`;
 }
 if (view === 'alerts') html = alertsView();
 if (view === 'locations') html = locationsView();
 if (view === 'settings') html = settingsView();
 if (view === 'users') html = usersView((await api('/users')).users);
 if (version !== state.version) return;
 content.innerHTML = html;
 window.LiquidGlassEngine?.initLiquidGlass();
 if (view === 'inventory') {
  $('#inventory-search').addEventListener('input', event => {
   state.query = event.target.value; state.page = 1;
   clearTimeout(searchTimer);
   searchTimer = setTimeout(safe(renderItemsOnly), 200);
  });
  $('#category-filter').value = state.category; $('#low-filter').value = state.low ? '1' : '';
  $('#category-filter').addEventListener('change',safe(async event => {state.category = event.target.value; state.page = 1; await renderItemsOnly();}));
  $('#low-filter').addEventListener('change',safe(async event => {state.low = event.target.value === '1'; state.page = 1; await renderItemsOnly();}));
 }
}
function fetchItems() {
 const params = new URLSearchParams({q:state.query,category:state.category,low:state.low?'1':'0',page:String(state.page)});
 return api('/items?' + params);
}
async function renderItemsOnly() {
 if (state.view !== 'inventory') return;
 const version = ++state.version, data = await fetchItems();
 if (state.view === 'inventory' && version === state.version && $('#items-table')) $('#items-table').innerHTML = itemTable(data);
}
function toolbar() {
 return `<div class="toolbar"><label class="search-field">${icon('search')}<input id="inventory-search" type="search" aria-label="Pesquisar inventário" placeholder="Buscar por nome, código ou modelo" value="${esc(state.query)}"></label>
 <button class="button" type="button" data-action="filters" aria-controls="catalog-filters" aria-expanded="${Boolean(state.category||state.low)}">${icon('filter')}Filtros</button>
 <a class="button" href="${esc(apiURL('/export'))}" download>${icon('download')}Exportar</a></div>
 <div class="filters" id="catalog-filters" ${state.category||state.low?'':'hidden'}>
 <label>Categoria<select id="category-filter"><option value="">Todas as categorias</option>${state.summary.categories.map(category=>`<option>${esc(category)}</option>`).join('')}</select></label>
 <label>Situação<select id="low-filter"><option value="">Todas as situações</option><option value="1">Precisa de reposição</option></select></label></div>`;
}
function itemTable(data) {
 if (!data.items.length) {
  const filtered = state.query || state.category || state.low;
  return empty(filtered?'Nenhum item encontrado':'Inventário vazio',filtered?'Ajuste a busca ou os filtros.':can('write')?'Use “Cadastrar item” para registrar o primeiro equipamento.':'Os equipamentos cadastrados aparecerão aqui.');
 }
 return `<div class="product-grid">${data.items.map(item=>`<article class="product-card"><button class="product-open" data-action="detail" data-id="${item.id}" aria-label="${esc(item.name)}"><span class="product-image">${item.photo_id?`<img loading="lazy" alt="" src="${esc(apiURL('/photos/'+(item.cover_id||item.photo_id)))}">`:icon(item.mode==='individual'?'monitor':'box')}${item.cover_id?'<small>Capa tratada</small>':''}</span><span class="product-copy"><small>${esc(item.category)}</small><strong>${esc(item.name)}</strong><small>${esc(item.sku)} · ${item.mode==='individual'?'Individual':'Por quantidade'}</small></span></button><div class="product-stock"><span>${item.available} ${esc(item.unit)} disponíveis</span>${badge(item)}</div></article>`).join('')}</div>
 <div class="table-footer"><span>${data.total} ${data.total===1?'item encontrado':'itens encontrados'}</span>${data.pages>1?`<div class="pagination"><button class="text-button" data-action="prev-page" ${data.page<=1?'disabled':''}>Anterior</button><span>${data.page} / ${data.pages}</span><button class="text-button" data-action="next-page" ${data.page>=data.pages?'disabled':''}>Próxima</button></div>`:''}</div>`;
}
function pendingTable(rows) {
 if (!rows.length) return empty('Nenhuma entrega em aberto','Os itens emprestados ou em uso aparecerão aqui.');
 return `<div class="table-scroll"><table><thead><tr><th>Item</th><th>Responsável</th><th>Pendente</th><th>Prazo</th></tr></thead><tbody>${rows.map(row=>`<tr><td><button class="text-button" data-action="detail" data-id="${row.item_id}" data-asset="${row.asset_id || ''}">${esc(row.name)}</button><small>${esc(row.tag||row.sku)}</small></td><td>${esc(row.assignee)}</td><td>${row.quantity} ${esc(row.unit)}</td><td>${esc(dateOnly(row.due_date))} ${row.overdue?'<span class="badge warn">Vencido</span>':''}</td></tr>`).join('')}</tbody></table></div>`;
}
function historyTable(rows) {
 if (!rows.length) return empty('Nenhuma movimentação registrada','As entradas, retiradas e devoluções aparecerão aqui.');
 return `<div class="table-scroll"><table><thead><tr><th>Data / responsável</th><th>Item</th><th>Movimentação</th><th>Origem / destino</th><th>Motivo / chamado</th></tr></thead><tbody>${rows.map(row=>`<tr>
 <td>${esc(dateTime(row.created_at))}<small>${esc(row.actor_name)}</small></td>
 <td><button class="text-button" data-action="detail" data-id="${row.item_id}" data-asset="${row.asset_id||''}">${esc(row.item_name)}</button><small>${esc(row.tag||row.sku)}</small></td>
 <td>${esc(kindNames[row.kind]||row.kind)} · ${row.quantity} ${esc(row.unit)}<small>${esc(row.assignee)}</small></td>
 <td>${esc(row.source_name||'—')} / ${esc(row.destination_name||'—')}</td>
 <td class="reason-cell">${esc(row.reason)}${row.ticket_id?`<small>${state.ticketURL?`<a href="${esc(state.ticketURL+row.ticket_id)}" target="_blank" rel="noopener">Chamado #${row.ticket_id}</a>`:`Chamado #${row.ticket_id}`}</small>`:''}</td></tr>`).join('')}</tbody></table></div>`;
}
function alertsView() {
 if (!state.alerts.length) return `<section class="panel">${empty('Nenhuma reposição pendente','Os itens aparecem aqui quando o saldo disponível atinge o mínimo.')}</section>`;
 return `<div class="alert-grid">${state.alerts.map(row=>`<article class="panel alert-card" data-liquid-glass data-lg-depth="8" data-lg-strength="24" data-lg-cab="1.0" data-lg-blur="12" data-lg-saturate="1.35" data-lg-brightness="1.03">
  <header><span class="badge ${row.available===0?'red':'warn'}">${row.available===0?'Sem estoque':'Estoque baixo'}</span>
  <h2><button class="item-name" data-action="detail" data-id="${row.item_id}">${esc(row.name)}</button></h2><small>${esc(row.sku)}</small></header>
  <dl class="alert-numbers"><div><dt>Disponível</dt><dd>${row.available} <small>${esc(row.unit)}</small></dd></div><div><dt>Mínimo</dt><dd>${row.minimum}</dd></div><div><dt>Meta</dt><dd>${row.target}</dd></div></dl>
  <p class="order-note">${row.replenish?`Repor <strong>${row.replenish} ${esc(row.unit)}</strong> para atingir a meta.`:'Defina a meta de reposição no cadastro.'}</p>
  <small>Desde ${esc(dateTime(row.opened_at))}${row.acknowledged_at?' · Ciência registrada':''}</small>
  <div class="alert-actions">${can('move')?button('Registrar entrada','restock','plus',true,`data-id="${row.item_id}"`):''}${can('move')&&!row.acknowledged_at?button('Registrar ciência','ack','check',false,`data-id="${row.id}"`):''}</div>
 </article>`).join('')}</div>`;
}
function locationsView() {
 return `<section class="panel">${state.locations.length?state.locations.map(loc=>`<div class="location-row"><span class="tile-icon">${icon('location')}</span><div><strong>${esc(loc.name)}</strong>${loc.path!==loc.name?`<small>${esc(loc.path)}</small>`:''}</div><span class="badge ${loc.usable?'':'gray'}">${loc.usable?'Disponível':'Indisponível'}</span></div>`).join(''):empty('Nenhuma localização','Cadastre a sala, o armário ou a prateleira onde os itens ficam.')}</section>`;
}
function settingRow(symbol, title, status, body) {
 return `<details class="setting-row"><summary><span class="tile-icon">${icon(symbol)}</span><strong>${title}</strong><span class="setting-status">${status}</span>${icon('chevron')}</summary><div class="setting-body">${body}</div></details>`;
}
function settingsView() {
 return `<section class="panel">
 ${settingRow('camera','Identificação por foto',state.features.vision?'IA configurada':'IA sem chave','A foto pode ser anexada ao cadastro. Para receber sugestões de nome, marca e modelo, configure a chave de IA no ambiente do serviço. Revise os dados antes de salvar.')}
 ${settingRow('bell','Alertas por e-mail',state.features.email?'SMTP configurado':'E-mail sem configuração','O painel de reposição acompanha o saldo disponível após cada movimentação. Para receber e-mails, configure o SMTP e agende a rotina de notificações.')}
 ${settingRow('users','Acesso ao Casa Nova',state.user.source==='erp'?'Integrado':'Acesso local','Na integração, o login e as permissões vêm do Casa Nova. O administrador precisa instalar e homologar o adaptador no ERP para habilitar esse acesso.')}
 ${settingRow('shield','Exportação e backup','',`Para recuperar o inventário, guarde cópias do banco, das fotos e da configuração. O CSV contém os itens do catálogo. <a class="text-button" href="${esc(apiURL('/export'))}" download>Baixar catálogo em CSV</a>`)}
 </section>`;
}
function usersView(users) {
 return `<section class="panel"><div class="table-scroll"><table><thead><tr><th>Nome</th><th>Usuário</th><th>Perfil</th><th>Situação</th><th>Ação</th></tr></thead><tbody>${users.map(user=>`<tr><td>${esc(user.name)}</td><td>${esc(user.username)}</td><td>${esc(roleNames[user.role])}</td><td><span class="badge ${user.active?'':'gray'}">${user.active?'Ativo':'Desativado'}</span></td><td>${button(user.active?'Desativar':'Reativar','toggle-user','',false,`data-id="${user.id}" data-active="${user.active?'0':'1'}"`)}</td></tr>`).join('')}</tbody></table></div>
 ${settingRow('shield','Permissões de cada perfil','','Consulta permite ler o inventário. Operadores cadastram e movimentam itens. Administradores também gerenciam acessos e corrigem contagens.')}</section>`;
}
function detailBalances(data, assetId) {
 const locs = new Map(state.locations.map(loc=>[loc.id,loc.path]));
 const item = data.item;
 if (item.mode === 'individual') return `<h3 class="section-title">Patrimônios</h3><div class="detail-table"><table><thead><tr><th>Patrimônio / série</th><th>Situação</th><th>Local / responsável</th><th>Ação</th></tr></thead><tbody>${data.assets.map(asset=>`<tr class="${asset.id===assetId?'chosen':''}"><td><strong class="tag-code">${esc(asset.tag)}</strong><small>${esc(asset.serial||'Sem número de série')}</small><small>${esc(asset.condition)}</small></td><td><span class="badge ${asset.state==='maintenance'?'warn':asset.state==='retired'?'gray':''}">${esc(stateNames[asset.state])}</span></td><td>${esc(locs.get(asset.location_id)||'—')}<small>${esc(asset.assignee)}</small>${asset.due_date?`<small>Devolver até ${esc(dateOnly(asset.due_date))}</small>`:''}</td><td>${can('move')&&asset.state!=='retired'?button('Movimentar','move','',false,`data-id="${item.id}" data-asset="${asset.id}"`):'—'}</td></tr>`).join('')||'<tr><td colspan="4">Nenhum patrimônio registrado.</td></tr>'}</tbody></table></div>`;
 const balances = data.balances.filter(row=>row.quantity>0);
 return `<h3 class="section-title">Saldo por localização</h3><div class="detail-table"><table><thead><tr><th>Localização</th><th>Quantidade</th><th>Condição do local</th></tr></thead><tbody>${balances.map(row=>`<tr><td>${esc(locs.get(row.location_id)||row.name)}</td><td>${row.quantity} ${esc(item.unit)}</td><td>${row.usable?'Disponível':'Indisponível'}</td></tr>`).join('')||'<tr><td colspan="3">Sem saldo nas localizações.</td></tr>'}</tbody></table></div>
 ${data.loans.length?`<h3 class="section-title">Empréstimos pendentes</h3><div class="detail-table"><table><thead><tr><th>Responsável</th><th>Pendente</th><th>Prazo</th></tr></thead><tbody>${data.loans.map(loan=>`<tr><td>${esc(loan.assignee)}</td><td>${loan.quantity-loan.returned} ${esc(item.unit)}</td><td>${esc(dateOnly(loan.due_date))}</td></tr>`).join('')}</tbody></table></div>`:''}`;
}
function detailStat(label,value) { return `<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`; }
async function openDetail(itemId, assetId = null) {
 const data = await api('/items/'+itemId), item = data.item;
 const image = item.photo_id?`<img src="${esc(apiURL('/photos/'+item.photo_id))}" alt="Foto do item">`:icon(item.mode==='individual'?'monitor':'box');
 const tools = (can('move')?button('Movimentar','move','activity',true,`data-id="${item.id}" ${assetId?`data-asset="${assetId}"`:''}`):'') + button('Etiquetas QR','labels','scan',false,`data-id="${item.id}"`);
 const content = `<div class="detail-intro"><span class="detail-image">${image}</span><div><strong>${esc(item.sku)}</strong><small>${esc(item.category)}</small></div>${badge(item)}</div>
 <div class="section-switch" role="group" aria-label="Informações do item"><button data-detail-tab="stock" aria-pressed="true">Estoque</button><button data-detail-tab="info" aria-pressed="false">Ficha técnica</button><button data-detail-tab="history" aria-pressed="false">Histórico</button></div>
 <section data-detail-panel="stock"><div class="detail-toolbar">${tools}</div><dl class="detail-stats">${detailStat('Disponível',item.available+' '+item.unit)}${detailStat('Em uso',item.assigned+' '+item.unit)}${detailStat('Mínimo',item.minimum)}${detailStat('Meta',item.target)}</dl>${detailBalances(data,assetId)}</section>
 <section data-detail-panel="info" hidden>${data.photo_ids?.length?`<details class="catalog-original"><summary>Fotos do item (${data.photo_ids.length})</summary>${data.photo_ids.map((id,i)=>`<img loading="lazy" alt="Foto ${i+1} do equipamento" src="${esc(apiURL('/photos/'+id))}">`).join('')}</details>`:''}${item.photo_id&&can('write')&&state.features.illustration?button(item.cover_id?'Refazer capa fotográfica':'Preparar capa fotográfica','illustrate','camera',false,`data-id="${item.id}" data-photo="${esc(item.photo_id)}" data-cover="${esc(item.cover_id||'')}"`):''}<dl class="fact-list">${detailStat('Fabricante',item.manufacturer||'Não informado')}${detailStat('Modelo',item.model||'Não informado')}${detailStat('Tipo de controle',item.mode==='individual'?'Individual, com patrimônio':'Por quantidade')}${detailStat('Especificações',item.specifications||'Não informadas')}</dl>${can('write')?button('Editar cadastro','edit-item','edit',false,`data-id="${item.id}"`):''}</section>
 <section data-detail-panel="history" hidden>${historyTable(data.movements)}</section>`;
 modal(item.name,content,true);
}

function photoSection(item) {
 return `<section class="photo-zone"><div class="photo-preview" id="photo-preview">${item?.photo_id?`<img src="${esc(apiURL('/photos/'+(item.cover_id||item.photo_id)))}" alt="Imagem atual do catálogo">`:icon('camera')}</div><div class="photo-controls"><label class="file-button">${icon('camera')} Anexar fotos<input id="photo-input" multiple type="file" accept="image/*"></label> <label class="file-button mobile-capture">Tirar foto<input id="camera-input" type="file" accept="image/*" capture="environment"></label>
 ${state.features.vision?'<button class="text-button" id="analyze-photo" type="button" disabled>Sugerir dados com IA</button>':''}
 ${state.features.illustration&&!item?.photo_id?'<label class="check-label"><input id="auto-cover" type="checkbox" checked>Preparar capa com a primeira foto</label>':''}<p id="photo-status" class="small" role="status">${item?.photo_id?'As novas fotos serão adicionadas à galeria.':'Selecione uma ou mais fotos. A primeira será a capa.'}</p></div></section><div id="added-photos" class="added-photos"></div><div id="ai-result" hidden class="notice"></div>`;
}
function itemFormHTML(item = null) {
 const categories = [...new Set(['Rede','Periféricos','Computadores','Armazenamento','Energia','Impressão','Outros',...state.summary.categories])];
 const units = {un:'Unidade (un)',m:'Metro (m)',pct:'Pacote (pct)',cx:'Caixa (cx)'};
 return `<form id="item-form" novalidate>
 <div class="section-switch form-switch" role="group" aria-label="Etapa do cadastro"><button type="button" data-step="identity" aria-pressed="true">Identificação</button><button type="button" data-step="stock" aria-pressed="false">Estoque</button></div>
 <section data-form-panel="identity">${photoSection(item)}
 <div class="form-grid"><label class="span-2">Nome técnico<input name="name" required maxlength="180" placeholder="Ex.: Adaptador USB-C para Ethernet" value="${esc(item?.name)}"></label>
 <label>Categoria<input name="category" required maxlength="80" list="categories" placeholder="Ex.: Rede" value="${esc(item?.category)}"><datalist id="categories">${categories.map(value=>`<option value="${esc(value)}">`).join('')}</datalist></label>
 ${item?'':`<label>Tipo de controle<select name="mode"><option value="bulk">Por quantidade</option><option value="individual">Individual, com patrimônio</option></select></label>`}</div>
 <details id="technical-fields" class="form-details"><summary>Dados técnicos${icon('chevron')}</summary><div class="form-grid">
 <label>Fabricante<input name="manufacturer" maxlength="100" value="${esc(item?.manufacturer)}"></label>
 <label>Modelo<input name="model" maxlength="120" value="${esc(item?.model)}"></label>
 <label class="span-2">Especificações e observações<textarea name="specifications" maxlength="3000">${esc(item?.specifications)}</textarea></label>
 ${item?'':'<label class="span-2">Código do item<input name="sku" maxlength="80" placeholder="Gerado automaticamente se vazio"></label>'}</div></details>
 </section>
 <section data-form-panel="stock" hidden><div class="form-grid">
 ${item?'':`<label>Quantidade inicial<input name="quantity" type="number" min="0" max="1000000" step="1" value="0" required></label>`}
 <label>Unidade<select name="unit" ${item?'disabled':''}>${Object.entries(units).map(([code,label])=>`<option value="${code}" ${item?.unit===code?'selected':''}>${label}</option>`).join('')}</select></label>
 ${item?'':`<label class="span-2">Localização<select name="location_id">${locationOptions('',state.locations,true)}</select><small id="location-help" hidden>Cadastre um local na aba Localizações para informar saldo inicial.</small></label>
 <label class="span-2" id="serials-group" hidden>Números de série<textarea name="serials" placeholder="Uma série por unidade, se houver"></textarea></label>
 <label class="span-2" id="condition-group" hidden>Condição<select name="condition"><option>Não testado</option><option>Testado e funcionando</option><option>Novo, lacrado</option></select></label>`}
 <label>Estoque mínimo<input name="minimum" type="number" min="0" max="1000000" step="1" required value="${item?.minimum??0}"><small>Abre o alerta ao atingir este saldo.</small></label>
 <label>Meta de reposição<input name="target" type="number" min="0" max="1000000" step="1" required value="${item?.target??0}"><small>Saldo desejado após a compra.</small></label>
 ${item?'':'<label class="check-label span-2"><input type="checkbox" name="reviewed" required>Conferi a identificação e a contagem física.</label>'}</div></section>
 <p class="error" role="alert"></p><div class="form-actions">
 <button type="button" id="form-back" class="button">Cancelar</button>
 <button type="submit" class="button primary" id="form-next">Continuar</button></div></form>`;
}
async function openItemForm(itemId = null, photoFirst = false) {
 const detail = itemId ? await api('/items/'+itemId) : null;
 const item = detail?.item || null;
 const dialog = modal(item?'Editar cadastro':'Cadastrar item',itemFormHTML(item));
 const form = $('#item-form'), next = $('#form-next',form), back = $('#form-back',form);
 for(const [index,id] of (detail?.photo_ids || []).entries()) {
  const thumb=document.createElement('img');
  thumb.src=apiURL('/photos/'+id);
  thumb.alt='Foto cadastrada '+(index+1);
  $('#added-photos',form).append(thumb);
 }
 const addedPhotos = [];
 let step = 'identity', photoId = null, uploading = false;
 function showStep(value) {
  step = value;
  $$('[data-step]',form).forEach(node=>node.setAttribute('aria-pressed',String(node.dataset.step===step)));
  $$('[data-form-panel]',form).forEach(node=>{node.hidden=node.dataset.formPanel!==step;});
  back.textContent = step==='stock'?'Voltar':'Cancelar';
  next.textContent = step==='identity'?'Continuar':item?'Salvar alterações':'Confirmar cadastro';
  dialog.scrollTop = 0;
 }
 function goToStock() {
  const invalid = $('[data-form-panel="identity"] :invalid',form);
  if (invalid) { if (invalid.closest('details')) invalid.closest('details').open=true; invalid.reportValidity(); return; }
  showStep('stock');
  $('[data-form-panel="stock"] input:not(:disabled)',form)?.focus();
 }
 $$('[data-step]',form).forEach(tab=>tab.addEventListener('click',()=>tab.dataset.step==='identity'?showStep('identity'):goToStock()));
 back.addEventListener('click',()=>step==='stock'?showStep('identity'):closeModal());
 if (!item) {
  const quantity = form.elements.quantity;
  const locationSelect = form.elements.location_id;
  const syncLocation = () => {
   locationSelect.required = quantity.valueAsNumber > 0;
   $('#location-help',form).hidden = state.locations.length > 0 || !locationSelect.required;
  };
  quantity.addEventListener('input',syncLocation);
  form.addEventListener('submit',syncLocation,true);
  syncLocation();
 }
 const min = form.elements.minimum, target = form.elements.target;
 function validateTarget() {
  target.setCustomValidity(target.valueAsNumber<min.valueAsNumber?'A meta deve ser igual ou maior que o mínimo.':'');
 }
 [min,target].forEach(input=>input.addEventListener('input',validateTarget));
 {
  const analyze = $('#analyze-photo',form), status = $('#photo-status',form), input = $('#photo-input',form);
  const photoInputs = [input,$('#camera-input',form)];
  const disablePhotoInputs = disabled => photoInputs.forEach(picker=>{picker.disabled=disabled;});
  const modeChanged = () => {
   const individual = form.elements.mode.value === 'individual';
   $('#serials-group',form).hidden = !individual; $('#condition-group',form).hidden = !individual;
   form.elements.quantity.max = individual ? 100 : 1000000;
   if(individual) form.elements.unit.value='un';
   form.elements.unit.disabled = individual;
  };
  form.elements.mode?.addEventListener('change',modeChanged);
  const attachPhotos = safe(async event=>{
   const picker=event.target;
   const files=Array.from(picker.files); if(!files.length || uploading) return;
   uploading=true; disablePhotoInputs(true); next.disabled=true;
   if(analyze) analyze.disabled=true;
   status.textContent='Anexando foto…';
   try {
    const failures=[];
    for (const file of files) {
     try {
      status.textContent='Anexando '+file.name+'…';
      const result=await api('/photos',{method:'POST',data:{data_url:await prepareImage(file)}});
      addedPhotos.push(result.id);
      photoId ||= result.id;
      const thumb=document.createElement('img');
      thumb.src=apiURL('/photos/'+result.id);
      thumb.alt='Foto anexada '+addedPhotos.length;
      $('#added-photos',form).append(thumb);
     } catch(error) { failures.push(file.name+' · '+error.message); }
    }
    status.textContent=addedPhotos.length+' foto(s) anexada(s). '+failures.join(' ');
    if(!item?.photo_id && photoId && $('#auto-cover',form)?.checked){
     const cover=await api('/photos/'+photoId+'/illustrate',{method:'POST',data:{}});
     $('#photo-preview',form).innerHTML=`<img src="${esc(apiURL('/photos/'+cover.cover_id))}" alt="Capa do catálogo">`;
    }
   } catch(error) { status.textContent=error.message; }
   finally {picker.value='';uploading=false; disablePhotoInputs(false); next.disabled=false; if(analyze) analyze.disabled=!photoId;}
  });
  photoInputs.forEach(picker=>picker.addEventListener('change',attachPhotos));
  analyze?.addEventListener('click',safe(async()=>{
   if(!photoId)return;
   analyze.disabled=true; next.disabled=true; disablePhotoInputs(true); uploading=true;
   analyze.textContent='Analisando…';
   try {
    const {draft}=await api('/photos/'+photoId+'/analyze',{method:'POST',data:{}});
    for(const field of ['name','category','manufacturer','model','specifications']){
     if(draft[field]&&!form.elements[field].value)form.elements[field].value=draft[field];
    }
    if(!item&&draft.serial&&!form.elements.serials.value&&form.elements.quantity.valueAsNumber<=1){form.elements.serials.value=draft.serial;form.elements.mode.value='individual';modeChanged();form.elements.quantity.value=1;}
    $('#technical-fields',form).open=true;
    const note=$('#ai-result',form); note.hidden=false;
    note.innerHTML=`<strong>Revise a sugestão da IA.</strong> ${draft.evidence.map(esc).join(' · ')} ${draft.needs_label?'Uma foto mais próxima da etiqueta pode ajudar.':''}`;
    if(draft.model||draft.name){
     const duplicates=await api('/items?q='+encodeURIComponent(draft.model||draft.name));
     if(duplicates.items.length)note.innerHTML+=`<br>Possíveis cadastros existentes: ${duplicates.items.slice(0,3).map(row=>esc(row.name)+' ('+esc(row.sku)+')').join(', ')}. Se o item já existir, registre uma entrada nele.`;
    }
   } catch(error) {status.textContent=error.message;}
   finally {uploading=false;analyze.disabled=false;next.disabled=false;disablePhotoInputs(false);analyze.textContent='Sugerir dados com IA';}
  }));
  if(photoFirst)input.click();
 }
 form.addEventListener('submit',event=>{
  event.preventDefault();
  if(uploading || next.disabled) return;
  if(step==='identity'){goToStock();return;}
  validateTarget();
  const invalid=form.querySelector('input:invalid,select:invalid,textarea:invalid');
  if(invalid){
   showStep(invalid.closest('[data-form-panel]').dataset.formPanel);
   if(invalid.closest('details')) invalid.closest('details').open=true;
   invalid.reportValidity();return;
  }
  submit(form,async data=>{
   const payload=Object.fromEntries(['name','category','manufacturer','model','specifications'].map(field=>[field,data.get(field)]));
   if(addedPhotos.length) {
    if(!state.features.gallery && (addedPhotos.length>1 || item?.photo_id))
     throw new Error('Reinicie o inventário pelo INICIAR.cmd e atualize a página para salvar várias fotos.');
    payload.photo_ids=addedPhotos;
    if(!item?.photo_id) payload.photo_id=addedPhotos[0];
   }
   payload.unit=form.elements.unit.value;
   payload.minimum=Number(data.get('minimum'));payload.target=Number(data.get('target'));
   if(!item){
    payload.mode=data.get('mode');payload.sku=data.get('sku');payload.quantity=Number(data.get('quantity'));payload.location_id=Number(data.get('location_id'))||null;
    if(payload.mode==='individual'){
     const serials=data.get('serials').split(/\r?\n/).map(line=>line.trim()).filter(Boolean);
     if(serials.length&&serials.length!==payload.quantity)throw new Error('Informe uma série por unidade ou deixe o campo vazio.');
     payload.assets=Array.from({length:payload.quantity},(_,i)=>({serial:serials[i]||'',condition:data.get('condition')}));
    }
   }
   const result=await api('/items'+(item?'/'+item.id:''),{method:item?'PATCH':'POST',data:payload,key:formKey(form)});
   closeModal();toast(result.message);await refresh();await render();await openDetail(item?.id||result.id);
  });
 });
}
async function prepareImage(file) {
 if (file.size>25*1024*1024 || (file.type && !file.type.startsWith('image/')))
  throw new Error('Escolha uma foto de até 25 MB.');
 let bitmap;
 let url;
 try {
  if (typeof createImageBitmap === 'function') bitmap = await createImageBitmap(file).catch(()=>null);
  if (!bitmap) {
   url = URL.createObjectURL(file);
   bitmap = await new Promise((resolve,reject)=>{
    const image = new Image();
    image.onload = ()=>resolve(image);
    image.onerror = ()=>reject(new Error('Este navegador não consegue abrir a foto. Use JPEG, PNG ou WebP.'));
    image.src = url;
   });
  }
  if (bitmap.width*bitmap.height>50_000_000) throw new Error('Imagem muito grande. Use uma resolução menor.');
  const scale = Math.min(1,2200/Math.max(bitmap.width,bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1,Math.round(bitmap.width*scale));
  canvas.height = Math.max(1,Math.round(bitmap.height*scale));
  const context = canvas.getContext('2d');
  context.fillStyle = '#fff';
  context.fillRect(0,0,canvas.width,canvas.height);
  context.drawImage(bitmap,0,0,canvas.width,canvas.height);
  return canvas.toDataURL('image/jpeg',.9);
 } finally {
  bitmap?.close?.();
  if (url) URL.revokeObjectURL(url);
 }
}

async function openMove(itemId, assetId = null, initialKind = null) {
 const detail=await api('/items/'+itemId), item=detail.item, individual=item.mode==='individual';
 const kinds=individual?['in','loan','return','transfer','maintenance','restore','retire']:['in','out','loan','return','transfer',...(can('admin')?['adjust_in','adjust_out']:[])];
 modal('Movimentar estoque',`<p class="small muted">${esc(item.name)} · ${esc(item.sku)} · ${item.available} ${esc(item.unit)} disponíveis</p><form id="move-form"><div class="form-grid"><label class="span-2">Movimentação<select name="kind">${kinds.map(kind=>`<option value="${kind}">${esc(kindNames[kind])}</option>`).join('')}</select></label><label class="span-2" data-field="asset_id">Equipamento<select name="asset_id"><option value="">Selecione o patrimônio</option>${detail.assets.filter(asset=>asset.state!=='retired').map(asset=>`<option value="${asset.id}" ${asset.id===assetId?'selected':''}>${esc(asset.tag)} · ${esc(asset.serial||'Sem série')} · ${esc(stateNames[asset.state])}</option>`).join('')}</select></label><label data-field="quantity">Quantidade<input name="quantity" type="number" min="1" max="1000000" value="1" step="1"></label><label data-field="source_id">Local de origem<select name="source_id"></select></label><label data-field="destination_id">Local de destino<select name="destination_id"></select></label><label class="span-2" data-field="loan_id">Empréstimo a devolver<select name="loan_id"><option value="">Selecione o empréstimo</option>${detail.loans.map(loan=>`<option value="${loan.id}">${esc(loan.assignee)} · ${loan.quantity-loan.returned} pendente(s)</option>`).join('')}</select></label><label class="span-2" data-field="assignee">Quem vai receber / responsável<input name="assignee" maxlength="160" placeholder="Nome do colaborador e setor"></label><label data-field="due_date">Devolver até (opcional)<input name="due_date" type="date"></label><label data-field="serial">Número de série (se houver)<input name="serial" maxlength="160"></label><label data-field="tag">Patrimônio<input name="tag" maxlength="80" placeholder="Gerado automaticamente se vazio"></label><label data-field="condition">Condição<select name="condition"><option>Não testado</option><option>Testado e funcionando</option><option>Novo, lacrado</option></select></label><label class="span-2"><span id="reason-label">Motivo</span><textarea name="reason" required minlength="3" maxlength="1000" placeholder="Ex.: Equipamento entregue ao setor financeiro"></textarea></label><label class="span-2">Número do chamado (opcional)<input name="ticket_id" type="number" min="1" max="2147483647" step="1" placeholder="Referência ao chamado no Casa Nova"></label></div><p class="flow-note" id="move-note"></p><p class="error" role="alert"></p><div class="form-actions"><button type="button" class="button close-modal">Cancelar</button><button type="submit" class="button primary">Confirmar movimentação</button></div></form>`);
 const form=$('#move-form');if(initialKind)form.elements.kind.value=initialKind;else if(assetId){const assetState=detail.assets.find(asset=>asset.id===assetId)?.state;form.elements.kind.value=assetState==='in_use'?'return':assetState==='maintenance'?'restore':'loan';}
 const syncMoveLocations = () => {
  const {kind,source_id:source,destination_id:destination,asset_id:asset} = form.elements;
  if (!source.disabled) {
   const sources = state.locations.filter(loc =>
    (kind.value !== 'loan' || loc.usable) &&
    detail.balances.some(balance => balance.location_id === loc.id && balance.quantity > 0));
   source.innerHTML = locationOptions(source.value,sources,true);
  }
  if (destination.disabled) return;
  const origin = individual
   ? detail.assets.find(row=>row.id===Number(asset.value))?.location_id
   : Number(source.value);
  const destinations = kind.value === 'transfer' ? state.locations.filter(loc=>loc.id!==origin) : state.locations;
  destination.innerHTML = locationOptions(destination.value,destinations,kind.value!=='maintenance');
 };
 const update=()=>{const kind=form.elements.kind.value;const visible={asset_id:individual&&kind!=='in',quantity:!individual,source_id:!individual&&['out','loan','transfer','adjust_out'].includes(kind),destination_id:['in','return','transfer','maintenance','restore','adjust_in'].includes(kind),loan_id:!individual&&kind==='return',assignee:['loan','out'].includes(kind),due_date:kind==='loan',serial:individual&&kind==='in',tag:individual&&kind==='in',condition:individual&&kind==='in'};
  $$('[data-field]',form).forEach(label=>{const field=label.dataset.field;label.hidden=!visible[field];form.elements[field].disabled=!visible[field];form.elements[field].required=Boolean(visible[field]&&!['serial','tag','condition','due_date'].includes(field));});
  const entry = kind === 'in';
  form.elements.reason.required = !entry;
  form.elements.reason.minLength = entry ? 0 : 3;
  form.elements.reason.placeholder = entry ? 'Observação sobre a entrada' : 'Descreva a movimentação';
  $('#reason-label').textContent = entry ? 'Observação (opcional)' : 'Motivo';
  form.querySelector('[type="submit"]').textContent = entry ? 'Adicionar ao estoque' : 'Confirmar movimentação';
  $('#move-note').textContent=entry?'':kind==='retire'?'A baixa é definitiva. O equipamento ficará no histórico e sairá do estoque ativo.':kind==='out'&&!individual?'A retirada baixa o saldo sem criar um empréstimo. Para acompanhar devoluções, use Empréstimo.':kind.startsWith('adjust')?'O ajuste corrige uma diferença de contagem. Informe o motivo; o histórico anterior será preservado.':'A movimentação será registrada com seu nome, data e motivo.';
  syncMoveLocations();
 };
 form.elements.kind.addEventListener('change',update);
 form.elements.source_id.addEventListener('change',syncMoveLocations);
 form.elements.asset_id.addEventListener('change',syncMoveLocations);
 update();
 form.addEventListener('submit',event=>{event.preventDefault();submit(form,async data=>{const payload=Object.fromEntries(data);for(const field of ['quantity','source_id','destination_id','loan_id','asset_id','ticket_id'])if(field in payload)payload[field]=payload[field]?Number(payload[field]):null;const result=await api('/items/'+itemId+'/movements',{method:'POST',data:payload,key:formKey(form)});closeModal();toast(result.message);await refresh();await render();await openDetail(itemId,assetId);});});
}
function openLocation() {
 modal('Nova localização',`<form id="location-form"><div class="form-grid"><label class="span-2">Nome da localização<input name="name" maxlength="100" required placeholder="Ex.: Prateleira 2"></label><label class="span-2">Dentro de<select name="parent_id"><option value="">Localização principal</option>${state.locations.map(loc=>`<option value="${loc.id}">${esc(loc.path)}</option>`).join('')}</select></label><label class="check-label span-2"><input type="checkbox" name="usable" checked>Os materiais guardados aqui podem ser usados. Desmarque para locais de quarentena ou manutenção.</label></div><p class="error" role="alert"></p><div class="form-actions"><button class="button close-modal" type="button">Cancelar</button><button class="button primary" type="submit">Criar localização</button></div></form>`);
 const form=$('#location-form');form.addEventListener('submit',event=>{event.preventDefault();submit(form,async data=>{const result=await api('/locations',{method:'POST',data:{name:data.get('name'),parent_id:Number(data.get('parent_id'))||null,usable:data.has('usable')},key:formKey(form)});closeModal();toast(result.message);await refresh();await render();});});
}
function openUser() {
 modal('Novo usuário',`<form id="user-form"><div class="form-grid"><label class="span-2">Nome<input name="name" required maxlength="120"></label><label>Usuário<input name="username" required minlength="3" maxlength="80" autocomplete="off"></label><label>Perfil<select name="role"><option value="viewer">Consulta</option><option value="operator">Operador de TI</option><option value="admin">Administrador</option></select></label><label class="span-2">Senha inicial<input name="password" type="password" required minlength="12" maxlength="200" autocomplete="new-password"><small>Use pelo menos 12 caracteres.</small></label></div><p class="error" role="alert"></p><div class="form-actions"><button type="button" class="button close-modal">Cancelar</button><button type="submit" class="button primary">Criar usuário</button></div></form>`);
 const form=$('#user-form');form.addEventListener('submit',event=>{event.preventDefault();submit(form,async data=>{const result=await api('/users',{method:'POST',data:Object.fromEntries(data),key:formKey(form)});closeModal();toast(result.message);await render();});});
}
async function openLabels(itemId) {
 const data=await api('/items/'+itemId), item=data.item;
 const assets=item.mode==='individual'?data.assets.filter(asset=>asset.state!=='retired'):[];
 const labels=assets.length?assets:[null];
 modal('Etiquetas de identificação',`<div class="notice no-print">Cole a etiqueta no equipamento ou na caixa de materiais. O QR Code abre o item no inventário e exige acesso autorizado.</div><div class="label-grid">${labels.map(asset=>`<div class="qr-label"><img src="${esc(apiURL('/items/'+itemId+'/qr'+(asset?'?asset_id='+asset.id:'')))}" alt="QR Code de ${esc(asset?.tag||item.sku)}"><strong>${esc(item.name)}</strong><strong class="tag-code">${esc(asset?.tag||item.sku)}</strong><small>${esc(asset?.serial||'Inventário de TI · Casa Nova')}</small></div>`).join('')}</div><div class="form-actions no-print"><button class="button close-modal">Fechar</button><button class="button primary" data-action="print-labels">${icon('print')}Imprimir etiquetas</button></div>`,true);
}
function stopCamera(){if(cameraTimer)clearTimeout(cameraTimer);cameraTimer=null;if(cameraStream)cameraStream.getTracks().forEach(track=>track.stop());cameraStream=null;}
function openLookup() {
 modal('Localizar por código',`<p class="small muted">Digite ou leia o patrimônio, o número de série ou o código do item. Você também pode abrir o QR Code pela câmera do celular.</p><form id="lookup-form"><label>Código ou número de série<input name="code" required maxlength="180" autofocus placeholder="Ex.: TI-…"></label><p class="error" role="alert"></p><div class="form-actions"><button class="button" id="scan-camera" type="button">${icon('camera')}Usar câmera</button><button class="button primary" type="submit">Localizar item</button></div></form><video id="scan-video" class="scanner" playsinline hidden></video><p id="scan-note" class="small muted"></p>`);
 const form=$('#lookup-form');form.addEventListener('submit',event=>{event.preventDefault();submit(form,async data=>{const result=await api('/lookup?code='+encodeURIComponent(data.get('code')));stopCamera();await openDetail(result.item_id,result.asset_id);});});
 $('#scan-camera').addEventListener('click',safe(async()=>{
  if(!('BarcodeDetector' in window)){ $('#scan-note').textContent='Este navegador não oferece leitura de códigos pela câmera. Use a câmera do celular para abrir o QR Code ou digite o código acima.';return; }
  stopCamera();const detector=new BarcodeDetector({formats:['qr_code','code_128','ean_13']});cameraStream=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment'}});const video=$('#scan-video');video.srcObject=cameraStream;video.hidden=false;await video.play();
  const detect=async()=>{if(!cameraStream||!$('#modal').open)return;try{const codes=await detector.detect(video);if(codes.length){const raw=codes[0].rawValue;let itemId=null,assetId=null;try{const url=new URL(raw);if(url.origin===location.origin){itemId=Number(url.searchParams.get('item'));assetId=Number(url.searchParams.get('asset'));}}catch(_){}stopCamera();if(itemId>0){await openDetail(itemId,assetId||null);}else{form.elements.code.value=raw;form.requestSubmit();}return;}}catch(error){$('#scan-note').textContent='Não foi possível ler o código. Ajuste a luz ou digite o patrimônio.';}cameraTimer=setTimeout(detect,350);};detect();
 }));
}

document.addEventListener('click',safe(async event=>{
 if(event.target.closest('#menu-shade')){$('.sidebar').classList.remove('open');syncSidebar();$('#menu-toggle').focus();return;}
 const close=event.target.closest('.close-modal');if(close){closeModal();return;}
 const nav=event.target.closest('button[data-view]');if(nav){await navigate(nav.dataset.view,nav.dataset.mode||'history');return;}
 const movementView=event.target.closest('[data-movement-view]');
 if(movementView){state.movementView=movementView.dataset.movementView;await render();$('[data-movement-view="'+state.movementView+'"]').focus();return;}
 const detailTab=event.target.closest('[data-detail-tab]');
 if(detailTab){
  $$('[data-detail-tab]').forEach(tab=>tab.setAttribute('aria-pressed',String(tab===detailTab)));
  $$('[data-detail-panel]').forEach(panel=>{panel.hidden=panel.dataset.detailPanel!==detailTab.dataset.detailTab;});return;
 }
 const node=event.target.closest('[data-action]');
 if(node){const id=Number(node.dataset.id);switch(node.dataset.action){
  case 'focus-mode':state.focusMode=!state.focusMode;await render();$('#focus-toggle').focus();break;
  case 'logout':await logout();break;
  case 'photo-help':modal('Cadastro por foto',`<p>${state.features.vision?'Anexe uma foto do equipamento ou da etiqueta para receber sugestões de identificação com inteligência artificial. Revise as sugestões antes de salvar.':'Anexe uma foto do equipamento ou da etiqueta como referência. O cadastro manual continua disponível sem a identificação por IA.'}</p><p class="small muted">A foto não confirma quantidade, condição ou especificações que não estejam visíveis. Todas as informações devem ser revisadas antes do cadastro.</p><div class="form-actions"><button class="button" type="button" data-action="new-item">Cadastrar manualmente</button><button class="button primary close-modal" type="button">Entendi</button></div>`);break;
  case 'illustrate':{node.disabled=true;node.textContent='Preparando capa…';try{await api('/photos/'+node.dataset.photo+'/illustrate',{method:'POST',data:{previous_cover:node.dataset.cover||null}});await render();await openDetail(id);toast('Capa disponível no catálogo.');}finally{node.disabled=false;node.textContent=node.dataset.cover?'Refazer capa fotográfica':'Preparar capa fotográfica';}break;}
  case 'new-item':await openItemForm();break;case 'new-photo':await openItemForm(null,true);break;case 'lookup':openLookup();break;
  case 'detail':await openDetail(id,Number(node.dataset.asset)||null);break;case 'edit-item':await openItemForm(id);break;case 'move':await openMove(id,Number(node.dataset.asset)||null);break;case 'restock':await openMove(id,null,'in');break;
  case 'all-items':await navigate('inventory');break;case 'new-location':openLocation();break;case 'new-user':openUser();break;
  case 'filters':{const panel=$('#catalog-filters');panel.hidden=!panel.hidden;node.setAttribute('aria-expanded',String(!panel.hidden));break;}
  case 'ack':{node.disabled=true;try{const result=await api('/alerts/'+id+'/acknowledge',{method:'POST',data:{}});toast(result.message);await refresh();await render();}finally{node.disabled=false;}break;}
  case 'toggle-user':{const result=await api('/users/'+id,{method:'PATCH',data:{active:node.dataset.active==='1'}});toast(result.message);await render();break;}
  case 'labels':await openLabels(id);break;case 'print-labels':await Promise.all($$('.qr-label img').map(img=>img.decode().catch(()=>{})));window.print();break;
  case 'prev-page':state.page--;await renderItemsOnly();break;case 'next-page':state.page++;await renderItemsOnly();break;
 }return;}
 const row=event.target.closest('[data-item]');if(row)await openDetail(Number(row.dataset.item));
}));
$('#auth-form').addEventListener('submit',event=>{event.preventDefault();const form=event.currentTarget;submit(form,async data=>{const setup=form.dataset.setup==='1';if(setup&&data.get('password')!==data.get('password_confirm'))throw new Error('As senhas não coincidem.');const result=await api('/auth/'+(setup?'setup':'login'),{method:'POST',data:{name:data.get('name'),username:data.get('username'),password:data.get('password')}});state.csrf=result.csrf;form.reset();await start();});});
async function logout() {
 await api('/auth/logout',{method:'POST',data:{}});
 clearTimeout(searchTimer); state.user=null; state.view='dashboard'; state.version++;
 $('.sidebar').classList.remove('open');syncSidebar();closeModal();await authenticateView();
}
$('#menu-toggle').addEventListener('click',()=>{$('.sidebar').classList.add('open');syncSidebar();$('.nav-item.active')?.focus();});
matchMedia('(max-width:900px)').addEventListener('change',syncSidebar);
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&$('.sidebar').classList.contains('open')){$('.sidebar').classList.remove('open');syncSidebar();$('#menu-toggle').focus();}});
$('#modal').addEventListener('close',stopCamera);
$('#modal').addEventListener('click',event=>{if(event.target===$('#modal')){const rect=event.target.getBoundingClientRect();if(event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom)closeModal();}});
iconize();
syncSidebar();
start().catch(error=>{ $('#boot').hidden=false;$('#boot').textContent='Não foi possível abrir o inventário: '+error.message; });
setInterval(safe(async()=>{if(state.user&&!document.hidden){await refresh();if(['dashboard','alerts'].includes(state.view)&&!$('#modal').open)await render();}}),60000);
