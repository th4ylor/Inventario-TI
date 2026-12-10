const { chromium: automacaoDoNavegador } = require('playwright');
const verificar = require('node:assert/strict');
const { spawn: iniciarProcesso } = require('node:child_process');
const caminhos = require('node:path');

// Executa o catálogo simulado para conferir edição, fotos e adaptação móvel.
(async () => {
  const diretorioDoCatalogo = caminhos.resolve('inventario-ti');
  const servidor = iniciarProcesso(
    process.env.CATALOG_PYTHON,
    [caminhos.join(__dirname, 'catalog-preview.py')],
    {
      cwd: diretorioDoCatalogo,
      windowsHide: true,
      env: {
        ...process.env,
        PYTHONPATH: [
          diretorioDoCatalogo,
          caminhos.join(diretorioDoCatalogo, '.dependencies'),
        ].join(';'),
      },
      stdio: ['ignore', 'ignore', 'inherit'],
    },
  );

  let navegador;
  try {
    const enderecoBase = 'http://127.0.0.1:8794';

    // Aguarda o servidor de teste ficar disponível antes de abrir o navegador.
    for (let tentativa = 0; tentativa < 40; tentativa += 1) {
      if (servidor.exitCode !== null) throw Error('Servidor indisponível');
      const servidorPronto = await fetch(`${enderecoBase}/health`)
        .then(resposta => resposta.ok)
        .catch(() => false);
      if (servidorPronto) break;
      await new Promise(aguardar => setTimeout(aguardar, 250));
    }

    navegador = await automacaoDoNavegador.launch({
      executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
      headless: true,
    });
    const pagina = await navegador.newPage({ viewport: { width: 1280, height: 800 } });
    pagina.setDefaultTimeout(6000);
    await pagina.goto(enderecoBase);

    await pagina.locator('#name-label input').fill('Teste de catálogo');
    await pagina.locator('[name=username]').fill('qa-catalogo');
    await pagina.locator('[name=password]').fill('temporaria-para-teste');
    await pagina.locator('[name=password_confirm]').fill('temporaria-para-teste');
    await pagina.locator('#auth-submit').click();

    await pagina.getByRole('button', { name: 'Preencher manualmente' }).click();
    await pagina.getByLabel('Nome técnico').fill('Equipamento de teste');
    await pagina.getByLabel('Categoria', { exact: true }).fill('Rede');
    await pagina.getByRole('button', { name: 'Continuar' }).click();
    await pagina.getByLabel('Conferi a identificação').check();
    await pagina.getByRole('button', { name: 'Confirmar cadastro' }).click();

    // Simula uma foto curta para percorrer o tratamento sem depender de arquivo externo.
    await pagina.getByRole('button', { name: 'Ficha técnica' }).click();
    await pagina.getByRole('button', { name: 'Editar cadastro' }).click();
    const fotoEmBase64 = await pagina.evaluate(() => {
      const telaDeDesenho = document.createElement('canvas');
      telaDeDesenho.width = 120;
      telaDeDesenho.height = 80;
      return telaDeDesenho.toDataURL().split(',')[1];
    });
    await pagina.locator('#photo-input').setInputFiles({
      name: 'teste.png',
      mimeType: 'image/png',
      buffer: Buffer.from(fotoEmBase64, 'base64'),
    });
    await pagina.getByText('Ilustração pronta.', { exact: false }).waitFor();
    await pagina.getByRole('button', { name: 'Continuar' }).click();
    await pagina.getByRole('button', { name: 'Salvar alterações' }).click();

    await pagina.getByRole('button', { name: 'Ficha técnica' }).click();
    await pagina.getByText('Ver foto original').click();
    const fotoOriginal = pagina.locator('.catalog-original img');
    await fotoOriginal.evaluate(imagem => imagem.decode());
    const enderecoDaFotoOriginal = await fotoOriginal.getAttribute('src');
    await pagina.getByRole('button', { name: 'Fechar janela' }).click();

    await pagina.locator('nav [data-view=inventory]').click();
    const cartaoDoItem = pagina.locator('.product-card');
    await cartaoDoItem.getByText('Ilustração IA').waitFor();
    await cartaoDoItem.locator('img').evaluate(imagem => imagem.decode());
    verificar.notEqual(
      await cartaoDoItem.locator('img').getAttribute('src'),
      enderecoDaFotoOriginal,
    );

    // Confirma que o cartão permanece dentro da largura de um celular estreito.
    await pagina.setViewportSize({ width: 360, height: 800 });
    verificar.ok(await pagina.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await cartaoDoItem.getByRole('button', { name: 'Equipamento de teste' }).click();
    await pagina.getByRole('button', { name: 'Ficha técnica' }).click();

    console.log(
      'Confirmados no navegador: edição, upload, capa simulada, foto original independente e cartão em tela de 360 px.',
    );
  } finally {
    if (navegador) await navegador.close();
    servidor.kill();
  }
})().catch(erro => {
  console.error(erro);
  process.exitCode = 1;
});
