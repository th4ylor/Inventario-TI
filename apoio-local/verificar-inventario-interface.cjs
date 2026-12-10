const { chromium: automacaoDoNavegador } = require('playwright');
const verificar = require('node:assert/strict');
const arquivos = require('node:fs');
const caminhos = require('node:path');
const criptografia = require('node:crypto');

// Percorre os fluxos principais da interface em uma sessão local de QA.
(async () => {
  const navegador = await automacaoDoNavegador.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: true,
  });
  const enderecoBase = 'http://127.0.0.1:8792';
  const diretorioDeCapturas = caminhos.join(__dirname, 'inventario-preview');
  arquivos.mkdirSync(diretorioDeCapturas, { recursive: true });

  try {
    const pagina = await navegador.newPage({
      viewport: { width: 1360, height: 820 },
      locale: 'pt-BR',
      deviceScaleFactor: 1,
    });
    pagina.setDefaultTimeout(9000);

    const errosDaPagina = [];
    pagina.on('pageerror', erro => errosDaPagina.push(erro.message));
    await pagina.goto(enderecoBase);
    await pagina.locator('#auth-form:visible').waitFor();

    const primeiroAcesso = (await pagina.locator('#auth-form').getAttribute('data-setup')) === '1';
    const nomeDeUsuario = 'qa-interface';
    const senhaDeTeste = 'exclusivo-ambiente-de-teste';
    if (primeiroAcesso) await pagina.locator('#name-label input').fill('Equipe de teste');
    await pagina.locator('[name=username]').fill(nomeDeUsuario);
    await pagina.locator('[name=password]').fill(senhaDeTeste);
    if (primeiroAcesso) await pagina.locator('[name=password_confirm]').fill(senhaDeTeste);
    await pagina.locator('#auth-submit').click();
    await pagina.getByRole('heading', { name: 'Cadastro por foto' }).waitFor();

    const sessao = await (await pagina.request.get(`${enderecoBase}/api/session`)).json();
    const gravarNaApi = async (recurso, dados) => {
      const resposta = await pagina.request.post(`${enderecoBase}/api${recurso}`, {
        data: dados,
        headers: {
          'X-CSRF-Token': sessao.csrf,
          'Idempotency-Key': criptografia.randomUUID(),
        },
      });
      if (!resposta.ok()) throw Error(`${recurso} ${await resposta.text()}`);
      return resposta.json();
    };

    const navegarParaAreaAdministrativa = async nomeDaArea => {
      const botaoDoMenu = pagina.locator('#menu-toggle');
      if (await botaoDoMenu.isVisible()) await botaoDoMenu.click();
      await pagina.locator('.sidebar').getByRole('button', { name: nomeDaArea }).click();
    };
    const fecharJanela = async () => {
      await pagina.getByRole('button', { name: 'Fechar janela' }).click();
    };

    const idDaLocalizacao = (await (await pagina.request.get(`${enderecoBase}/api/locations`)).json())
      .locations[0].id;
    const identificadorDeTeste = criptografia.randomBytes(3).toString('hex');
    const nomeDoEquipamento = `Monitor de bancada ${identificadorDeTeste}`;

    // Valida cadastro individual, envio de foto e preservação de dados entre etapas.
    await pagina.getByRole('button', { name: 'Preencher manualmente' }).click();
    await pagina.getByRole('button', { name: 'Continuar' }).click();
    verificar.equal(
      await pagina.locator('[name=name]:visible').last().evaluate(campo => campo.matches(':invalid')),
      true,
    );

    const formularioDoItem = pagina.locator('#item-form');
    const imagemDeTeste = Buffer.from(
      await pagina.evaluate(() => {
        const telaDeDesenho = document.createElement('canvas');
        telaDeDesenho.width = 160;
        telaDeDesenho.height = 90;
        const contexto = telaDeDesenho.getContext('2d');
        contexto.fillStyle = '#5483b3';
        contexto.fillRect(0, 0, 160, 90);
        return telaDeDesenho.toDataURL().split(',')[1];
      }),
      'base64',
    );
    await formularioDoItem.locator('input[type=file]').setInputFiles({
      name: 'imagem-teste.png',
      mimeType: 'image/png',
      buffer: imagemDeTeste,
    });
    await formularioDoItem.getByText('Foto anexada.', { exact: true }).waitFor();
    await formularioDoItem.getByLabel('Nome técnico').fill(nomeDoEquipamento);
    await formularioDoItem.getByLabel('Categoria', { exact: true }).fill('Monitores');
    await formularioDoItem.getByLabel('Tipo de controle').selectOption('individual');
    await formularioDoItem.getByText('Dados técnicos', { exact: true }).click();
    await formularioDoItem.getByLabel('Modelo', { exact: true }).fill('Modelo de teste');
    await formularioDoItem.getByRole('button', { name: 'Continuar' }).click();
    await formularioDoItem.getByLabel('Quantidade inicial').fill('1');
    await formularioDoItem.getByLabel('Números de série').fill(`QA-${identificadorDeTeste}`);
    await formularioDoItem.getByLabel('Meta de reposição').fill('1');
    await formularioDoItem.getByLabel('Conferi a identificação').check();
    await formularioDoItem.getByRole('button', { name: 'Voltar' }).click();
    verificar.equal(await formularioDoItem.getByLabel('Nome técnico').inputValue(), nomeDoEquipamento);
    await formularioDoItem.getByRole('button', { name: 'Continuar' }).click();
    await formularioDoItem.getByRole('button', { name: 'Confirmar cadastro' }).click();

    await pagina.getByRole('heading', { name: nomeDoEquipamento, exact: true }).waitFor();
    await pagina.getByRole('button', { name: 'Ficha técnica' }).click();
    await pagina.getByText('Modelo de teste', { exact: true }).waitFor();
    await pagina.getByRole('button', { name: 'Editar cadastro' }).click();
    await pagina.getByRole('button', { name: 'Continuar' }).click();
    await pagina.getByRole('button', { name: 'Salvar alterações' }).click();
    await pagina.getByRole('heading', { name: nomeDoEquipamento, exact: true }).waitFor();
    await pagina.locator('[data-detail-tab=history]').click();
    await pagina.getByText('Contagem inicial confirmada', { exact: true }).waitFor();
    await fecharJanela();

    // Cria empréstimo por API para conferir pendências, histórico e alertas.
    const itemDeEstoque = await gravarNaApi('/items', {
      name: 'Cabo de rede CAT6',
      sku: `CAT6-${identificadorDeTeste}`,
      category: 'Rede',
      mode: 'bulk',
      unit: 'm',
      quantity: 9,
      minimum: 5,
      target: 12,
      location_id: idDaLocalizacao,
    });
    await gravarNaApi(`/items/${itemDeEstoque.id}/movements`, {
      kind: 'loan',
      source_id: idDaLocalizacao,
      quantity: 5,
      assignee: 'Bancada de teste',
      reason: 'Validação da interface',
    });

    await pagina.reload();
    await pagina.locator('.summary-card').first().waitFor();
    await pagina.screenshot({ path: caminhos.join(diretorioDeCapturas, 'visao-geral.png') });

    const garantirQueCabeNaTela = async () => {
      verificar.ok(
        await pagina.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
        'A interface excedeu a largura disponível.',
      );
    };
    await garantirQueCabeNaTela();
    await pagina.locator('.summary-card[data-mode=pending]').click();
    await pagina.getByText('Bancada de teste', { exact: true }).first().waitFor();
    await pagina.getByRole('button', { name: 'Histórico', exact: true }).click();
    await pagina.getByText('Validação da interface', { exact: true }).first().waitFor();

    await navegarParaAreaAdministrativa(/^Reposição/);
    await pagina.getByText('8 m', { exact: true }).first().waitFor();
    await pagina.getByRole('button', { name: 'Registrar ciência' }).first().click();
    await pagina.getByText(/Ciência registrada/).first().waitFor();

    await navegarParaAreaAdministrativa('Inventário');
    await pagina.getByRole('button', { name: 'Filtros' }).click();
    await pagina.locator('#category-filter').selectOption('Monitores');
    await pagina.getByRole('button', { name: nomeDoEquipamento, exact: true }).waitFor();
    await pagina.locator('#inventory-search').fill('nao-existe-qa');
    await pagina.getByRole('heading', { name: 'Nenhum item encontrado' }).waitFor();

    await navegarParaAreaAdministrativa('Configurações');
    await pagina.getByText('Identificação por foto', { exact: true }).click();
    verificar.equal(await pagina.locator('.setting-row[open]').count(), 1);
    await navegarParaAreaAdministrativa('Localizações');
    await pagina.getByText('Sala de TI', { exact: true }).first().waitFor();
    await navegarParaAreaAdministrativa('Usuários e acessos');
    await pagina.getByText(nomeDeUsuario, { exact: true }).waitFor();

    // Confere navegação por teclado/tela menor, etiquetas QR e permissões de consulta.
    await pagina.setViewportSize({ width: 390, height: 844 });
    await navegarParaAreaAdministrativa('Visão geral');
    await pagina.getByRole('heading', { name: 'Cadastro por foto' }).waitFor();
    await garantirQueCabeNaTela();
    await pagina.screenshot({
      path: caminhos.join(diretorioDeCapturas, 'visao-geral-celular.png'),
    });
    await navegarParaAreaAdministrativa('Inventário');
    await pagina.getByRole('button', { name: nomeDoEquipamento, exact: true }).waitFor();
    await garantirQueCabeNaTela();
    verificar.equal(await pagina.locator('.sidebar').evaluate(menu => menu.inert), true);

    await pagina.getByRole('button', { name: nomeDoEquipamento, exact: true }).click();
    await pagina.getByRole('button', { name: 'Etiquetas QR' }).click();
    await pagina.locator('.qr-label img').waitFor();
    await pagina.locator('.qr-label img').first().evaluate(imagem => imagem.decode());
    await fecharJanela();

    await navegarParaAreaAdministrativa('Visão geral');
    const seletorDeArquivo = pagina.waitForEvent('filechooser');
    await pagina.getByRole('button', { name: 'Usar uma foto' }).click();
    await seletorDeArquivo;
    await fecharJanela();

    const nomeDoUsuarioDeConsulta = `consulta-${identificadorDeTeste}`;
    await gravarNaApi('/users', {
      username: nomeDoUsuarioDeConsulta,
      name: 'Consulta de teste',
      password: senhaDeTeste,
      role: 'viewer',
    });
    await pagina.locator('#menu-toggle').click();
    await pagina.getByRole('button', { name: 'Sair', exact: true }).click();
    await pagina.locator('[name=username]').fill(nomeDoUsuarioDeConsulta);
    await pagina.locator('[name=password]').fill(senhaDeTeste);
    await pagina.locator('#auth-submit').click();
    await pagina.getByRole('heading', { name: 'Consultar inventário' }).waitFor();
    verificar.equal(await pagina.getByRole('button', { name: 'Usar uma foto' }).count(), 0);
    await pagina.getByRole('button', { name: 'Abrir inventário' }).click();
    await pagina.getByRole('button', { name: nomeDoEquipamento, exact: true }).waitFor();
    verificar.equal(await pagina.getByRole('button', { name: 'Cadastrar item', exact: true }).count(), 0);
    verificar.deepEqual(errosDaPagina, []);

    console.log(
      'Interface percorrida em 1360×820 e 390×844. Cadastro, abas, filtros, reposição, pendências, QR e consulta conferidos.',
    );
  } finally {
    await navegador.close();
  }
})().catch(erro => {
  console.error(erro);
  process.exitCode = 1;
});
