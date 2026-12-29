'use strict';

// Elementos, ícones e valores apresentados em mais de uma tela.
const consultar_elemento = (seletor, raiz = document) => raiz.querySelector(seletor);
const consultar_elementos = (seletor, raiz = document) => [...raiz.querySelectorAll(seletor)];
const escapar_html = valor => String(valor ?? '').replace(/[&<>"']/g, caractere => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[caractere]));
const icones_svg = {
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
 briefcase:'<rect x="3" y="7" width="18" height="14" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 12h18m-11 0v2h4v-2"/>',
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
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 edit:'<path d="m15 4 5 5M4 20l5-1L21 7l-5-5L4 14Z"/>',
 print:'<path d="M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6Z"/>',
 shield:'<path d="M12 2 3 6v6c0 5 9 10 9 10s9-5 9-10V6Z"/><path d="m8 12 3 3 5-6"/>'
};
const criar_icone_svg = nome => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${icones_svg[nome] || icones_svg.box}</svg>`;
const inserir_icones = (raiz = document) => consultar_elementos('[data-icon]', raiz).forEach(no => { no.innerHTML = criar_icone_svg(no.dataset.icon); });
// As chaves destes mapas seguem valores fixos do servidor e da API.
const nomes_das_movimentacoes = {in:'Entrada',out:'Retirada',loan:'Empréstimo',return:'Devolução',transfer:'Transferência',maintenance:'Em manutenção',restore:'Volta da manutenção',retire:'Baixa definitiva',adjust_in:'Ajuste de entrada',adjust_out:'Ajuste de saída'};
const nomes_dos_estados = {available:'Disponível',in_use:'Em uso',maintenance:'Manutenção',retired:'Baixado'};
const nomes_dos_perfis = {admin:'Administrador',operator:'Operador de TI',viewer:'Consulta'};
const caminho_base_da_api = consultar_elemento('meta[name="inventory-api"]').content;
const usa_integracao = caminho_base_da_api.includes('?resource=');
const estado = {
 tela: 'dashboard',
 usuario: null,
 recursos: {},
 resumo: {},
 alertas: [],
 localizacoes: [],
 localizacoesCarregadas: false,
 busca: '',
 categoria: '',
 somenteEstoqueBaixo: false,
 pagina: 1,
 versao: 0,
 modoFoco: false,
 abaPrestadores: 'recommended',
 carregandoVisaoGeral: true,
 tokenCsrf: consultar_elemento('meta[name="inventory-csrf"]').content
};
let fluxo_da_camera = null, temporizador_da_camera = null;
let solicitacao_de_localizacoes = null;
const montar_url_da_api = caminho => usa_integracao ? caminho_base_da_api + encodeURIComponent('/api' + caminho) : caminho_base_da_api + caminho;
const gerar_chave = () => crypto.randomUUID();
const tem_permissao = escopo => estado.usuario?.scopes.includes(escopo);
const formatar_data_hora = valor => valor
 ? new Intl.DateTimeFormat('pt-BR', {
  dateStyle: 'short',
  timeStyle: 'short',
  timeZone: 'America/Sao_Paulo'
 }).format(new Date(valor))
 : '—';
const formatar_data = valor => valor ? valor.split('-').reverse().join('/') : 'Sem prazo';

// Mantém os nomes HTTP em inglês porque são definidos pelo protocolo e pelo servidor.
async function chamar_api(caminho, opcoes = {}) {
 const metodo = opcoes.method || 'GET';
 const cabecalhos = {};
 if (opcoes.data !== undefined) cabecalhos['Content-Type'] = 'application/json';
 if (metodo !== 'GET') {
  cabecalhos['X-CSRF-Token'] = estado.tokenCsrf;
  cabecalhos['Idempotency-Key'] = opcoes.key || gerar_chave();
 }
 const resposta = await fetch(montar_url_da_api(caminho), {
  method: metodo,
  headers: cabecalhos,
  credentials: 'same-origin',
  body: opcoes.data !== undefined ? JSON.stringify(opcoes.data) : undefined
 });
 const dados = await resposta.json().catch(() => ({error:'Resposta inesperada do servidor.'}));
 if (!resposta.ok) {
  const erro = new Error(dados.error || 'Não foi possível concluir.');
  erro.status = resposta.status;
  throw erro;
 }
 return dados;
}

function carregar_localizacoes() {
 if (!solicitacao_de_localizacoes) {
  solicitacao_de_localizacoes = chamar_api('/locations')
   .then(dados => {
    estado.localizacoes = dados.locations;
    estado.localizacoesCarregadas = true;
    return dados.locations;
   })
   .catch(erro => {
    solicitacao_de_localizacoes = null;
    throw erro;
   });
 }
 return solicitacao_de_localizacoes;
}

async function garantir_localizacoes() {
 if (!estado.localizacoesCarregadas) await carregar_localizacoes();
}

function mostrar_aviso(mensagem, ehErro = false) {
 const elemento = document.createElement('div');
 elemento.className = 'toast' + (ehErro ? ' error' : '');
 elemento.textContent = mensagem;
 elemento.setAttribute('data-liquid-glass', '');
 elemento.dataset.lgDepth = '6';
 elemento.dataset.lgStrength = '22';
 elemento.dataset.lgCab = '1.0';
 elemento.dataset.lgBlur = '12';
 consultar_elemento('#toasts').append(elemento);
 window.LiquidGlassEngine?.initLiquidGlass(consultar_elemento('#toasts'));
 setTimeout(() => elemento.remove(), ehErro ? 8500 : 5000);
}

const tratar_falha_assincrona = operacao => (...argumentos) => Promise.resolve().then(() => operacao(...argumentos)).catch(erro => mostrar_aviso(erro.message, true));

function criar_botao(rotulo, acao, nomeIcone = '', principal = false, atributosExtras = '') {
 return `<button class="button${principal ? ' primary' : ''}" data-action="${acao}" ${atributosExtras}>${nomeIcone ? criar_icone_svg(nomeIcone) : ''}${escapar_html(rotulo)}</button>`;
}

function montar_selo_estoque(item) { return item.available === 0 ? '<span class="badge red">Sem estoque</span>' : item.low ? '<span class="badge warn">Repor estoque</span>' : '<span class="badge">Em dia</span>'; }

function montar_estado_vazio(titulo, mensagem, acao = '') { return `<div class="empty"><div class="empty-icon">${criar_icone_svg('box')}</div><h3>${escapar_html(titulo)}</h3><p>${escapar_html(mensagem)}</p>${acao}</div>`; }
function opcoes_de_localizacao(localizacaoSelecionada = '', locais = estado.localizacoes, priorizarLocaisDisponiveis = false) {
 const localizacaoEscolhida = locais.find(local => local.id === Number(localizacaoSelecionada))
  || (priorizarLocaisDisponiveis ? locais.find(local => local.usable) : null)
  || locais[0];
 const textoInicial = locais.length ? 'Selecione uma localização' : 'Nenhuma localização disponível';
 return `<option value="">${textoInicial}</option>` + locais.map(local =>
  `<option value="${local.id}" ${local.id === localizacaoEscolhida?.id ? 'selected' : ''}>${escapar_html(local.path)}${local.usable ? '' : ' (indisponível)'}</option>`
 ).join('');
}
function abrir_modal(titulo, conteudo, larga = false) {
 parar_camera();
 const janela = consultar_elemento('#modal');
 if (janela.open) janela.close();
 janela.classList.toggle('wide', larga);
 consultar_elemento('#modal-title').textContent = titulo;
 consultar_elemento('#modal-content').innerHTML = conteudo;
 inserir_icones(janela);
 janela.showModal();
 delete janela.dataset.lgLastSize;
 window.LiquidGlassEngine?.initLiquidGlass(janela);
 consultar_elementos('form', janela).forEach(formulario => {
  const invalidarChaveDeRepeticao = () => { delete formulario.dataset.requestKey; };
  formulario.addEventListener('input', invalidarChaveDeRepeticao);
  formulario.addEventListener('change', invalidarChaveDeRepeticao);
 });
 return janela;
}
function fechar_modal() { parar_camera(); consultar_elemento('#modal').close(); }
function obter_chave_do_formulario(formulario) { return formulario.dataset.requestKey ||= gerar_chave(); }
async function enviar_formulario(formulario, executar) {
 const botaoEnvio = consultar_elemento('button[type="submit"]', formulario);
 const areaDeErro = consultar_elemento('.error', formulario);
 botaoEnvio.disabled = true;
 if (areaDeErro) areaDeErro.textContent = '';
 try {
  await executar(new FormData(formulario));
 } catch (erro) {
  if (areaDeErro) areaDeErro.textContent = erro.message;
  else mostrar_aviso(erro.message, true);
 } finally {
  botaoEnvio.disabled = false;
 }
}

// Entrada, autenticação e carregamento inicial dos dados.
async function mostrar_tela_de_acesso() {
 consultar_elemento('#boot').hidden = true; consultar_elemento('#workspace').hidden = true;
 if (usa_integracao) { consultar_elemento('#auth').hidden = true; consultar_elemento('#boot').hidden = false; consultar_elemento('#boot').textContent = 'A sessão do Casa Nova não está disponível. Entre novamente pelo sistema principal.'; return; }
 const situacao = await chamar_api('/public-status');
 estado.tokenCsrf = situacao.csrf;
 consultar_elemento('#auth').hidden = false;
 if (situacao.integration_only) {
  consultar_elemento('#auth-form').hidden = true;
  consultar_elemento('#auth-description').textContent = 'Este inventário é acessado pelo Casa Nova.';
  return;
 }
 const primeiroAcesso = situacao.setup_required;
 const formulario = consultar_elemento('#auth-form');
 formulario.dataset.setup = primeiroAcesso ? '1' : '0';
 consultar_elemento('#auth-title').textContent = primeiroAcesso ? 'Configurar inventário' : 'Acessar inventário';
 consultar_elemento('#auth-description').textContent = primeiroAcesso
  ? 'Crie a conta de administrador para começar.'
  : 'Entre com sua conta da equipe de TI.';
 consultar_elemento('#name-label').hidden = !primeiroAcesso;
 formulario.elements.name.required = primeiroAcesso;
 consultar_elemento('#password-confirm-label').hidden = !primeiroAcesso;
 formulario.elements.password_confirm.required = primeiroAcesso;
 formulario.elements.password.minLength = primeiroAcesso ? 12 : 1;
 formulario.elements.password.autocomplete = primeiroAcesso ? 'new-password' : 'current-password';
 consultar_elemento('#auth-submit').textContent = primeiroAcesso
  ? 'Criar administrador e começar'
  : 'Entrar';
 consultar_elemento('#setup-note').hidden = !primeiroAcesso;
 consultar_elemento('#setup-note').textContent = 'Use pelo menos 12 caracteres na senha.';
}
async function iniciar_interface() {
 try {
  const sessao = await chamar_api('/session');
  estado.usuario = sessao.user;
  estado.recursos = sessao.features;
  estado.enderecoDoChamado = sessao.ticket_url;
  if (!usa_integracao) estado.tokenCsrf = sessao.csrf;
 } catch (erro) {
  if (erro.status === 401 || erro.status === 403) return mostrar_tela_de_acesso();
  throw erro;
 }
 consultar_elemento('#boot').hidden = true; consultar_elemento('#auth').hidden = true; consultar_elemento('#workspace').hidden = false;
 consultar_elemento('#user-name').textContent = estado.usuario.name.split(/\s+/)[0];
 consultar_elemento('#users-nav').hidden = !tem_permissao('admin') || estado.usuario.source === 'erp';
 if (usa_integracao) { consultar_elementos('.brand').forEach(link => { link.href = '/'; }); }
 await renderizar_tela();
 const carregamentoDeLocalizacoes = carregar_localizacoes().then(() => null, erro => erro);
 await atualizar_dados({incluirLocalizacoes: false});
 estado.carregandoVisaoGeral = false;
 if (estado.tela === 'dashboard') await renderizar_tela();
 const erroDeLocalizacoes = await carregamentoDeLocalizacoes;
 if (erroDeLocalizacoes) throw erroDeLocalizacoes;
 const parametros = new URLSearchParams(location.search);
 if (/^[1-9]\d*$/.test(parametros.get('item') || '')) {
  await abrir_detalhe_do_item(
   Number(parametros.get('item')),
   Number(parametros.get('asset')) || null
  );
 }
}
async function atualizar_dados({incluirLocalizacoes = true} = {}) {
 const requisicoes = [chamar_api('/summary'), chamar_api('/alerts')];
 if (incluirLocalizacoes) requisicoes.push(chamar_api('/locations'));
 const [resumoRecebido, alertasRecebidos, localizacoesRecebidas] = await Promise.all(requisicoes);
 const dadosVisiveisDoResumo = dados => [
  dados.catalog_count,
  dados.available_items,
  dados.active_loans,
  dados.overdue,
  dados.low_count,
  dados.empty_count,
  dados.recent
 ];
 const resumoMudou = JSON.stringify(dadosVisiveisDoResumo(estado.resumo))
  !== JSON.stringify(dadosVisiveisDoResumo(resumoRecebido));
 const alertasMudaram = JSON.stringify(estado.alertas) !== JSON.stringify(alertasRecebidos.alerts);

 estado.resumo = resumoRecebido;
 estado.alertas = alertasRecebidos.alerts;
 if (localizacoesRecebidas) {
  estado.localizacoes = localizacoesRecebidas.locations;
  estado.localizacoesCarregadas = true;
 }

 consultar_elemento('#nav-alert-count').textContent = estado.alertas.length;
 consultar_elemento('#nav-alert-count').hidden = !estado.alertas.length;
 consultar_elemento('#mobile-alert-dot').hidden = !estado.alertas.length;
 return resumoMudou || alertasMudaram;
}

function sincronizar_menu() {
 const barraLateral = consultar_elemento('.sidebar');
 const botaoDoMenu = consultar_elemento('#menu-toggle');
 const telaPequena = matchMedia('(max-width:900px)').matches;
 if (!telaPequena) barraLateral.classList.remove('open');
 const menuAberto = barraLateral.classList.contains('open');
 barraLateral.inert = telaPequena && !menuAberto;
 consultar_elemento('#main').inert = telaPequena && menuAberto;
 consultar_elemento('.mobile-nav').inert = telaPequena && menuAberto;
 consultar_elemento('#menu-shade').hidden = !telaPequena || !menuAberto;
 botaoDoMenu.setAttribute('aria-expanded', String(menuAberto));
 botaoDoMenu.setAttribute('aria-label', menuAberto ? 'Fechar menu' : 'Abrir menu');
 if (!telaPequena || menuAberto) {
  delete barraLateral.dataset.lgLastSize;
  window.LiquidGlassEngine?.initLiquidGlass(barraLateral);
  window.LiquidGlassEngine?.initLiquidGlass(consultar_elemento('.mobile-nav'));
 }
}
function configurar_magnificacao_do_dock() {
 const dock = consultar_elemento('.nav-dock');
 if (!dock) return;
 const movimentoReduzido = matchMedia('(prefers-reduced-motion: reduce)');
 let cursorX = null, framePendente = false, mouseNoDock = false;
 const botoes = () => consultar_elementos('.nav-item', dock).filter(botao => !botao.hidden && botao.getClientRects().length);
 const atualizar = x => {
  if (movimentoReduzido.matches) return;
  botoes().forEach(botao => {
   const icone = consultar_elemento('.icon', botao);
   if (!icone) return;
   const caixa = icone.getBoundingClientRect();
   const distancia = Math.abs(x - (caixa.left + caixa.width / 2));
   const alcance = 152;
   const proximidade = Math.max(0, 1 - distancia / alcance);
   const curva = proximidade * proximidade * (3 - 2 * proximidade);
   const escala = 1 + .48 * curva;
   const elevacao = 8 * curva;
   icone.style.transform = `translateY(${-elevacao.toFixed(2)}px) scale(${escala.toFixed(3)})`;
   icone.style.filter = `drop-shadow(0 ${2 + 4 * curva}px ${4 + 5 * curva}px rgba(0,0,0,${(.12 + .2 * curva).toFixed(2)}))`;
  });
 };
 const restaurar = () => {
  cursorX = null;
  botoes().forEach(botao => {
   const icone = consultar_elemento('.icon', botao);
   if (icone) { icone.style.removeProperty('transform'); icone.style.removeProperty('filter'); }
  });
 };
 dock.addEventListener('pointerenter', evento => { if (evento.pointerType === 'mouse' || evento.pointerType === 'pen') mouseNoDock = true; });
 dock.addEventListener('pointermove', evento => {
  if (evento.pointerType !== 'mouse' && evento.pointerType !== 'pen') return;
  mouseNoDock = true; cursorX = evento.clientX;
  if (framePendente) return;
  framePendente = true;
  requestAnimationFrame(() => { framePendente = false; if (cursorX !== null) atualizar(cursorX); });
 });
 dock.addEventListener('pointerleave', () => { mouseNoDock = false; if (!dock.contains(document.activeElement)) restaurar(); });
 dock.addEventListener('focusin', evento => {
  if (mouseNoDock || !evento.target.closest('.nav-item')) return;
  const icone = consultar_elemento('.icon', evento.target.closest('.nav-item'));
  if (icone) atualizar(icone.getBoundingClientRect().left + icone.getBoundingClientRect().width / 2);
 });
 dock.addEventListener('focusout', () => requestAnimationFrame(() => { if (!mouseNoDock && !dock.contains(document.activeElement)) restaurar(); }));
 movimentoReduzido.addEventListener('change', () => { if (movimentoReduzido.matches) restaurar(); });
}
const titulos_das_telas = {dashboard:'Visão geral', inventory:'Catálogo', movements:'Movimentações', alerts:'Reposição', locations:'Localizações', providers:'Prestadores', settings:'Configurações', users:'Usuários e acessos'};
let temporizador_da_busca;
async function navegar_para(tela, modoDeMovimentacao = 'history') {
 clearTimeout(temporizador_da_busca);
 estado.tela = tela;
 estado.telaMovimentacoes = modoDeMovimentacao;
 estado.pagina = 1; estado.busca = ''; estado.categoria = ''; estado.somenteEstoqueBaixo = false;
 consultar_elemento('.sidebar').classList.remove('open'); sincronizar_menu();
 window.scrollTo({top:0, behavior:'instant'});
 consultar_elemento('#main').focus({preventScroll:true});
 if (tela === 'locations') await garantir_localizacoes();
 return renderizar_tela();
}
// Navegação e renderização das telas principais.
function acoes_da_pagina(tela) {
 let acoes = '';
 if (tela === 'dashboard') acoes += `<button class="focus-toggle" id="focus-toggle" type="button" data-action="focus-mode" aria-pressed="${estado.modoFoco}">${criar_icone_svg('bolt')}<span>${estado.modoFoco?'Sair do foco':'Modo Foco'}</span><span class="focus-indicator" aria-hidden="true"></span></button>
   <button class="notification-button" type="button" data-view="alerts" aria-label="Notificações${estado.alertas.length?`: ${estado.alertas.length} reposições pendentes`:''}">${criar_icone_svg('bell')}${estado.alertas.length?`<span class="notification-count">${estado.alertas.length}</span>`:''}</button>
   ${criar_botao('Localizar por código','lookup','scan')}`;
 if (tela === 'inventory') acoes += criar_botao('Ler código','lookup','scan') + (tem_permissao('write') ? criar_botao('Cadastrar item','new-item','plus',true) : '');
 if (tela === 'locations' && tem_permissao('write')) acoes += criar_botao('Nova localização','new-location','plus',true);
 if (tela === 'providers' && tem_permissao('write')) acoes += criar_botao('Cadastrar prestador','new-provider','plus',true);
 if (tela === 'users' && tem_permissao('admin')) acoes += criar_botao('Novo usuário','new-user','plus',true);
 if (estado.usuario?.source !== 'erp') acoes += `<button class="logout-button" type="button" data-action="logout" aria-label="Sair" title="Sair">${criar_icone_svg('logout')}</button>`;
 return acoes;
}
function montar_cartao_resumo(tela, rotulo, valor, dica, simbolo, requerAtencao = false, modo = '') {
 return `<button class="summary-card${requerAtencao?' attention':''}" data-view="${tela}" data-mode="${modo}" data-liquid-glass data-lg-depth="8" data-lg-strength="24" data-lg-cab="1.0" data-lg-blur="12" data-lg-saturate="1.35" data-lg-brightness="1.03">
   <span class="metric-icon">${criar_icone_svg(simbolo)}</span>
   <span class="metric-name">${rotulo}</span><strong>${valor}</strong><small>${dica}</small>
 </button>`;
}
function montar_atividade_recente(movimentacoes) {
 const registros = (movimentacoes || []).slice(0,4);
 const lista = registros.length ? `<ul class="activity-list">${registros.map(movimentacao=>`<li>
   <button class="activity-link" data-action="detail" data-id="${movimentacao.item_id}" data-asset="${movimentacao.asset_id||''}">
     <span class="tile-icon">${criar_icone_svg('activity')}</span>
     <span class="activity-item"><strong>${escapar_html(movimentacao.item_name)}</strong><small>${escapar_html(nomes_das_movimentacoes[movimentacao.kind]||movimentacao.kind)} · ${movimentacao.quantity} ${escapar_html(movimentacao.unit)}</small></span>
     <small class="activity-time">${escapar_html(formatar_data_hora(movimentacao.created_at))}</small>
     <span class="badge activity-status">${criar_icone_svg('check')}Registrado</span>
   </button>
 </li>`).join('')}</ul>` : `<div class="activity-empty"><span class="tile-icon">${criar_icone_svg('clock')}</span><div><strong>Nenhuma movimentação recente</strong><small>Entradas, retiradas e devoluções aparecem aqui.</small></div></div>`;
 return `<section class="panel recent-panel" aria-labelledby="recent-heading"><div class="recent-header">
   <h2 id="recent-heading"><span class="recent-heading-icon">${criar_icone_svg('clock')}</span>Movimentações recentes</h2>
   <button class="text-button" data-view="movements">Ver histórico ${criar_icone_svg('arrow')}</button>
 </div>${lista}</section>`;
}
function montar_visao_geral() {
 const resumo = estado.resumo;
 const podeCadastrar = tem_permissao('write');
 if (estado.carregandoVisaoGeral) return montar_esqueleto_da_visao_geral();
 const destaque = `<section class="feature" data-liquid-glass data-lg-depth="12" data-lg-strength="34" data-lg-cab="1.6" data-lg-blur="14" data-lg-saturate="1.5" data-lg-brightness="1.05">
   <div class="feature-copy"><span class="feature-icon">${criar_icone_svg(podeCadastrar?'camera':'search')}</span>
     <h2>${podeCadastrar?'Cadastro por foto':'Consultar inventário'}</h2>
     <p>${podeCadastrar?(estado.recursos.vision?'Fotografe o equipamento ou a etiqueta. A IA sugere a identificação para você revisar.':'Anexe uma foto do equipamento ou da etiqueta e confirme os dados do item.'):'Encontre um equipamento pelo nome, código ou modelo.'}</p>
     <div class="feature-actions">${podeCadastrar?criar_botao('Ler uma foto','new-photo','camera',true) + '<button class="feature-link" data-action="photo-help">Aprender mais</button>':criar_botao('Abrir inventário','all-items','box')}</div>
   </div>
   <div class="feature-art" aria-hidden="true"><span class="feature-art-frame">${criar_icone_svg('box')}</span></div>
 </section>`;
 return `<div class="dashboard-grid">${destaque}<section class="stock-summary" aria-labelledby="summary-heading"><header class="stock-summary-header"><h2 id="summary-heading">${criar_icone_svg('box')}Resumo do estoque</h2><button class="text-button" data-view="inventory">Ver detalhes ${criar_icone_svg('arrow')}</button></header><div class="summary-grid">
  ${montar_cartao_resumo('inventory','Itens no catálogo',resumo.catalog_count,`${resumo.available_items} com saldo disponível`,'box')}
  ${montar_cartao_resumo('movements','Entregas em aberto',resumo.active_loans,resumo.overdue?`${resumo.overdue} com prazo vencido`:'Aguardando devolução','activity',resumo.overdue>0,'pending')}
  ${montar_cartao_resumo('alerts','Reposição pendente',resumo.low_count,resumo.empty_count?`${resumo.empty_count} sem estoque`:(resumo.low_count?'No estoque mínimo ou abaixo':'Nenhum item abaixo do mínimo'),'bell',resumo.low_count>0)}
 </div></section>${montar_atividade_recente(resumo.recent)}</div>`;
}
function montar_esqueleto_da_visao_geral() {
 return `<div class="dashboard-grid dashboard-loading" role="status" aria-busy="true" aria-label="Carregando visão geral">
  <section class="feature skeleton-feature"><div class="feature-copy"><span class="skeleton-block skeleton-icon"></span><span class="skeleton-line skeleton-title"></span><span class="skeleton-line skeleton-copy"></span><span class="skeleton-line skeleton-copy short"></span><span class="skeleton-block skeleton-action"></span></div><div class="feature-art" aria-hidden="true"><span class="feature-art-frame">${criar_icone_svg('box')}</span></div></section>
  <section class="stock-summary skeleton-summary" aria-hidden="true"><header class="stock-summary-header"><h2>${criar_icone_svg('box')}Resumo do estoque</h2></header><div class="summary-grid">${[0,1,2].map(()=>`<div class="summary-card skeleton-card"><span class="skeleton-block skeleton-metric-icon"></span><span class="skeleton-line skeleton-label"></span><span class="skeleton-line skeleton-value"></span><span class="skeleton-line skeleton-hint"></span></div>`).join('')}</div></section>
  <section class="panel recent-panel skeleton-recent" aria-hidden="true"><div class="recent-header"><h2><span class="recent-heading-icon">${criar_icone_svg('clock')}</span>Movimentações recentes</h2></div>${[0,1,2,3].map(()=>`<div class="skeleton-activity"><span class="skeleton-block skeleton-tile"></span><span class="skeleton-line skeleton-activity-copy"></span><span class="skeleton-line skeleton-activity-time"></span></div>`).join('')}</section>
 </div>`;
}
function nome_da_situacao_do_prestador(situacao) {
 return situacao === 'not_recommended' ? 'Não recomendado' : situacao === 'recommended' ? 'Recomendado' : 'Sem avaliação suficiente';
}
function montar_tela_de_prestadores(prestadores) {
 const recomendados = prestadores.filter(p => p.status !== 'not_recommended').length;
 const naoRecomendados = prestadores.filter(p => p.status === 'not_recommended').length;
 const exibidos = prestadores.filter(p => estado.abaPrestadores === 'blacklist' ? p.status === 'not_recommended' : p.status !== 'not_recommended');
 const cards = exibidos.length ? exibidos.map(p => `<article class="provider-card ${p.status==='not_recommended'?'provider-not-recommended':''}">
  <div class="provider-card-head"><div><h2>${escapar_html(p.name)}</h2><p class="provider-service">${escapar_html(p.service_type)}</p></div><span class="badge ${p.status==='not_recommended'?'red':p.status==='recommended'?'':'gray'}">${nome_da_situacao_do_prestador(p.status)}</span></div>
  <div class="provider-meta">${p.contact?`<p><strong>Contato</strong> ${escapar_html(p.contact)}</p>`:''}${p.usual_price?`<p><strong>Preço usual</strong> ${escapar_html(p.usual_price)}</p>`:''}<p><strong>Avaliação</strong> ${p.rating?`${'★'.repeat(p.rating)}${'☆'.repeat(5-p.rating)} (${p.rating}/5)`:'Ainda não avaliado'}</p></div>
  ${estado.abaPrestadores === 'blacklist'?`<div class="provider-notes"><strong>Motivo do registro</strong><p>${escapar_html(p.notes||'Motivo não informado. Edite o cadastro para registrar os fatos relevantes.')}</p></div>`:p.notes?`<div class="provider-notes"><strong>Observações internas</strong><p>${escapar_html(p.notes)}</p></div>`:''}
  <footer><small>${estado.abaPrestadores==='blacklist'?'Na lista desde':'Atualizado em'} ${escapar_html(formatar_data_hora(p.updated_at))} por ${escapar_html(p.updated_by)}</small>${tem_permissao('write')?`<button class="text-button" data-action="edit-provider" data-id="${p.id}">Editar cadastro</button>`:''}</footer>
 </article>`).join('') : montar_estado_vazio('Nenhum prestador cadastrado', 'Cadastre manualmente os profissionais conhecidos pela equipe.');
 return `<section class="provider-directory"><div class="provider-tabs" role="tablist" aria-label="Listas de prestadores"><button role="tab" aria-selected="${estado.abaPrestadores==='recommended'}" data-provider-tab="recommended">✓ Recomendados (${recomendados})</button><button role="tab" aria-selected="${estado.abaPrestadores==='blacklist'}" data-provider-tab="blacklist">♧ Não recomendados / Lista negra (${naoRecomendados})</button></div>${estado.abaPrestadores==='blacklist'?'<div class="provider-warning"><strong>Atenção:</strong> os prestadores abaixo estão na lista negra da equipe e não devem ser acionados sem aprovação prévia.</div>':''}<div class="provider-tools"><label class="provider-search">Buscar prestador<input id="provider-search" type="search" placeholder="${estado.abaPrestadores==='blacklist'?'Buscar na lista negra':'Buscar por nome, serviço ou contato'}" autocomplete="off"></label><p class="small muted">Cadastro interno da equipe · Dados mantidos manualmente</p><span class="provider-results-count">${exibidos.length} ${exibidos.length===1?'prestador':'prestadores'}</span></div><div id="provider-list" class="provider-grid">${cards}</div></section>`;
}
async function atualizar_lista_de_prestadores() {
 const consulta = consultar_elemento('#provider-search').value;
 const parametros = new URLSearchParams(); if (consulta) parametros.set('q', consulta);
 const dados = await chamar_api('/providers' + (parametros.size ? '?' + parametros : ''));
 consultar_elemento('#provider-list').innerHTML = montar_tela_de_prestadores(dados.providers).match(/<div id="provider-list" class="provider-grid">([\s\S]*)<\/div><\/section>$/)?.[1] || '';
}
function abrir_formulario_de_prestador(prestador = null) {
 const p = prestador || {};
 abrir_modal(prestador ? 'Editar prestador' : 'Cadastrar prestador', `<form id="provider-form" data-id="${p.id||''}"><div class="form-grid">
  <label>Nome ou empresa<input name="name" required maxlength="120" value="${escapar_html(p.name||'')}"></label>
  <label>Tipo de serviço<input name="service_type" required maxlength="160" value="${escapar_html(p.service_type||'')}" placeholder="Ex.: Elétrica, ar-condicionado"></label>
  <label class="full-width">Contato<input name="contact" maxlength="240" value="${escapar_html(p.contact||'')}" placeholder="Telefone, WhatsApp ou e-mail"></label>
  <label>Preço normalmente cobrado<input name="usual_price" maxlength="160" value="${escapar_html(p.usual_price||'')}" placeholder="Ex.: R$ 180 por visita"></label>
  <label>Avaliação<select name="rating"><option value="">Sem avaliação</option>${[5,4,3,2,1].map(n=>`<option value="${n}" ${p.rating===n?'selected':''}>${n} de 5</option>`).join('')}</select></label>
  <label class="full-width">Recomendação<select name="status">${[['recommended','Recomendado'],['unrated','Sem avaliação suficiente'],['not_recommended','Não recomendado']].map(([v,l])=>`<option value="${v}" ${(p.status||'unrated')===v?'selected':''}>${l}</option>`).join('')}</select></label>
  <label class="full-width">Observações internas<textarea name="notes" maxlength="2000" rows="4" placeholder="Registre fatos relevantes de atendimentos anteriores.">${escapar_html(p.notes||'')}</textarea></label>
  </div><p class="error" role="alert"></p><div class="form-actions"><button class="button close-modal" type="button">Cancelar</button><button class="button primary" type="submit">Salvar prestador</button></div></form>`, true);
}
async function renderizar_tela() {
 const versaoDaRenderizacao = ++estado.versao, telaAtual = estado.tela;
 consultar_elemento('#page-title').innerHTML = telaAtual==='dashboard'?'Visão <span class="title-gradient">geral</span>':titulos_das_telas[telaAtual];
 consultar_elemento('#user-greeting').hidden = telaAtual!=='dashboard';
 consultar_elemento('#user-greeting').setAttribute('aria-label',`Olá, ${estado.usuario.name}`);
 consultar_elemento('#workspace').classList.toggle('focus-mode',estado.modoFoco);
 consultar_elemento('#workspace').classList.toggle('dashboard-mode',telaAtual==='dashboard');
 document.title = titulos_das_telas[telaAtual] + ' · Inventário de TI';
 consultar_elementos('.nav-item, .mobile-tab[data-view]').forEach(elementoDeNavegacao => {
  const estaAtiva = elementoDeNavegacao.dataset.view === telaAtual;
  elementoDeNavegacao.classList.toggle('active',estaAtiva);
  if(estaAtiva) elementoDeNavegacao.setAttribute('aria-current','page'); else elementoDeNavegacao.removeAttribute('aria-current');
 });
 consultar_elemento('#heading-actions').innerHTML = acoes_da_pagina(telaAtual);
 const areaDeConteudo = consultar_elemento('#view-content');
 if (areaDeConteudo.dataset.view !== telaAtual) areaDeConteudo.innerHTML = '<div class="loading" role="status">Carregando…</div>';
 areaDeConteudo.dataset.view = telaAtual;
 let conteudoHtml;
 if (telaAtual === 'dashboard') conteudoHtml = montar_visao_geral();
 if (telaAtual === 'inventory') {
  const dadosDoCatalogo = await buscar_itens();
  conteudoHtml = `<section class="panel">${montar_barra_de_ferramentas()}<div id="items-table">${montar_tabela_de_itens(dadosDoCatalogo)}</div></section>`;
 }
 if (telaAtual === 'movements') {
  const mostrarPendencias = estado.telaMovimentacoes === 'pending';
  const dadosRecebidos = await chamar_api(mostrarPendencias ? '/movements?view=pending' : '/movements');
  conteudoHtml = `<section class="panel"><div class="section-switch" role="group" aria-label="Exibição de movimentações">
   <button data-movement-view="history" aria-pressed="${!mostrarPendencias}">Histórico</button>
   <button data-movement-view="pending" aria-pressed="${mostrarPendencias}">Entregas em aberto</button>
   </div>${mostrarPendencias ? montar_tabela_de_devolucoes_pendentes(dadosRecebidos.deliveries) : montar_tabela_de_movimentacoes(dadosRecebidos.movements)}${!mostrarPendencias && dadosRecebidos.movements.length ? '<div class="table-footer">Até 300 registros recentes</div>' : ''}</section>`;
 }
 if (telaAtual === 'alerts') conteudoHtml = montar_tela_de_reposicao();
 if (telaAtual === 'locations') conteudoHtml = montar_tela_de_localizacoes();
 if (telaAtual === 'providers') conteudoHtml = montar_tela_de_prestadores((await chamar_api('/providers')).providers);
 if (telaAtual === 'settings') {
  const categorias = tem_permissao('admin') ? (await chamar_api('/categories')).categories : [];
  conteudoHtml = montar_tela_de_configuracoes(categorias);
 }
 if (telaAtual === 'users') conteudoHtml = montar_tela_de_usuarios((await chamar_api('/users')).users);
 if (versaoDaRenderizacao !== estado.versao) return;
 areaDeConteudo.innerHTML = conteudoHtml;
 if(telaAtual==='inventory')aplicar_enquadramentos_do_catalogo(areaDeConteudo);
 window.LiquidGlassEngine?.initLiquidGlass(areaDeConteudo);
 if (telaAtual === 'providers') {
  const campo = consultar_elemento('#provider-search'); let timer;
  campo.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(tratar_falha_assincrona(atualizar_lista_de_prestadores), 180); });
 }
 if (telaAtual === 'inventory') {
  consultar_elemento('#inventory-search').addEventListener('input', evento => {
   estado.busca = evento.target.value; estado.pagina = 1;
   clearTimeout(temporizador_da_busca);
   temporizador_da_busca = setTimeout(tratar_falha_assincrona(renderizar_apenas_itens), 200);
  });
  consultar_elemento('#category-filter').value = estado.categoria; consultar_elemento('#low-filter').value = estado.somenteEstoqueBaixo ? '1' : '';
  consultar_elemento('#category-filter').addEventListener('change',tratar_falha_assincrona(async evento => {estado.categoria = evento.target.value; estado.pagina = 1; await renderizar_apenas_itens();}));
  consultar_elemento('#low-filter').addEventListener('change',tratar_falha_assincrona(async evento => {estado.somenteEstoqueBaixo = evento.target.value === '1'; estado.pagina = 1; await renderizar_apenas_itens();}));
 }
}
function buscar_itens() {
 const parametrosDaBusca = new URLSearchParams({q:estado.busca,category:estado.categoria,low:estado.somenteEstoqueBaixo?'1':'0',page:String(estado.pagina)});
 return chamar_api('/items?' + parametrosDaBusca);
}
async function renderizar_apenas_itens() {
 if (estado.tela !== 'inventory') return;
 const versaoDaRenderizacao = ++estado.versao, dadosDoCatalogo = await buscar_itens();
 if (estado.tela === 'inventory' && versaoDaRenderizacao === estado.versao && consultar_elemento('#items-table')) {
  consultar_elemento('#items-table').innerHTML = montar_tabela_de_itens(dadosDoCatalogo);
  aplicar_enquadramentos_do_catalogo(consultar_elemento('#items-table'));
 }
}
function montar_barra_de_ferramentas() {
 return `<div class="toolbar"><label class="search-field">${criar_icone_svg('search')}<input id="inventory-search" type="search" aria-label="Pesquisar inventário" placeholder="Buscar por nome, código ou modelo" value="${escapar_html(estado.busca)}"></label>
 <button class="button" type="button" data-action="filters" aria-controls="catalog-filters" aria-expanded="${Boolean(estado.categoria||estado.somenteEstoqueBaixo)}">${criar_icone_svg('filter')}Filtros</button>
 <a class="button" href="${escapar_html(montar_url_da_api('/export'))}" download>${criar_icone_svg('download')}Exportar</a></div>
 <div class="filters" id="catalog-filters" ${estado.categoria||estado.somenteEstoqueBaixo?'':'hidden'}>
 <label>Categoria<select id="category-filter"><option value="">Todas as categorias</option>${estado.resumo.categories.map(categoria=>`<option>${escapar_html(categoria)}</option>`).join('')}</select></label>
 <label>Situação<select id="low-filter"><option value="">Todas as situações</option><option value="1">Precisa de reposição</option></select></label></div>`;
}
function aplicar_enquadramento_no_catalogo(imagem) {
 const quadro=imagem.parentElement;
 if(!imagem.complete){
  if(imagem.dataset.cropLoadListener!=='1'){
   imagem.dataset.cropLoadListener='1';
   imagem.addEventListener('load',()=>{delete imagem.dataset.cropLoadListener;aplicar_enquadramento_no_catalogo(imagem);},{once:true});
  }
  return;
 }
 if(!imagem.naturalWidth || !quadro?.clientWidth || !quadro?.clientHeight)return;
 if(imagem.dataset.cropEnabled!=='1'){
  imagem.style.position='';imagem.style.left='';imagem.style.top='';imagem.style.width='100%';imagem.style.height='100%';imagem.style.maxWidth='';imagem.style.objectFit='contain';imagem.style.transform='none';
  return;
 }
 const largura=quadro.clientWidth,altura=quadro.clientHeight,zoom=Number(imagem.dataset.zoom)||1;
 const escala=Math.max(largura/imagem.naturalWidth,altura/imagem.naturalHeight)*zoom;
 const larguraRenderizada=imagem.naturalWidth*escala,alturaRenderizada=imagem.naturalHeight*escala;
 const sobraX=Math.max(0,larguraRenderizada-largura),sobraY=Math.max(0,alturaRenderizada-altura);
 const x=Math.max(0,Math.min(100,Number(imagem.dataset.cropX)||0)),y=Math.max(0,Math.min(100,Number(imagem.dataset.cropY)||0));
 imagem.style.position='absolute';imagem.style.maxWidth='none';imagem.style.width=larguraRenderizada+'px';imagem.style.height=alturaRenderizada+'px';imagem.style.left=(-sobraX*x/100)+'px';imagem.style.top=(-sobraY*y/100)+'px';imagem.style.objectFit='fill';imagem.style.transform='none';
}
function aplicar_enquadramentos_do_catalogo(raiz=document) {
 consultar_elementos('.product-image img',raiz).forEach(aplicar_enquadramento_no_catalogo);
}
window.addEventListener('resize',()=>aplicar_enquadramentos_do_catalogo());

function montar_tabela_de_itens(dadosDoCatalogo) {
 if (!dadosDoCatalogo.items.length) {
  const haFiltrosAtivos = estado.busca || estado.categoria || estado.somenteEstoqueBaixo;
  return montar_estado_vazio(haFiltrosAtivos?'Nenhum item encontrado':'Inventário vazio',haFiltrosAtivos?'Ajuste a busca ou os filtros.':tem_permissao('write')?'Use “Cadastrar item” para registrar o primeiro equipamento.':'Os equipamentos cadastrados aparecerão aqui.');
 }
 return `<div class="product-grid">${dadosDoCatalogo.items.map(item=>`<article class="product-card"><button class="product-open" data-action="detail" data-id="${item.id}" aria-label="${escapar_html(item.name)}"><span class="product-image">${item.photo_id?`<img data-crop-enabled="${item.photo_crop_enabled?1:0}" data-crop-x="${item.photo_crop_x??50}" data-crop-y="${item.photo_crop_y??50}" data-zoom="${item.photo_zoom??1}" loading="lazy" alt="" src="${escapar_html(montar_url_da_api('/photos/'+item.photo_id))}">`:criar_icone_svg(item.mode==='individual'?'monitor':'box')}</span><span class="product-copy"><small>${escapar_html(item.category)}</small><strong>${escapar_html(item.name)}</strong><small>${escapar_html(item.sku)} · ${item.mode==='individual'?'Individual':'Por quantidade'}</small></span></button><div class="product-stock"><span>${item.available} ${escapar_html(item.unit)} disponíveis</span>${montar_selo_estoque(item)}</div></article>`).join('')}</div>
 <div class="table-footer"><span>${dadosDoCatalogo.total} ${dadosDoCatalogo.total===1?'item encontrado':'itens encontrados'}</span>${dadosDoCatalogo.pages>1?`<div class="pagination"><button class="text-button" data-action="prev-page" ${dadosDoCatalogo.page<=1?'disabled':''}>Anterior</button><span>${dadosDoCatalogo.page} / ${dadosDoCatalogo.pages}</span><button class="text-button" data-action="next-page" ${dadosDoCatalogo.page>=dadosDoCatalogo.pages?'disabled':''}>Próxima</button></div>`:''}</div>`;
}
function montar_tabela_de_devolucoes_pendentes(devolucoes) {
 if (!devolucoes.length) return montar_estado_vazio('Nenhuma entrega em aberto','Os itens emprestados ou em uso aparecerão aqui.');
 return `<div class="table-scroll"><table><thead><tr><th>Item</th><th>Responsável</th><th>Pendente</th><th>Prazo</th></tr></thead><tbody>${devolucoes.map(devolucao=>`<tr><td><button class="text-button" data-action="detail" data-id="${devolucao.item_id}" data-asset="${devolucao.asset_id || ''}">${escapar_html(devolucao.name)}</button><small>${escapar_html(devolucao.tag||devolucao.sku)}</small></td><td>${escapar_html(devolucao.assignee)}</td><td>${devolucao.quantity} ${escapar_html(devolucao.unit)}</td><td>${escapar_html(formatar_data(devolucao.due_date))} ${devolucao.overdue?'<span class="badge warn">Vencido</span>':''}</td></tr>`).join('')}</tbody></table></div>`;
}
function montar_tabela_de_movimentacoes(movimentacoes) {
 if (!movimentacoes.length) return montar_estado_vazio('Nenhuma movimentação registrada','As entradas, retiradas e devoluções aparecerão aqui.');
 return `<div class="table-scroll"><table><thead><tr><th>Data / responsável</th><th>Item</th><th>Movimentação</th><th>Origem / destino</th><th>Motivo / chamado</th></tr></thead><tbody>${movimentacoes.map(movimentacao=>`<tr>
 <td>${escapar_html(formatar_data_hora(movimentacao.created_at))}<small>${escapar_html(movimentacao.actor_name)}</small></td>
 <td><button class="text-button" data-action="detail" data-id="${movimentacao.item_id}" data-asset="${movimentacao.asset_id||''}">${escapar_html(movimentacao.item_name)}</button><small>${escapar_html(movimentacao.tag||movimentacao.sku)}</small></td>
 <td>${escapar_html(nomes_das_movimentacoes[movimentacao.kind]||movimentacao.kind)} · ${movimentacao.quantity} ${escapar_html(movimentacao.unit)}<small>${escapar_html(movimentacao.assignee)}</small></td>
 <td>${escapar_html(movimentacao.source_name||'—')} / ${escapar_html(movimentacao.destination_name||'—')}</td>
 <td class="reason-cell">${escapar_html(movimentacao.reason)}${movimentacao.ticket_id?`<small>${estado.enderecoDoChamado?`<a href="${escapar_html(estado.enderecoDoChamado+movimentacao.ticket_id)}" target="_blank" rel="noopener">Chamado #${movimentacao.ticket_id}</a>`:`Chamado #${movimentacao.ticket_id}`}</small>`:''}</td></tr>`).join('')}</tbody></table></div>`;
}
function montar_tela_de_reposicao() {
 if (!estado.alertas.length) return `<section class="panel">${montar_estado_vazio('Nenhuma reposição pendente','Os itens aparecem aqui quando o saldo disponível atinge o mínimo.')}</section>`;
 return `<div class="alert-grid">${estado.alertas.map(alerta=>`<article class="panel alert-card" data-liquid-glass data-lg-depth="8" data-lg-strength="24" data-lg-cab="1.0" data-lg-blur="12" data-lg-saturate="1.35" data-lg-brightness="1.03">
  <header><span class="badge ${alerta.available===0?'red':'warn'}">${alerta.available===0?'Sem estoque':'Estoque baixo'}</span>
  <h2><button class="item-name" data-action="detail" data-id="${alerta.item_id}">${escapar_html(alerta.name)}</button></h2><small>${escapar_html(alerta.sku)}</small></header>
  <dl class="alert-numbers"><div><dt>Disponível</dt><dd>${alerta.available} <small>${escapar_html(alerta.unit)}</small></dd></div><div><dt>Mínimo</dt><dd>${alerta.minimum}</dd></div><div><dt>Meta</dt><dd>${alerta.target}</dd></div></dl>
  <p class="order-note">${alerta.replenish?`Repor <strong>${alerta.replenish} ${escapar_html(alerta.unit)}</strong> para atingir a meta.`:'Defina a meta de reposição no cadastro.'}</p>
  <small>Desde ${escapar_html(formatar_data_hora(alerta.opened_at))}${alerta.acknowledged_at?' · Ciência registrada':''}</small>
  <div class="alert-actions">${tem_permissao('move')?criar_botao('Registrar entrada','restock','plus',true,`data-id="${alerta.item_id}"`):''}${tem_permissao('move')&&!alerta.acknowledged_at?criar_botao('Registrar ciência','ack','check',false,`data-id="${alerta.id}"`):''}</div>
 </article>`).join('')}</div>`;
}
function montar_tela_de_localizacoes() {
 return `<section class="panel">${estado.localizacoes.length?estado.localizacoes.map(loc=>`<div class="location-row"><span class="tile-icon">${criar_icone_svg('location')}</span><div><strong>${escapar_html(loc.name)}</strong>${loc.path!==loc.name?`<small>${escapar_html(loc.path)}</small>`:''}</div><span class="badge ${loc.usable?'':'gray'}">${loc.usable?'Disponível':'Indisponível'}</span></div>`).join(''):montar_estado_vazio('Nenhuma localização','Cadastre a sala, o armário ou a prateleira onde os itens ficam.')}</section>`;
}
function montar_linha_de_configuracao(icone, titulo, situacao, conteudo) {
 return `<details class="setting-row"><summary><span class="tile-icon">${criar_icone_svg(icone)}</span><strong>${titulo}</strong><span class="setting-status">${situacao}</span>${criar_icone_svg('chevron')}</summary><div class="setting-body">${conteudo}</div></details>`;
}
function montar_tela_de_configuracoes(categorias = []) {
 return `<section class="panel">
 ${tem_permissao('admin') ? montar_linha_de_configuracao('box','Categorias do catálogo',categorias.filter(c=>c.active).length+' ativas',`<p class="small muted">As categorias ativas aparecem no cadastro. Renomear uma categoria também atualiza os itens associados. Categorias em uso precisam ser reclassificadas antes de desativar.</p><form id="category-form" class="form-grid"><label>Nova categoria<input name="name" required maxlength="80" placeholder="Ex.: Segurança"></label><button class="button primary" type="submit">Adicionar categoria</button></form><div class="detail-table"><table><thead><tr><th>Categoria</th><th>Situação</th><th>Ações</th></tr></thead><tbody>${categorias.map(c=>`<tr><td>${escapar_html(c.name)}</td><td>${c.active?'Ativa':'Desativada'}</td><td><button class="text-button" data-action="rename-category" data-id="${c.id}">Renomear</button> <button class="text-button" data-action="toggle-category" data-id="${c.id}" data-active="${c.active?'0':'1'}">${c.active?'Desativar':'Reativar'}</button></td></tr>`).join('')}</tbody></table></div>`) : ''}
 ${montar_linha_de_configuracao('camera','Identificação por foto',estado.recursos.vision?'IA configurada':'IA sem chave','A foto pode ser anexada ao cadastro. Para receber sugestões de nome, marca e modelo, configure a chave de IA no ambiente do serviço. Revise os dados antes de salvar.')}
 ${montar_linha_de_configuracao('bell','Alertas por e-mail',estado.recursos.email?'SMTP configurado':'E-mail sem configuração','O painel de reposição acompanha o saldo disponível após cada movimentação. Para receber e-mails, configure o SMTP e agende a rotina de notificações.')}
 ${montar_linha_de_configuracao('users','Acesso ao Casa Nova',estado.usuario.source==='erp'?'Integrado':'Acesso local','Na integração, o login e as permissões vêm do Casa Nova. O administrador precisa instalar e homologar o adaptador no ERP para habilitar esse acesso.')}
 ${montar_linha_de_configuracao('shield','Exportação e backup','',`Para recuperar o inventário, guarde cópias do banco, das fotos e da configuração. O CSV contém os itens do catálogo. <a class="text-button" href="${escapar_html(montar_url_da_api('/export'))}" download>Baixar catálogo em CSV</a>`)}
 </section>`;
}
function montar_tela_de_usuarios(usuarios) {
 return `<section class="panel"><div class="table-scroll"><table><thead><tr><th>Nome</th><th>Usuário</th><th>Perfil</th><th>Situação</th><th>Ação</th></tr></thead><tbody>${usuarios.map(usuario=>`<tr><td>${escapar_html(usuario.name)}</td><td>${escapar_html(usuario.username)}</td><td>${escapar_html(nomes_dos_perfis[usuario.role])}</td><td><span class="badge ${usuario.active?'':'gray'}">${usuario.active?'Ativo':'Desativado'}</span></td><td>${criar_botao(usuario.active?'Desativar':'Reativar','toggle-user','',false,`data-id="${usuario.id}" data-active="${usuario.active?'0':'1'}"`)}</td></tr>`).join('')}</tbody></table></div>
 ${montar_linha_de_configuracao('shield','Permissões de cada perfil','','Consulta permite ler o inventário. Operadores cadastram e movimentam itens. Administradores também gerenciam acessos e corrigem contagens.')}</section>`;
}
function montar_saldos_do_item(detalhes, idDoPatrimonio) {
 const caminhosPorLocalizacao = new Map(estado.localizacoes.map(local=>[local.id,local.path]));
 const item = detalhes.item;
 if (item.mode === 'individual') return `<h3 class="section-title">Patrimônios</h3><div class="detail-table"><table><thead><tr><th>Patrimônio / série</th><th>Situação</th><th>Local / responsável</th><th>Ação</th></tr></thead><tbody>${detalhes.assets.map(patrimonio=>`<tr class="${patrimonio.id===idDoPatrimonio?'chosen':''}"><td><strong class="tag-code">${escapar_html(patrimonio.tag)}</strong><small>${escapar_html(patrimonio.serial||'Sem número de série')}</small><small>${escapar_html(patrimonio.condition)}</small></td><td><span class="badge ${patrimonio.state==='maintenance'?'warn':patrimonio.state==='retired'?'gray':''}">${escapar_html(nomes_dos_estados[patrimonio.state])}</span></td><td>${escapar_html(caminhosPorLocalizacao.get(patrimonio.location_id)||'—')}<small>${escapar_html(patrimonio.assignee)}</small>${patrimonio.due_date?`<small>Devolver até ${escapar_html(formatar_data(patrimonio.due_date))}</small>`:''}</td><td>${tem_permissao('move')&&patrimonio.state!=='retired'?criar_botao('Movimentar','move','',false,`data-id="${item.id}" data-asset="${patrimonio.id}"`):'—'}</td></tr>`).join('')||'<tr><td colspan="4">Nenhum patrimônio registrado.</td></tr>'}</tbody></table></div>`;
 const saldos = detalhes.balances.filter(linha=>linha.quantity>0);
 return `<h3 class="section-title">Saldo por localização</h3><div class="detail-table"><table><thead><tr><th>Localização</th><th>Quantidade</th><th>Condição do local</th></tr></thead><tbody>${saldos.map(saldo=>`<tr><td>${escapar_html(caminhosPorLocalizacao.get(saldo.location_id)||saldo.name)}</td><td>${saldo.quantity} ${escapar_html(item.unit)}</td><td>${saldo.usable?'Disponível':'Indisponível'}</td></tr>`).join('')||'<tr><td colspan="3">Sem saldo nas localizações.</td></tr>'}</tbody></table></div>
 ${detalhes.loans.length?`<h3 class="section-title">Empréstimos pendentes</h3><div class="detail-table"><table><thead><tr><th>Responsável</th><th>Pendente</th><th>Prazo</th></tr></thead><tbody>${detalhes.loans.map(emprestimo=>`<tr><td>${escapar_html(emprestimo.assignee)}</td><td>${emprestimo.quantity-emprestimo.returned} ${escapar_html(item.unit)}</td><td>${escapar_html(formatar_data(emprestimo.due_date))}</td></tr>`).join('')}</tbody></table></div>`:''}`;
}
function montar_dado_da_ficha(rotulo, valor) { return `<div><dt>${rotulo}</dt><dd>${escapar_html(valor)}</dd></div>`; }
// Fichas de item, cadastro, fotos e movimentações.
async function abrir_detalhe_do_item(idDoItem, idDoPatrimonio = null) {
 await garantir_localizacoes();
 const detalhes = await chamar_api('/items/'+idDoItem), item = detalhes.item;
 const imagem = item.photo_id?`<img src="${escapar_html(montar_url_da_api('/photos/'+item.photo_id))}" alt="Foto do item">`:criar_icone_svg(item.mode==='individual'?'monitor':'box');
 const botoesDeAcao = (tem_permissao('write')&&item.photo_id?criar_botao('Ajustar destaque','edit-crop','edit',false,`data-id="${item.id}"`):'') + (tem_permissao('move')?criar_botao('Movimentar','move','activity',true,`data-id="${item.id}" ${idDoPatrimonio?`data-asset="${idDoPatrimonio}"`:''}`):'') + criar_botao('Etiquetas QR','labels','scan',false,`data-id="${item.id}"`);
 const conteudoDoDetalhe = `<div class="detail-intro"><span class="detail-image">${imagem}</span><div><strong>${escapar_html(item.sku)}</strong><small>${escapar_html(item.category)}</small></div>${montar_selo_estoque(item)}</div>
 <div class="section-switch" role="group" aria-label="Informações do item"><button data-detail-tab="stock" aria-pressed="true">Estoque</button><button data-detail-tab="info" aria-pressed="false">Ficha técnica</button><button data-detail-tab="history" aria-pressed="false">Histórico</button></div>
 <section data-detail-panel="stock"><div class="detail-toolbar">${botoesDeAcao}</div><dl class="detail-stats">${montar_dado_da_ficha('Disponível',item.available+' '+item.unit)}${montar_dado_da_ficha('Em uso',item.assigned+' '+item.unit)}${montar_dado_da_ficha('Mínimo',item.minimum)}${montar_dado_da_ficha('Meta',item.target)}</dl>${montar_saldos_do_item(detalhes,idDoPatrimonio)}</section>
 <section data-detail-panel="info" hidden>${detalhes.photo_ids?.length?`<details class="catalog-original"><summary>Fotos do item (${detalhes.photo_ids.length})</summary>${detalhes.photo_ids.map((id,indice)=>`<img loading="lazy" alt="Foto ${indice+1} do equipamento" src="${escapar_html(montar_url_da_api('/photos/'+id))}">`).join('')}</details>`:''}<dl class="fact-list">${montar_dado_da_ficha('Fabricante',item.manufacturer||'Não informado')}${montar_dado_da_ficha('Modelo',item.model||'Não informado')}${montar_dado_da_ficha('Tipo de controle',item.mode==='individual'?'Individual, com patrimônio':'Por quantidade')}${montar_dado_da_ficha('Especificações',item.specifications||'Não informadas')}</dl>${tem_permissao('write')?criar_botao('Editar cadastro','edit-item','edit',false,`data-id="${item.id}"`)+criar_botao('Excluir item','delete-item','',false,`data-id="${item.id}"`):''}</section>
 <section data-detail-panel="history" hidden>${montar_tabela_de_movimentacoes(detalhes.movements)}</section>`;
 abrir_modal(item.name,conteudoDoDetalhe,true);
}

function montar_secao_de_fotos(item) {
 return `<section class="photo-zone"><div class="photo-preview" id="photo-preview">${item?.photo_id?`<img src="${escapar_html(montar_url_da_api('/photos/'+item.photo_id))}" alt="Imagem atual do catálogo">`:criar_icone_svg('camera')}</div><div class="photo-controls"><label class="file-button">${criar_icone_svg('camera')} Anexar fotos<input id="photo-input" multiple type="file" accept="image/*"></label> <label class="file-button mobile-capture">Tirar foto<input id="camera-input" type="file" accept="image/*" capture="environment"></label>
 <button class="button photo-edit-button" id="edit-photo-crop" type="button" aria-controls="photo-editor" aria-expanded="false" ${item?.photo_id?'':'disabled'}>${criar_icone_svg('edit')}<span id="photo-edit-label">Ajustar destaque</span></button>
 ${estado.recursos.vision?'<button class="text-button" id="analyze-photo" type="button" disabled>Sugerir dados com IA</button><div id="ai-resultado" hidden class="notice" role="status" aria-live="polite"></div>':''}
 <p id="photo-status" class="small" role="status">${item?.photo_id?'As novas fotos serão adicionadas à galeria.':'A primeira foto será exibida no catálogo.'}</p></div></section>
 <section class="photo-editor" id="photo-editor" aria-label="Ajuste da imagem do catálogo" hidden>
  <p class="small">Arraste a imagem para escolher o destaque. Use os controles para ajustar posição e zoom.</p>
  <div class="photo-crop-frame" id="photo-crop-frame"><img id="photo-crop-image" alt="Prévia do enquadramento no catálogo"></div>
  <div class="photo-pan-controls">
   <label>Horizontal <input id="photo-position-x" type="range" min="0" max="100" step="1" value="50"><output id="photo-position-x-value">50%</output></label>
   <label>Vertical <input id="photo-position-y" type="range" min="0" max="100" step="1" value="50"><output id="photo-position-y-value">50%</output></label>
  </div>
  <label class="photo-zoom-control">Zoom <input id="photo-zoom" type="range" min="1" max="3" step="0.01" value="1"><output id="photo-zoom-value">100%</output></label>
  <div class="photo-editor-actions"><button class="text-button" id="reset-photo-crop" type="button">Mostrar foto inteira</button><span></span><button class="button" id="cancel-photo-crop" type="button">Cancelar</button><button class="button primary" id="apply-photo-crop" type="button">Aplicar destaque</button></div>
 </section><div id="added-photos" class="added-photos"></div>`;
}
function montar_html_do_formulario_de_item(item = null) {
 const categorias = estado.resumo.categories || [];
 const unidades = {un:'Unidade (un)',m:'Metro (m)',pct:'Pacote (pct)',cx:'Caixa (cx)'};
 return `<form id="item-form" novalidate>
  <div class="section-switch form-switch" role="group" aria-label="Etapa do cadastro">
   <button type="button" data-step="identity" aria-pressed="true">Identificação</button>
   <button type="button" data-step="stock" aria-pressed="false">Estoque</button>
  </div>
  <section data-form-panel="identity">
   ${montar_secao_de_fotos(item)}
   <div class="form-grid">
    <label class="span-2">
     Nome técnico
     <input name="name" required maxlength="180" placeholder="Ex.: Adaptador USB-C para Ethernet" value="${escapar_html(item?.name)}">
    </label>
    <label>
     Categoria
     <select name="category" required>
      <option value="" disabled ${categorias.includes(item?.category) ? '' : 'selected'}>Selecione uma categoria</option>
      ${categorias.map(categoria => `<option value="${escapar_html(categoria)}" ${item?.category === categoria ? 'selected' : ''}>${escapar_html(categoria)}</option>`).join('')}
     </select>
    </label>
    ${item ? '' : `
    <label>
     Tipo de controle
     <select name="mode">
      <option value="bulk">Por quantidade</option>
      <option value="individual">Individual, com patrimônio</option>
     </select>
    </label>`}
   </div>
   <details id="technical-fields" class="form-details">
    <summary>Dados técnicos${criar_icone_svg('chevron')}</summary>
    <div class="form-grid">
     <label>Fabricante<input name="manufacturer" maxlength="100" value="${escapar_html(item?.manufacturer)}"></label>
     <label>Modelo<input name="model" maxlength="120" value="${escapar_html(item?.model)}"></label>
     <label class="span-2">Especificações e observações<textarea name="specifications" maxlength="3000">${escapar_html(item?.specifications)}</textarea></label>
     ${item ? '' : '<label class="span-2">Código do item<input name="sku" maxlength="80" placeholder="Gerado automaticamente se vazio"></label>'}
    </div>
   </details>
  </section>
  <section data-form-panel="stock" hidden>
   <div class="form-grid">
    ${item ? '' : '<label>Quantidade inicial<input name="quantity" type="number" min="0" max="1000000" step="1" value="0" required></label>'}
    <label>
     Unidade
     <select name="unit" ${item ? 'disabled' : ''}>
      ${Object.entries(unidades).map(([codigo, rotulo]) => `<option value="${codigo}" ${item?.unit === codigo ? 'selected' : ''}>${rotulo}</option>`).join('')}
     </select>
    </label>
    ${item ? '' : `
    <label class="span-2">
     Localização
     <select name="location_id">${opcoes_de_localizacao('', estado.localizacoes, true)}</select>
     <small id="location-help" hidden>Cadastre um local na aba Localizações para informar saldo inicial.</small>
    </label>
    <label class="span-2" id="serials-group" hidden>
     Números de série
     <textarea name="serials" placeholder="Uma série por unidade, se houver"></textarea>
    </label>
    <label class="span-2" id="condition-group" hidden>
     Condição
     <select name="condition">
      <option>Não testado</option>
      <option>Testado e funcionando</option>
      <option>Novo, lacrado</option>
     </select>
    </label>`}
    <label>
     Estoque mínimo
     <input name="minimum" type="number" min="0" max="1000000" step="1" required value="${item?.minimum ?? 0}">
     <small>Abre o alerta ao atingir este saldo.</small>
    </label>
    <label>
     Meta de reposição
     <input name="target" type="number" min="0" max="1000000" step="1" required value="${item?.target ?? 0}">
     <small>Saldo desejado após a compra.</small>
    </label>
    ${item ? '' : '<label class="check-label span-2"><input type="checkbox" name="reviewed" required>Conferi a identificação e a contagem física.</label>'}
   </div>
  </section>
  <p class="error" role="alert"></p>
  <div class="form-actions">
   <button type="button" id="form-back" class="button">Cancelar</button>
   <button type="submit" class="button primary" id="form-next">Continuar</button>
  </div>
 </form>`;
}
async function abrir_formulario_de_item(idDoItem = null, iniciarPelaFoto = false, abrirAjusteDeFoto = false) {
 await garantir_localizacoes();
 const detalhesDoCadastro = idDoItem ? await chamar_api('/items/'+idDoItem) : null;
 const item = detalhesDoCadastro?.item || null;
 const dialog = abrir_modal(item?'Editar cadastro':'Cadastrar item',montar_html_do_formulario_de_item(item));
 const form = consultar_elemento('#item-form'), next = consultar_elemento('#form-next',form), back = consultar_elemento('#form-back',form);
 for(const [indice,id] of (detalhesDoCadastro?.photo_ids || []).entries()) {
  const thumb=document.createElement('img');
  thumb.src=montar_url_da_api('/photos/'+id);
  thumb.alt='Foto cadastrada '+(indice+1);
  consultar_elemento('#added-photos',form).append(thumb);
 }
 const fotosAnexadas = [];
 let etapa = 'identity', idDaFoto = null, idDaCapa=item?.photo_id||null, emProcessamento = false;
 let recorteSalvo={x:item?.photo_crop_x??50,y:item?.photo_crop_y??50,zoom:item?.photo_zoom??1,enabled:Boolean(item?.photo_crop_enabled)};
 let recorteTemporario={...recorteSalvo};
 function mostrarEtapa(novaEtapa) {
  etapa = novaEtapa;
  consultar_elementos('[data-step]',form).forEach(painel=>painel.setAttribute('aria-pressed',String(painel.dataset.step===etapa)));
  consultar_elementos('[data-form-panel]',form).forEach(painel=>{painel.hidden=painel.dataset.formPanel!==etapa;});
  back.textContent = etapa==='stock'?'Voltar':'Cancelar';
  next.textContent = etapa==='identity'?'Continuar':item?'Salvar alterações':'Confirmar cadastro';
  dialog.scrollTop = 0;
 }
 function avancarParaEstoque() {
  const campoInvalido = consultar_elemento('[data-form-panel="identity"] :invalid',form);
  if (campoInvalido) { if (campoInvalido.closest('details')) campoInvalido.closest('details').open=true; campoInvalido.reportValidity(); return; }
  mostrarEtapa('stock');
  consultar_elemento('[data-form-panel="stock"] input:not(:disabled)',form)?.focus();
 }
 consultar_elementos('[data-step]',form).forEach(tab=>tab.addEventListener('click',()=>tab.dataset.step==='identity'?mostrarEtapa('identity'):avancarParaEstoque()));
 back.addEventListener('click',()=>etapa==='stock'?mostrarEtapa('identity'):fechar_modal());
 if (!item) {
  const campoQuantidade = form.elements.quantity;
  const seletorDeLocalizacao = form.elements.location_id;
  const sincronizarLocalizacao = () => {
   seletorDeLocalizacao.required = campoQuantidade.valueAsNumber > 0;
   consultar_elemento('#location-help',form).hidden = estado.localizacoes.length > 0 || !seletorDeLocalizacao.required;
  };
  campoQuantidade.addEventListener('input',sincronizarLocalizacao);
  form.addEventListener('submit',sincronizarLocalizacao,true);
  sincronizarLocalizacao();
 }
 const minimoPermitido = form.elements.minimum, metaDeReposicao = form.elements.target;
 function validarMeta() {
  metaDeReposicao.setCustomValidity(metaDeReposicao.valueAsNumber<minimoPermitido.valueAsNumber?'A meta deve ser igual ou maior que o mínimo.':'');
 }
 [minimoPermitido,metaDeReposicao].forEach(campo=>campo.addEventListener('input',validarMeta));
 {
  const botaoDeAnalise = consultar_elemento('#analyze-photo',form), estadoDaFoto = consultar_elemento('#photo-status',form), campoDeFoto = consultar_elemento('#photo-input',form);
  const botaoDeRecorte=consultar_elemento('#edit-photo-crop',form),rotuloDoRecorte=consultar_elemento('#photo-edit-label',form),editorDeRecorte=consultar_elemento('#photo-editor',form),quadroDeRecorte=consultar_elemento('#photo-crop-frame',form),imagemDeRecorte=consultar_elemento('#photo-crop-image',form),zoomDaFoto=consultar_elemento('#photo-zoom',form),valorDoZoom=consultar_elemento('#photo-zoom-value',form),posicaoX=consultar_elemento('#photo-position-x',form),valorX=consultar_elemento('#photo-position-x-value',form),posicaoY=consultar_elemento('#photo-position-y',form),valorY=consultar_elemento('#photo-position-y-value',form);
  const seletoresDeFoto = [campoDeFoto,consultar_elemento('#camera-input',form)];
  const desativarCamposDeFoto = desativados => seletoresDeFoto.forEach(seletor=>{seletor.disabled=desativados;});
  const urlDaFoto=id=>montar_url_da_api('/photos/'+id);
  const atualizarEstiloDaMiniatura=()=>{
   const imagem=consultar_elemento('#photo-preview img',form);
   if(imagem){imagem.dataset.cropEnabled=recorteSalvo.enabled?'1':'0';imagem.dataset.cropX=recorteSalvo.x;imagem.dataset.cropY=recorteSalvo.y;imagem.dataset.zoom=recorteSalvo.zoom;aplicar_enquadramento_no_catalogo(imagem);}
  };
  const atualizarImagemPrincipal=id=>{
   idDaCapa=id;
   consultar_elemento('#photo-preview',form).innerHTML=`<img src="${escapar_html(urlDaFoto(id))}" alt="Imagem atual do catálogo">`;
   botaoDeRecorte.disabled=false;atualizarEstiloDaMiniatura();
  };
  const redesenharRecorte=()=>{
   const imagem=imagemDeRecorte,largura=quadroDeRecorte.clientWidth,altura=quadroDeRecorte.clientHeight;
   if(!imagem.complete||!imagem.naturalWidth||!largura||!altura)return;
   if(!recorteTemporario.enabled){
    imagem.style.width='100%';imagem.style.height='100%';imagem.style.left='0';imagem.style.top='0';imagem.style.objectFit='contain';
   }else{
    const escala=Math.max(largura/imagem.naturalWidth,altura/imagem.naturalHeight)*recorteTemporario.zoom;
    const larguraRenderizada=imagem.naturalWidth*escala,alturaRenderizada=imagem.naturalHeight*escala;
    const sobraX=Math.max(0,larguraRenderizada-largura),sobraY=Math.max(0,alturaRenderizada-altura);
    imagem.style.width=larguraRenderizada+'px';imagem.style.height=alturaRenderizada+'px';imagem.style.left=(-sobraX*recorteTemporario.x/100)+'px';imagem.style.top=(-sobraY*recorteTemporario.y/100)+'px';imagem.style.objectFit='fill';
   }
   zoomDaFoto.value=String(recorteTemporario.zoom);valorDoZoom.value=Math.round(recorteTemporario.zoom*100)+'%';
   posicaoX.value=String(Math.round(recorteTemporario.x));valorX.value=posicaoX.value+'%';posicaoY.value=String(Math.round(recorteTemporario.y));valorY.value=posicaoY.value+'%';
  };
  const abrirEditorDeRecorte=()=>{
   if(!idDaCapa)return;
   recorteTemporario={...recorteSalvo};editorDeRecorte.hidden=false;
   imagemDeRecorte.src=urlDaFoto(idDaCapa);redesenharRecorte();
   rotuloDoRecorte.textContent='Fechar ajuste';botaoDeRecorte.setAttribute('aria-expanded','true');
   requestAnimationFrame(redesenharRecorte);
  };
  const fecharEditorDeRecorte=aplicar=>{
   if(aplicar)recorteSalvo={...recorteTemporario};else recorteTemporario={...recorteSalvo};
   editorDeRecorte.hidden=true;rotuloDoRecorte.textContent='Ajustar destaque';botaoDeRecorte.setAttribute('aria-expanded','false');
   atualizarEstiloDaMiniatura();
   if(aplicar)estadoDaFoto.textContent=recorteSalvo.enabled?'Enquadramento atualizado. Confirme o cadastro para salvar.':'A foto inteira será exibida. Confirme o cadastro para salvar.';
  };
  botaoDeRecorte.addEventListener('click',()=>editorDeRecorte.hidden?abrirEditorDeRecorte():fecharEditorDeRecorte(false));
  consultar_elemento('#cancel-photo-crop',form).addEventListener('click',()=>fecharEditorDeRecorte(false));
  consultar_elemento('#apply-photo-crop',form).addEventListener('click',()=>fecharEditorDeRecorte(true));
  consultar_elemento('#reset-photo-crop',form).addEventListener('click',()=>{recorteTemporario={x:50,y:50,zoom:1,enabled:false};redesenharRecorte();});
  posicaoX.addEventListener('input',()=>{recorteTemporario.x=Number(posicaoX.value);recorteTemporario.enabled=true;redesenharRecorte();});
  posicaoY.addEventListener('input',()=>{recorteTemporario.y=Number(posicaoY.value);recorteTemporario.enabled=true;redesenharRecorte();});
  zoomDaFoto.addEventListener('input',()=>{recorteTemporario.zoom=Number(zoomDaFoto.value);recorteTemporario.enabled=true;redesenharRecorte();});
  imagemDeRecorte.addEventListener('load',redesenharRecorte);
  const observadorDoRecorte=new ResizeObserver(redesenharRecorte);
  observadorDoRecorte.observe(quadroDeRecorte);
  dialog.addEventListener('close',()=>observadorDoRecorte.disconnect(),{once:true});
  let arraste=null;
  quadroDeRecorte.addEventListener('pointerdown',evento=>{
   if(editorDeRecorte.hidden||!imagemDeRecorte.naturalWidth)return;
   recorteTemporario.enabled=true;redesenharRecorte();
   arraste={x:evento.clientX,y:evento.clientY,focusX:recorteTemporario.x,focusY:recorteTemporario.y,overflowX:Math.max(0,imagemDeRecorte.width-quadroDeRecorte.clientWidth),overflowY:Math.max(0,imagemDeRecorte.height-quadroDeRecorte.clientHeight)};
   quadroDeRecorte.setPointerCapture(evento.pointerId);
  });
  quadroDeRecorte.addEventListener('pointermove',evento=>{
   if(!arraste)return;
   if(arraste.overflowX)recorteTemporario.x=Math.max(0,Math.min(100,arraste.focusX-(evento.clientX-arraste.x)/arraste.overflowX*100));
   if(arraste.overflowY)recorteTemporario.y=Math.max(0,Math.min(100,arraste.focusY-(evento.clientY-arraste.y)/arraste.overflowY*100));
   redesenharRecorte();
  });
  quadroDeRecorte.addEventListener('pointerup',()=>{arraste=null;});
  quadroDeRecorte.addEventListener('pointercancel',()=>{arraste=null;});
  atualizarEstiloDaMiniatura();
  const atualizarModo = () => {
   const individual = form.elements.mode.value === 'individual';
   consultar_elemento('#serials-group',form).hidden = !individual; consultar_elemento('#condition-group',form).hidden = !individual;
   form.elements.quantity.max = individual ? 100 : 1000000;
   if(individual) form.elements.unit.value='un';
   form.elements.unit.disabled = individual;
  };
  form.elements.mode?.addEventListener('change',atualizarModo);
  const anexarFotos = tratar_falha_assincrona(async evento=>{
   const seletorDeArquivo=evento.target;
   const arquivos=Array.from(seletorDeArquivo.files); if(!arquivos.length || emProcessamento) return;
   emProcessamento=true; desativarCamposDeFoto(true); next.disabled=true;
   if(botaoDeAnalise) botaoDeAnalise.disabled=true;
   estadoDaFoto.textContent='Anexando foto…';
   try {
    const falhas=[];
    for (const arquivo of arquivos) {
     try {
      estadoDaFoto.textContent='Preparando foto no celular…';
      const data_url=await preparar_imagem(arquivo);
      estadoDaFoto.textContent='Enviando foto…';
      const resultado=await chamar_api('/photos',{method:'POST',data:{data_url}});
      fotosAnexadas.push(resultado.id);
      idDaFoto ||= resultado.id;
      if(!idDaCapa&&fotosAnexadas.length===1)atualizarImagemPrincipal(resultado.id);
      const thumb=document.createElement('img');
      thumb.src=urlDaFoto(resultado.id);
      thumb.alt='Foto anexada '+fotosAnexadas.length;
      consultar_elemento('#added-photos',form).append(thumb);
     } catch(erro) { falhas.push(arquivo.name+' · '+erro.message); }
    }
    estadoDaFoto.textContent=fotosAnexadas.length+' foto(s) anexada(s). '+falhas.join(' ');
   } catch(erro) { estadoDaFoto.textContent=erro.message; }
   finally {seletorDeArquivo.value='';emProcessamento=false; desativarCamposDeFoto(false); next.disabled=false; if(botaoDeAnalise) botaoDeAnalise.disabled=!idDaFoto;}
  });
  seletoresDeFoto.forEach(seletor=>seletor.addEventListener('change',anexarFotos));
  botaoDeAnalise?.addEventListener('click',tratar_falha_assincrona(async()=>{
   if(!idDaFoto||emProcessamento)return;
   const avisoDaAnalise=consultar_elemento('#ai-resultado',form);
   botaoDeAnalise.disabled=true; next.disabled=true; desativarCamposDeFoto(true); emProcessamento=true;
   botaoDeAnalise.innerHTML='<span class="ai-spinner" aria-hidden="true"></span> Analisando…';
   botaoDeAnalise.setAttribute('aria-busy','true');
   avisoDaAnalise.hidden=false; avisoDaAnalise.className='notice ai-progress'; avisoDaAnalise.setAttribute('role','status');
   avisoDaAnalise.innerHTML='<span class="ai-spinner" aria-hidden="true"></span><span><strong>Solicitação iniciada.</strong> Preparando a análise…</span>';
   avisoDaAnalise.scrollIntoView({behavior:'smooth',block:'nearest'});
   try {
    await new Promise(resolver=>requestAnimationFrame(()=>resolver()));
    let resultadoDaAnalise=await chamar_api('/photos/'+idDaFoto+'/analyze',{method:'POST',data:{}});
    const limiteDeEspera=Date.now()+120000;
    let falhasDeConsulta=0;
    while(resultadoDaAnalise.status==='processing'&&Date.now()<limiteDeEspera){
     const segundos=resultadoDaAnalise.elapsed_seconds||0;
     avisoDaAnalise.innerHTML=`<span class="ai-spinner" aria-hidden="true"></span><span><strong>Analisando a foto…</strong> A solicitação foi recebida pelo servidor.${segundos?` (${segundos}s)`:''} Você pode continuar nesta janela.</span>`;
     await new Promise(resolver=>setTimeout(resolver,1200));
     try {
      resultadoDaAnalise=await chamar_api('/photos/'+idDaFoto+'/analysis');
      falhasDeConsulta=0;
     } catch(erro) {
      falhasDeConsulta++;
      if(falhasDeConsulta>=3)throw new Error('A análise continua no servidor, mas a conexão caiu. Você pode tocar novamente para consultar o mesmo pedido.');
      avisoDaAnalise.innerHTML='<span class="ai-spinner" aria-hidden="true"></span><span><strong>Reconectando…</strong> O servidor ainda está processando sua foto.</span>';
     }
    }
    if(resultadoDaAnalise.status==='processing')throw new Error('A análise ainda está em andamento. Aguarde um pouco e tente consultar novamente.');
    if(resultadoDaAnalise.status==='failed')throw new Error(resultadoDaAnalise.error||'A análise não foi concluída. Tente novamente.');
    const sugestao=resultadoDaAnalise.draft;
    for(const campo of ['name','category','manufacturer','model','specifications']){
     if(sugestao[campo]&&!form.elements[campo].value)form.elements[campo].value=sugestao[campo];
    }
    if(!item&&sugestao.serial&&!form.elements.serials.value&&form.elements.quantity.valueAsNumber<=1){form.elements.serials.value=sugestao.serial;form.elements.mode.value='individual';atualizarModo();form.elements.quantity.value=1;}
    consultar_elemento('#technical-fields',form).open=true;
    let avisoDeDuplicidade='';
    if(sugestao.model||sugestao.name){
     avisoDaAnalise.innerHTML='<span class="ai-spinner" aria-hidden="true"></span><span><strong>Sugestão recebida.</strong> Conferindo se já existe um cadastro parecido…</span>';
     try {
      const possiveisDuplicados=await chamar_api('/items?q='+encodeURIComponent(sugestao.model||sugestao.name));
      if(possiveisDuplicados.items.length)avisoDeDuplicidade=`<br>Possíveis cadastros existentes: ${possiveisDuplicados.items.slice(0,3).map(itemSemelhante=>escapar_html(itemSemelhante.name)+' ('+escapar_html(itemSemelhante.sku)+')').join(', ')}. Se o item já existir, registre uma entrada nele.`;
     } catch { avisoDeDuplicidade='<br>Não foi possível consultar cadastros semelhantes agora.'; }
    }
    avisoDaAnalise.className='notice ai-success'; avisoDaAnalise.setAttribute('role','status');
    avisoDaAnalise.innerHTML=`<strong>Sugestão recebida.</strong> Revise os campos preenchidos antes de continuar. ${sugestao.evidence.map(escapar_html).join(' · ')} ${sugestao.needs_label?'Uma foto mais próxima da etiqueta pode ajudar.':''}${avisoDeDuplicidade}`;
   } catch(erro) {
    avisoDaAnalise.className='notice ai-error'; avisoDaAnalise.setAttribute('role','alert');
    avisoDaAnalise.innerHTML=`<strong>Não foi possível obter a sugestão.</strong> ${escapar_html(erro.message)} Você pode tentar novamente.`;
   }
   finally {emProcessamento=false;botaoDeAnalise.disabled=!idDaFoto;next.disabled=false;desativarCamposDeFoto(false);botaoDeAnalise.textContent='Sugerir dados com IA';botaoDeAnalise.removeAttribute('aria-busy');}
  }));
  if(iniciarPelaFoto)campoDeFoto.click();
  if(abrirAjusteDeFoto&&idDaCapa)botaoDeRecorte.click();
 }
 form.addEventListener('submit',evento=>{
  evento.preventDefault();
  if(emProcessamento || next.disabled) return;
  if(etapa==='identity'){avancarParaEstoque();return;}
  validarMeta();
  const campoInvalido=form.querySelector('input:invalid,select:invalid,textarea:invalid');
  if(campoInvalido){
   mostrarEtapa(campoInvalido.closest('[data-form-panel]').dataset.formPanel);
   if(campoInvalido.closest('details')) campoInvalido.closest('details').open=true;
   campoInvalido.reportValidity();return;
  }
  enviar_formulario(form,async data=>{
   const dadosEnviados=Object.fromEntries(['name','category','manufacturer','model','specifications'].map(field=>[field,data.get(field)]));
   if(fotosAnexadas.length) {
    if(!estado.recursos.gallery && (fotosAnexadas.length>1 || item?.photo_id))
     throw new Error('Reinicie o inventário pelo INICIAR.cmd e atualize a página para salvar várias fotos.');
    dadosEnviados.photo_ids=fotosAnexadas;
    if(!item?.photo_id) dadosEnviados.photo_id=fotosAnexadas[0];
   }
   dadosEnviados.photo_crop_x=recorteSalvo.x;dadosEnviados.photo_crop_y=recorteSalvo.y;dadosEnviados.photo_zoom=recorteSalvo.zoom;dadosEnviados.photo_crop_enabled=recorteSalvo.enabled;
   dadosEnviados.unit=form.elements.unit.value;
   dadosEnviados.minimum=Number(data.get('minimum'));dadosEnviados.target=Number(data.get('target'));
   if(!item){
    dadosEnviados.mode=data.get('mode');dadosEnviados.sku=data.get('sku');dadosEnviados.quantity=Number(data.get('quantity'));dadosEnviados.location_id=Number(data.get('location_id'))||null;
    if(dadosEnviados.mode==='individual'){
     const serials=data.get('serials').split(/\r?\n/).map(line=>line.trim()).filter(Boolean);
     if(serials.length&&serials.length!==dadosEnviados.quantity)throw new Error('Informe uma série por unidade ou deixe o campo vazio.');
     dadosEnviados.assets=Array.from({length:dadosEnviados.quantity},(_,i)=>({serial:serials[i]||'',condition:data.get('condition')}));
    }
   }
   const resultado=await chamar_api('/items'+(item?'/'+item.id:''),{method:item?'PATCH':'POST',data:dadosEnviados,key:obter_chave_do_formulario(form)});
   fechar_modal();mostrar_aviso(resultado.message);await atualizar_dados();await renderizar_tela();await abrir_detalhe_do_item(item?.id||resultado.id);
  });
 });
}
async function preparar_imagem(arquivo) {
 if (arquivo.size>25*1024*1024 || (arquivo.type && !arquivo.type.startsWith('image/')))
  throw new Error('Escolha uma foto de até 25 MB.');
 let imagemDecodificada;
 let enderecoTemporario;
 try {
  if (typeof createImageBitmap === 'function') imagemDecodificada = await createImageBitmap(arquivo).catch(()=>null);
  if (!imagemDecodificada) {
   enderecoTemporario = URL.createObjectURL(arquivo);
   imagemDecodificada = await new Promise((resolver,rejeitar)=>{
    const imagem = new Image();
    imagem.onload = ()=>resolver(imagem);
    imagem.onerror = ()=>rejeitar(new Error('Este navegador não consegue abrir a foto. Use JPEG, PNG ou WebP.'));
    imagem.src = enderecoTemporario;
   });
  }
  if (imagemDecodificada.width*imagemDecodificada.height>50_000_000) throw new Error('Imagem muito grande. Use uma resolução menor.');
  // Reduz a resolução máxima para limitar o tamanho enviado ao servidor.
  const escala = Math.min(1,1800/Math.max(imagemDecodificada.width,imagemDecodificada.height));
  const telaDeDesenho = document.createElement('canvas');
  telaDeDesenho.width = Math.max(1,Math.round(imagemDecodificada.width*escala));
  telaDeDesenho.height = Math.max(1,Math.round(imagemDecodificada.height*escala));
  const contexto = telaDeDesenho.getContext('2d');
  contexto.fillStyle = '#fff';
  contexto.fillRect(0,0,telaDeDesenho.width,telaDeDesenho.height);
  contexto.drawImage(imagemDecodificada,0,0,telaDeDesenho.width,telaDeDesenho.height);
  const blobDaImagem=await new Promise((resolver,rejeitar)=>telaDeDesenho.toBlob(blob=>blob?resolver(blob):rejeitar(new Error('Não foi possível preparar a foto.')), 'image/jpeg',.84));
  return await new Promise((resolver,rejeitar)=>{
   const leitor=new FileReader();
   leitor.onload=()=>resolver(leitor.result);
   leitor.onerror=()=>rejeitar(new Error('Não foi possível ler a foto preparada.'));
   leitor.readAsDataURL(blobDaImagem);
  });
 } finally {
  imagemDecodificada?.close?.();
  if (enderecoTemporario) URL.revokeObjectURL(enderecoTemporario);
 }
}

function montar_html_do_formulario_de_movimentacao(item, detalhes, tiposDeMovimentacao, idDoPatrimonio) {
 const opcoesDePatrimonio = detalhes.assets
  .filter(patrimonio => patrimonio.state !== 'retired')
  .map(patrimonio => `
   <option value="${patrimonio.id}" ${patrimonio.id === idDoPatrimonio ? 'selected' : ''}>
    ${escapar_html(patrimonio.tag)} · ${escapar_html(patrimonio.serial || 'Sem série')} · ${escapar_html(nomes_dos_estados[patrimonio.state])}
   </option>`)
  .join('');
 const opcoesDeEmprestimo = detalhes.loans
  .map(emprestimo => `
   <option value="${emprestimo.id}">
    ${escapar_html(emprestimo.assignee)} · ${emprestimo.quantity - emprestimo.returned} pendente(s)
   </option>`)
  .join('');

 return `
  <p class="small muted">${escapar_html(item.name)} · ${escapar_html(item.sku)} · ${item.available} ${escapar_html(item.unit)} disponíveis</p>
  <form id="move-form">
   <div class="form-grid">
    <label class="span-2">
     Movimentação
     <select name="kind">
      ${tiposDeMovimentacao.map(tipo => `<option value="${tipo}">${escapar_html(nomes_das_movimentacoes[tipo])}</option>`).join('')}
     </select>
    </label>
    <label class="span-2" data-field="asset_id">
     Equipamento
     <select name="asset_id">
      <option value="">Selecione o patrimônio</option>
      ${opcoesDePatrimonio}
     </select>
    </label>
    <label data-field="quantity">
     Quantidade
     <input name="quantity" type="number" min="1" max="1000000" value="1" step="1">
    </label>
    <label data-field="source_id">Local de origem<select name="source_id"></select></label>
    <label data-field="destination_id">Local de destino<select name="destination_id"></select></label>
    <label class="span-2" data-field="loan_id">
     Empréstimo a devolver
     <select name="loan_id">
      <option value="">Selecione o empréstimo</option>
      ${opcoesDeEmprestimo}
     </select>
    </label>
    <label class="span-2" data-field="assignee">
     Quem vai receber / responsável
     <input name="assignee" maxlength="160" placeholder="Nome do colaborador e setor">
    </label>
    <label data-field="due_date">Devolver até (opcional)<input name="due_date" type="date"></label>
    <label data-field="serial">Número de série (se houver)<input name="serial" maxlength="160"></label>
    <label data-field="tag">Patrimônio<input name="tag" maxlength="80" placeholder="Gerado automaticamente se vazio"></label>
    <label data-field="condition">
     Condição
     <select name="condition">
      <option>Não testado</option>
      <option>Testado e funcionando</option>
      <option>Novo, lacrado</option>
     </select>
    </label>
    <label class="span-2">
     <span id="reason-label">Motivo</span>
     <textarea name="reason" required minlength="3" maxlength="1000" placeholder="Ex.: Equipamento entregue ao setor financeiro"></textarea>
    </label>
    <label class="span-2">
     Número do chamado (opcional)
     <input name="ticket_id" type="number" min="1" max="2147483647" step="1" placeholder="Referência ao chamado no Casa Nova">
    </label>
   </div>
   <p class="flow-note" id="move-note"></p>
   <p class="error" role="alert"></p>
   <div class="form-actions">
    <button type="button" class="button close-modal">Cancelar</button>
    <button type="submit" class="button primary">Confirmar movimentação</button>
   </div>
  </form>`;
}

async function abrir_formulario_de_movimentacao(idDoItem, idDoPatrimonio = null, tipoInicial = null) {
 await garantir_localizacoes();
 const detalhes = await chamar_api('/items/' + idDoItem);
 const item = detalhes.item;
 const controleIndividual = item.mode === 'individual';
 const tiposDeMovimentacao = controleIndividual
  ? ['in', 'loan', 'return', 'transfer', 'maintenance', 'restore', 'retire']
  : ['in', 'out', 'loan', 'return', 'transfer', ...(tem_permissao('admin') ? ['adjust_in', 'adjust_out'] : [])];
 abrir_modal('Movimentar estoque', montar_html_do_formulario_de_movimentacao(item, detalhes, tiposDeMovimentacao, idDoPatrimonio));
 const formulario = consultar_elemento('#move-form');
 if (tipoInicial) {
  formulario.elements.kind.value = tipoInicial;
 } else if (idDoPatrimonio) {
  const situacaoDoPatrimonio = detalhes.assets.find(patrimonio => patrimonio.id === idDoPatrimonio)?.state;
  formulario.elements.kind.value = situacaoDoPatrimonio === 'in_use'
   ? 'return'
   : situacaoDoPatrimonio === 'maintenance' ? 'restore' : 'loan';
 }
 const sincronizarLocalizacoesDaMovimentacao = () => {
  const {
   kind: tipo,
   source_id: campoDeOrigem,
   destination_id: campoDeDestino,
   asset_id: campoDePatrimonio
  } = formulario.elements;
  if (!campoDeOrigem.disabled) {
   const locaisComSaldo = estado.localizacoes.filter(localizacao =>
    (tipo.value !== 'loan' || localizacao.usable) &&
    detalhes.balances.some(saldo => saldo.location_id === localizacao.id && saldo.quantity > 0));
   campoDeOrigem.innerHTML = opcoes_de_localizacao(campoDeOrigem.value, locaisComSaldo, true);
  }
  if (campoDeDestino.disabled) return;
  const idDaOrigem = controleIndividual
   ? detalhes.assets.find(patrimonio => patrimonio.id === Number(campoDePatrimonio.value))?.location_id
   : Number(campoDeOrigem.value);
  const locaisDeDestino = tipo.value === 'transfer'
   ? estado.localizacoes.filter(localizacao => localizacao.id !== idDaOrigem)
   : estado.localizacoes;
  campoDeDestino.innerHTML = opcoes_de_localizacao(campoDeDestino.value, locaisDeDestino, tipo.value !== 'maintenance');
 };
 const atualizarCamposDoFormulario = () => {
  const tipo = formulario.elements.kind.value;
  const camposVisiveis = {
   asset_id: controleIndividual && tipo !== 'in',
   quantity: !controleIndividual,
   source_id: !controleIndividual && ['out', 'loan', 'transfer', 'adjust_out'].includes(tipo),
   destination_id: ['in', 'return', 'transfer', 'maintenance', 'restore', 'adjust_in'].includes(tipo),
   loan_id: !controleIndividual && tipo === 'return',
   assignee: ['loan', 'out'].includes(tipo),
   due_date: tipo === 'loan',
   serial: controleIndividual && tipo === 'in',
   tag: controleIndividual && tipo === 'in',
   condition: controleIndividual && tipo === 'in'
  };
  consultar_elementos('[data-field]', formulario).forEach(rotuloDoCampo => {
   const nomeDoCampo = rotuloDoCampo.dataset.field;
   rotuloDoCampo.hidden = !camposVisiveis[nomeDoCampo];
   formulario.elements[nomeDoCampo].disabled = !camposVisiveis[nomeDoCampo];
   formulario.elements[nomeDoCampo].required = Boolean(
    camposVisiveis[nomeDoCampo] && !['serial', 'tag', 'condition', 'due_date'].includes(nomeDoCampo)
   );
  });
  const ehEntrada = tipo === 'in';
  formulario.elements.reason.required = !ehEntrada;
  formulario.elements.reason.minLength = ehEntrada ? 0 : 3;
  formulario.elements.reason.placeholder = ehEntrada ? 'Observação sobre a entrada' : 'Descreva a movimentação';
  consultar_elemento('#reason-label').textContent = ehEntrada ? 'Observação (opcional)' : 'Motivo';
  formulario.querySelector('[type="submit"]').textContent = ehEntrada ? 'Adicionar ao estoque' : 'Confirmar movimentação';
  consultar_elemento('#move-note').textContent = ehEntrada ? ''
   : tipo === 'retire' ? 'A baixa é definitiva. O equipamento ficará no histórico e sairá do estoque ativo.'
   : tipo === 'out' && !controleIndividual ? 'A retirada baixa o saldo sem criar um empréstimo. Para acompanhar devoluções, use Empréstimo.'
   : tipo.startsWith('adjust') ? 'O ajuste corrige uma diferença de contagem. Informe o motivo; o histórico anterior será preservado.'
   : 'A movimentação será registrada com seu nome, data e motivo.';
  sincronizarLocalizacoesDaMovimentacao();
 };
 formulario.elements.kind.addEventListener('change', atualizarCamposDoFormulario);
 formulario.elements.source_id.addEventListener('change', sincronizarLocalizacoesDaMovimentacao);
 formulario.elements.asset_id.addEventListener('change', sincronizarLocalizacoesDaMovimentacao);
 atualizarCamposDoFormulario();
 formulario.addEventListener('submit', evento => {
  evento.preventDefault();
  enviar_formulario(formulario, async dadosDoFormulario => {
   const dadosEnviados = Object.fromEntries(dadosDoFormulario);
   for (const nomeDoCampo of ['quantity', 'source_id', 'destination_id', 'loan_id', 'asset_id', 'ticket_id']) {
    if (nomeDoCampo in dadosEnviados) {
     dadosEnviados[nomeDoCampo] = dadosEnviados[nomeDoCampo] ? Number(dadosEnviados[nomeDoCampo]) : null;
    }
   }
   const resultado = await chamar_api('/items/' + idDoItem + '/movements', {
    method: 'POST', data: dadosEnviados, key: obter_chave_do_formulario(formulario)
   });
   fechar_modal();
   mostrar_aviso(resultado.message);
   await atualizar_dados();
   await renderizar_tela();
   await abrir_detalhe_do_item(idDoItem, idDoPatrimonio);
  });
 });
}
async function abrir_formulario_de_localizacao() {
 await garantir_localizacoes();
 const opcoesDeLocalizacaoPai = estado.localizacoes
  .map(localizacao => `<option value="${localizacao.id}">${escapar_html(localizacao.path)}</option>`)
  .join('');
 abrir_modal('Nova localização', `
  <form id="location-form">
   <div class="form-grid">
    <label class="span-2">
     Nome da localização
     <input name="name" maxlength="100" required placeholder="Ex.: Prateleira 2">
    </label>
    <label class="span-2">
     Dentro de
     <select name="parent_id">
      <option value="">Localização principal</option>
      ${opcoesDeLocalizacaoPai}
     </select>
    </label>
    <label class="check-label span-2">
     <input type="checkbox" name="usable" checked>
     Os materiais guardados aqui podem ser usados. Desmarque para locais de quarentena ou manutenção.
    </label>
   </div>
   <p class="error" role="alert"></p>
   <div class="form-actions">
    <button class="button close-modal" type="button">Cancelar</button>
    <button class="button primary" type="submit">Criar localização</button>
   </div>
  </form>`);

 const form = consultar_elemento('#location-form');
 form.addEventListener('submit', evento => {
  evento.preventDefault();
  enviar_formulario(form, async dadosDoFormulario => {
   const resultado = await chamar_api('/locations', {
    method: 'POST',
    data: {
     name: dadosDoFormulario.get('name'),
     parent_id: Number(dadosDoFormulario.get('parent_id')) || null,
     usable: dadosDoFormulario.has('usable')
    },
    key: obter_chave_do_formulario(form)
   });
   fechar_modal();
   mostrar_aviso(resultado.message);
   await atualizar_dados();
   await renderizar_tela();
  });
 });
}

function abrir_formulario_de_usuario() {
 abrir_modal('Novo usuário', `
  <form id="user-form">
   <div class="form-grid">
    <label class="span-2">Nome<input name="name" required maxlength="120"></label>
    <label>Usuário<input name="username" required minlength="3" maxlength="80" autocomplete="off"></label>
    <label>
     Perfil
     <select name="role">
      <option value="viewer">Consulta</option>
      <option value="operator">Operador de TI</option>
      <option value="admin">Administrador</option>
     </select>
    </label>
    <label class="span-2">
     Senha inicial
     <input name="password" type="password" required minlength="12" maxlength="200" autocomplete="new-password">
     <small>Use pelo menos 12 caracteres.</small>
    </label>
   </div>
   <p class="error" role="alert"></p>
   <div class="form-actions">
    <button type="button" class="button close-modal">Cancelar</button>
    <button type="submit" class="button primary">Criar usuário</button>
   </div>
  </form>`);

 const form = consultar_elemento('#user-form');
 form.addEventListener('submit', evento => {
  evento.preventDefault();
  enviar_formulario(form, async dadosDoFormulario => {
   const resultado = await chamar_api('/users', {
    method: 'POST',
    data: Object.fromEntries(dadosDoFormulario),
    key: obter_chave_do_formulario(form)
   });
   fechar_modal();
   mostrar_aviso(resultado.message);
   await renderizar_tela();
  });
 });
}
async function abrir_etiquetas(idDoItem) {
 const detalhes = await chamar_api('/items/' + idDoItem);
 const item = detalhes.item;
 const patrimonios = item.mode === 'individual'
  ? detalhes.assets.filter(patrimonio => patrimonio.state !== 'retired')
  : [];
 const etiquetas = patrimonios.length ? patrimonios : [null];
 abrir_modal('Etiquetas de identificação', `<div class="notice no-print">Cole a etiqueta no equipamento ou na caixa de materiais. O QR Code abre o item no inventário e exige acesso autorizado.</div><div class="label-grid">${etiquetas.map(patrimonio => `<div class="qr-label"><img src="${escapar_html(montar_url_da_api('/items/' + idDoItem + '/qr' + (patrimonio ? '?asset_id=' + patrimonio.id : '')))}" alt="QR Code de ${escapar_html(patrimonio?.tag || item.sku)}"><strong>${escapar_html(item.name)}</strong><strong class="tag-code">${escapar_html(patrimonio?.tag || item.sku)}</strong><small>${escapar_html(patrimonio?.serial || 'Inventário de TI · Casa Nova')}</small></div>`).join('')}</div><div class="form-actions no-print"><button class="button close-modal">Fechar</button><button class="button primary" data-action="print-labels">${criar_icone_svg('print')}Imprimir etiquetas</button></div>`, true);
}
function parar_camera() {
 if (temporizador_da_camera) clearTimeout(temporizador_da_camera);
 temporizador_da_camera = null;
 if (fluxo_da_camera) fluxo_da_camera.getTracks().forEach(trilha => trilha.stop());
 fluxo_da_camera = null;
}
function abrir_busca_por_codigo() {
 abrir_modal('Localizar por código',`<p class="small muted">Digite ou leia o patrimônio, o número de série ou o código do item. Você também pode abrir o QR Code pela câmera do celular.</p><form id="lookup-form"><label>Código ou número de série<input name="code" required maxlength="180" autofocus placeholder="Ex.: TI-…"></label><p class="error" role="alert"></p><div class="form-actions"><button class="button" id="scan-camera" type="button">${criar_icone_svg('camera')}Usar câmera</button><button class="button primary" type="submit">Localizar item</button></div></form><video id="scan-video" class="scanner" playsinline hidden></video><p id="scan-note" class="small muted"></p>`);
 const formulario = consultar_elemento('#lookup-form');
 formulario.addEventListener('submit', evento => {
  evento.preventDefault();
  enviar_formulario(formulario, async dadosDoFormulario => {
   const codigo = dadosDoFormulario.get('code');
   const resultado = await chamar_api('/lookup?code=' + encodeURIComponent(codigo));
   parar_camera();
   await abrir_detalhe_do_item(resultado.item_id, resultado.asset_id);
  });
 });
 consultar_elemento('#scan-camera').addEventListener('click', tratar_falha_assincrona(async () => {
  if (!('BarcodeDetector' in window)) {
   consultar_elemento('#scan-note').textContent = 'Este navegador não oferece leitura de códigos pela câmera. Use a câmera do celular para abrir o QR Code ou digite o código acima.';
   return;
  }

  parar_camera();
  const leitorDeCodigo = new BarcodeDetector({formats: ['qr_code', 'code_128', 'ean_13']});
  fluxo_da_camera = await navigator.mediaDevices.getUserMedia({video: {facingMode: 'environment'}});
  const videoDeLeitura = consultar_elemento('#scan-video');
  videoDeLeitura.srcObject = fluxo_da_camera;
  videoDeLeitura.hidden = false;
  await videoDeLeitura.play();

  const verificarLeitura = async () => {
   if (!fluxo_da_camera || !consultar_elemento('#modal').open) return;
   try {
    const codigosLidos = await leitorDeCodigo.detect(videoDeLeitura);
    if (codigosLidos.length) {
     const codigoLido = codigosLidos[0].rawValue;
     let idDoItem = null;
     let idDoPatrimonio = null;
     try {
      const enderecoDoCodigo = new URL(codigoLido);
      if (enderecoDoCodigo.origin === location.origin) {
       idDoItem = Number(enderecoDoCodigo.searchParams.get('item'));
       idDoPatrimonio = Number(enderecoDoCodigo.searchParams.get('asset'));
      }
     } catch (_) {}
     parar_camera();
     if (idDoItem > 0) {
      await abrir_detalhe_do_item(idDoItem, idDoPatrimonio || null);
     } else {
      formulario.elements.code.value = codigoLido;
      formulario.requestSubmit();
     }
     return;
    }
   } catch (erro) {
    consultar_elemento('#scan-note').textContent = 'Não foi possível ler o código. Ajuste a luz ou digite o patrimônio.';
   }
   temporizador_da_camera = setTimeout(verificarLeitura, 350);
  };
  verificarLeitura();
 }));
}

document.addEventListener('click', tratar_falha_assincrona(async evento => {
 if (evento.target.closest('#menu-shade')) {
  consultar_elemento('.sidebar').classList.remove('open');
  sincronizar_menu();
  consultar_elemento('#menu-toggle').focus();
  return;
 }

 const botaoFechar = evento.target.closest('.close-modal');
 if (botaoFechar) { fechar_modal(); return; }

 const abaPrestadores = evento.target.closest('[data-provider-tab]');
 if (abaPrestadores) {
  estado.abaPrestadores = abaPrestadores.dataset.providerTab;
  await renderizar_tela();
  return;
 }

 const botaoDeNavegacao = evento.target.closest('button[data-view]');
 if (botaoDeNavegacao) {
  await navegar_para(botaoDeNavegacao.dataset.view, botaoDeNavegacao.dataset.mode || 'history');
  return;
 }

 const seletorDeMovimentacao = evento.target.closest('[data-movement-view]');
 if (seletorDeMovimentacao) {
  estado.telaMovimentacoes = seletorDeMovimentacao.dataset.movementView;
  await renderizar_tela();
  consultar_elemento('[data-movement-view="' + estado.telaMovimentacoes + '"]').focus();
  return;
 }

 const abaDaFicha = evento.target.closest('[data-detail-tab]');
 if (abaDaFicha) {
  consultar_elementos('[data-detail-tab]').forEach(aba => aba.setAttribute('aria-pressed', String(aba === abaDaFicha)));
  consultar_elementos('[data-detail-panel]').forEach(painel => {
   painel.hidden = painel.dataset.detailPanel !== abaDaFicha.dataset.detailTab;
  });
  return;
 }

 const botaoDeAcao = evento.target.closest('[data-action]');
 if (botaoDeAcao) {
  const idDoRegistro = Number(botaoDeAcao.dataset.id);
  switch (botaoDeAcao.dataset.action) {
   case 'focus-mode':
    estado.modoFoco = !estado.modoFoco;
    await renderizar_tela();
    consultar_elemento('#focus-toggle').focus();
    break;
   case 'logout':
    await encerrar_sessao();
    break;
   case 'photo-help':
    abrir_modal('Cadastro por foto', `<p>${estado.recursos.vision?'Anexe uma foto do equipamento ou da etiqueta para receber sugestões de identificação com inteligência artificial. Revise as sugestões antes de salvar.':'Anexe uma foto do equipamento ou da etiqueta como referência. O cadastro manual continua disponível sem a identificação por IA.'}</p><p class="small muted">A foto não confirma quantidade, condição ou especificações que não estejam visíveis. Todas as informações devem ser revisadas antes do cadastro.</p><div class="form-actions"><button class="button" type="button" data-action="new-item">Cadastrar manualmente</button><button class="button primary close-modal" type="button">Entendi</button></div>`);
    break;
   case 'new-item': await abrir_formulario_de_item(); break;
   case 'new-photo': await abrir_formulario_de_item(null, true); break;
   case 'lookup': abrir_busca_por_codigo(); break;
   case 'detail': await abrir_detalhe_do_item(idDoRegistro, Number(botaoDeAcao.dataset.asset) || null); break;
   case 'edit-item': await abrir_formulario_de_item(idDoRegistro); break;
   case 'edit-crop': await abrir_formulario_de_item(idDoRegistro,false,true); break;
   case 'delete-item': {
    const nomeDoItem = consultar_elemento('#modal-title').textContent;
    if (!window.confirm(`Excluir “${nomeDoItem}” permanentemente? O estoque, patrimônio, movimentações e fotos deste item também serão excluídos.`)) break;
    botaoDeAcao.disabled = true;
    const resultado = await chamar_api('/items/' + idDoRegistro, {method: 'DELETE', data: {}});
    fechar_modal();
    mostrar_aviso(resultado.message);
    await atualizar_dados();
    await renderizar_tela();
    break;
   }
   case 'move': await abrir_formulario_de_movimentacao(idDoRegistro, Number(botaoDeAcao.dataset.asset) || null); break;
   case 'restock': await abrir_formulario_de_movimentacao(idDoRegistro, null, 'in'); break;
   case 'all-items': await navegar_para('inventory'); break;
   case 'new-location': await abrir_formulario_de_localizacao(); break;
   case 'new-provider': abrir_formulario_de_prestador(); break;
   case 'edit-provider': {
    const prestadores = (await chamar_api('/providers')).providers;
    const prestador = prestadores.find(p => p.id === idDoRegistro);
    if (prestador) abrir_formulario_de_prestador(prestador);
    break;
   }
   case 'new-user': abrir_formulario_de_usuario(); break;
   case 'filters': {
    const painelDeFiltros = consultar_elemento('#catalog-filters');
    painelDeFiltros.hidden = !painelDeFiltros.hidden;
    botaoDeAcao.setAttribute('aria-expanded', String(!painelDeFiltros.hidden));
    break;
   }
   case 'ack': {
    botaoDeAcao.disabled = true;
    try {
     const resultado = await chamar_api('/alerts/' + idDoRegistro + '/acknowledge', {method: 'POST', data: {}});
     mostrar_aviso(resultado.message);
     await atualizar_dados();
     await renderizar_tela();
    } finally {
     botaoDeAcao.disabled = false;
    }
    break;
   }
   case 'toggle-user': {
    const resultado = await chamar_api('/users/' + idDoRegistro, {
     method: 'PATCH', data: {active: botaoDeAcao.dataset.active === '1'}
    });
    mostrar_aviso(resultado.message);
    await renderizar_tela();
    break;
   }
   case 'toggle-category': {
    const resultado = await chamar_api('/categories/' + idDoRegistro, {method:'PATCH', data:{active:botaoDeAcao.dataset.active === '1'}});
    mostrar_aviso(resultado.message); await atualizar_dados(); await renderizar_tela();
    break;
   }
   case 'rename-category': {
    const categoria = (await chamar_api('/categories')).categories.find(c => c.id === idDoRegistro);
    const nome = window.prompt('Novo nome para a categoria:', categoria?.name || '');
    if (nome === null) break;
    const resultado = await chamar_api('/categories/' + idDoRegistro, {method:'PATCH', data:{name:nome}});
    mostrar_aviso(resultado.message); await atualizar_dados(); await renderizar_tela();
    break;
   }
   case 'labels': await abrir_etiquetas(idDoRegistro); break;
   case 'print-labels':
    await Promise.all(consultar_elementos('.qr-label img').map(imagem => imagem.decode().catch(() => {})));
    window.print();
    break;
   case 'prev-page': estado.pagina--; await renderizar_apenas_itens(); break;
   case 'next-page': estado.pagina++; await renderizar_apenas_itens(); break;
  }
  return;
 }

 const linhaDoItem = evento.target.closest('[data-item]');
 if (linhaDoItem) await abrir_detalhe_do_item(Number(linhaDoItem.dataset.item));
}));

document.addEventListener('submit', tratar_falha_assincrona(async evento => {
 const formPrestador = evento.target.closest('#provider-form');
 if (formPrestador) {
  evento.preventDefault();
  const valores = new FormData(formPrestador);
  const dados = {name: valores.get('name'), service_type: valores.get('service_type'), contact: valores.get('contact'), usual_price: valores.get('usual_price'), rating: valores.get('rating') ? Number(valores.get('rating')) : null, status: valores.get('status'), notes: valores.get('notes')};
  const id = formPrestador.dataset.id;
  const resultado = await chamar_api('/providers' + (id ? '/' + id : ''), {method: id ? 'PATCH' : 'POST', data: dados});
  fechar_modal(); mostrar_aviso(resultado.message); await renderizar_tela();
  return;
 }
 const form = evento.target.closest('#category-form');
 if (!form) return;
 evento.preventDefault();
 const resultado = await chamar_api('/categories', {method:'POST', data:{name:new FormData(form).get('name')}});
 mostrar_aviso(resultado.message);
 await atualizar_dados();
 await renderizar_tela();
}));

consultar_elemento('#auth-form').addEventListener('submit', evento => {
 evento.preventDefault();
 const formulario = evento.currentTarget;
 enviar_formulario(formulario, async dadosDoFormulario => {
  const primeiroAcesso = formulario.dataset.setup === '1';
  if (primeiroAcesso && dadosDoFormulario.get('password') !== dadosDoFormulario.get('password_confirm')) {
   throw new Error('As senhas não coincidem.');
  }
  const resultado = await chamar_api('/auth/' + (primeiroAcesso ? 'setup' : 'login'), {
   method: 'POST',
   data: {
    name: dadosDoFormulario.get('name'),
    username: dadosDoFormulario.get('username'),
    password: dadosDoFormulario.get('password')
   }
  });
  estado.tokenCsrf = resultado.csrf;
  formulario.reset();
  await iniciar_interface();
 });
});
async function encerrar_sessao() {
 await chamar_api('/auth/logout',{method:'POST',data:{}});
 clearTimeout(temporizador_da_busca); estado.usuario=null; estado.tela='dashboard'; estado.versao++;
 consultar_elemento('.sidebar').classList.remove('open');sincronizar_menu();fechar_modal();await mostrar_tela_de_acesso();
}
consultar_elemento('#menu-toggle').addEventListener('click',()=>{consultar_elemento('.sidebar').classList.add('open');sincronizar_menu();consultar_elemento('.nav-item.active')?.focus();});
matchMedia('(max-width:900px)').addEventListener('change',sincronizar_menu);
document.addEventListener('keydown',evento=>{if(evento.key==='Escape'&&consultar_elemento('.sidebar').classList.contains('open')){consultar_elemento('.sidebar').classList.remove('open');sincronizar_menu();consultar_elemento('#menu-toggle').focus();}});
consultar_elemento('#modal').addEventListener('close',parar_camera);
consultar_elemento('#modal').addEventListener('click',evento=>{if(evento.target===consultar_elemento('#modal')){const retangulo=evento.target.getBoundingClientRect();if(evento.clientX<retangulo.left||evento.clientX>retangulo.right||evento.clientY<retangulo.top||evento.clientY>retangulo.bottom)fechar_modal();}});
inserir_icones();
configurar_magnificacao_do_dock();
sincronizar_menu();
iniciar_interface().catch(erro=>{ consultar_elemento('#boot').hidden=false;consultar_elemento('#boot').textContent='Não foi possível abrir o inventário: '+erro.message; });
setInterval(tratar_falha_assincrona(async()=>{if(estado.usuario&&!document.hidden){const dadosMudaram=await atualizar_dados({incluirLocalizacoes:false});if(dadosMudaram&&['dashboard','alerts'].includes(estado.tela)&&!consultar_elemento('#modal').open)await renderizar_tela();}}),60000);
