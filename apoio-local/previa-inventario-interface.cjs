const { chromium: automacaoDoNavegador } = require('playwright');
const verificar = require('node:assert/strict');
const caminhos = require('node:path');

// Gera capturas e simula sugestões visuais para inspeção manual da interface.
(async () => {
  const navegador = await automacaoDoNavegador.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: true,
  });

  try {
    const enderecoBase = 'http://127.0.0.1:8792';
    const pagina = await navegador.newPage({
      viewport: { width: 1360, height: 820 },
      locale: 'pt-BR',
    });
    pagina.setDefaultTimeout(8000);
    await pagina.goto(enderecoBase);
    await pagina.locator('[name=username]').fill('qa-interface');
    await pagina.locator('[name=password]').fill('exclusivo-ambiente-de-teste');
    await pagina.locator('#auth-submit').click();
    await pagina.locator('.summary-card').first().waitFor();

    const diretorioDeSaida = caminhos.resolve(__dirname, '../inventario-ti/dist');
    await pagina.screenshot({ path: caminhos.join(diretorioDeSaida, 'interface-computador.png') });
    await pagina.setViewportSize({ width: 390, height: 844 });
    await pagina.screenshot({ path: caminhos.join(diretorioDeSaida, 'interface-celular.png') });

    // Intercepta as rotas de IA para que a prévia seja repetível e não envie imagens reais.
    await pagina.route('**/api/session', async rota => {
      const respostaOriginal = await rota.fetch();
      const dadosDaSessao = await respostaOriginal.json();
      dadosDaSessao.features.vision = true;
      await rota.fulfill({ response: respostaOriginal, json: dadosDaSessao });
    });
    await pagina.route('**/api/photos/*/analyze', rota =>
      rota.fulfill({
        json: {
          draft: {
            name: 'Switch Ethernet',
            category: 'Rede',
            manufacturer: 'Marca de teste',
            model: 'Modelo de teste',
            serial: 'QA-SIMULADO',
            specifications: 'Oito portas',
            evidence: ['Etiqueta de teste'],
            needs_label: false,
          },
        },
      }),
    );

    await pagina.reload();
    await pagina.getByRole('button', { name: 'Preencher manualmente' }).click();
    const formulario = pagina.locator('#item-form');
    await formulario.getByLabel('Nome técnico').fill('Nome já revisado');

    const imagemBase64 = await pagina.evaluate(() => {
      const telaDeDesenho = document.createElement('canvas');
      return telaDeDesenho.toDataURL().split(',')[1];
    });
    await formulario.locator('input[type=file]').setInputFiles({
      name: 'qa.png',
      mimeType: 'image/png',
      buffer: Buffer.from(imagemBase64, 'base64'),
    });
    await formulario.getByText('Foto anexada.', { exact: true }).waitFor();
    await formulario.getByRole('button', { name: 'Sugerir dados com IA' }).click();
    await formulario.getByText('Revise a sugestão da IA.', { exact: true }).waitFor();
    verificar.equal(await formulario.getByLabel('Nome técnico').inputValue(), 'Nome já revisado');
    verificar.equal(await formulario.getByLabel('Fabricante').inputValue(), 'Marca de teste');
    await formulario.getByRole('button', { name: 'Continuar' }).click();
    verificar.equal(await formulario.getByLabel('Números de série').inputValue(), 'QA-SIMULADO');
    verificar.equal(await formulario.getByLabel('Quantidade inicial').inputValue(), '1');
    await pagina.getByRole('button', { name: 'Fechar janela' }).click();

    // Faz uma passagem rápida pelas telas para encontrar rolagens horizontais.
    await pagina.setViewportSize({ width: 320, height: 680 });
    const telas = [
      'inventory',
      'movements',
      'alerts',
      'locations',
      'settings',
      'users',
      'dashboard',
    ];
    for (const tela of telas) {
      await pagina.locator('#menu-toggle').click();
      await pagina.locator(`.sidebar [data-view=${tela}]`).click();
      await pagina.locator('#view-content:not(:has(.loading))').waitFor();
      verificar.ok(
        await pagina.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
        `A tela "${tela}" excedeu a largura disponível.`,
      );
    }

    console.log(
      'Prévias preparadas. A sugestão simulada preservou dados revisados e as sete telas couberam em 320 px.',
    );
  } finally {
    await navegador.close();
  }
})().catch(erro => {
  console.error(erro);
  process.exitCode = 1;
});
