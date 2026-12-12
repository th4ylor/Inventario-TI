# Validação da entrega local

Data: 02/12/2026. Nenhum teste foi executado contra o ERP ou o banco da empresa.

## Lógica, segurança e persistência

Suíte `python -m unittest discover -s tests -q` com **19 testes aprovados**. Python 3.12.14, Flask 3.1.3, Pillow 12.3.0, qrcode 8.2 e Waitress 3.0.2.

Cobertura dos cenários:

- Inventário vazio e impossibilidade de repetir a criação do primeiro administrador.
- Estoque insuficiente, transação desfeita e repetição idempotente da mesma operação.
- Empréstimo, devolução parcial e impedimento de devolver além do pendente.
- Lista de entregas em aberto para materiais e patrimônios. A quantidade pendente e a unidade correspondem ao estoque, e a devolução completa retira a entrega da lista.
- Falha de retirada sem deixar empréstimo órfão.
- Transferência, hierarquia e exclusão de locais indisponíveis do saldo utilizável.
- Estado de equipamentos, impedimento de dupla atribuição e baixa definitiva.
- Impedimento de empréstimo de materiais/equipamentos em quarentena e de alterar unidade com histórico.
- Série duplicada sem criar cadastro ou unidades parciais.
- Abertura, ciência, encerramento e reabertura de incidentes de reposição.
- Imagens inválidas, entrega autenticada e reprocessamento da foto.
- Fluxo de capa com resposta do Gemini simulada. A edição preserva a foto original, permite nova tentativa após falha e reutiliza uma capa pronta sem nova geração. A chamada real à API, a cota e a qualidade das imagens ainda precisam de validação com uma chave Gemini.
- Rascunho de IA sem alteração do inventário e reutilização da análise já concluída.
- CSRF, consulta sem permissão de escrita, revogação de sessão e proteção do último administrador.
- Limite persistente de tentativas de login.
- Assinatura vinculada a caminho/corpo, validade temporal, nonce e escopo.
- Duas retiradas concorrentes da última unidade: uma aceita e outra recusada, sem saldo negativo.
- Fila de notificações sem repetição após confirmação do envio; transporte artificial exclusivo de teste.
- Exportação CSV com proteção contra fórmulas, QR protegido e histórico imutável.

`node --check web/app.js`: sintaxe JavaScript aprovada.

Os módulos Python também foram compilados para verificar sintaxe, e o inicializador PowerShell passou pelo parser local. Pacotes ZIP verificados quanto à integridade e exclusão de dados/credenciais.

## Verificação no navegador

O catálogo foi conferido no Edge com banco temporário e resposta simulada do editor de imagens. Um item cadastrado sem foto recebeu uma imagem pela edição. O cartão exibiu a capa com a indicação “Capa com IA”, a ficha técnica abriu a foto original em endereço separado e o cartão permaneceu acessível em 360 pixels de largura. A integração real com Gemini ainda não foi homologada.

Na interface reorganizada, o Edge acessou uma segunda instância local em `127.0.0.1:8792` com banco exclusivo de teste. Os fluxos abaixo passaram em uma janela de 1360 × 820 e numa janela de 390 × 844, com verificação adicional das sete abas a 320 pixels de largura.

- Cadastro em duas etapas com foto de teste, controle individual e número de série. Voltar à identificação preservou os campos já preenchidos.
- Ficha técnica, edição, histórico do item e geração de etiqueta QR. O botão do painel abriu o seletor de fotos.
- Busca e filtros no inventário, consulta de entregas em aberto, ciência de reposição e sugestão de compra em metros para um item controlado por metro.
- Menu de celular, áreas administrativas e acesso de consulta com os controles de cadastro ocultos.
- Sugestão de IA simulada no navegador. O formulário preservou um nome já revisado e preencheu os campos vazios de fabricante, categoria e série.
- Prévias do painel em `dist/interface-computador.png` e `dist/interface-celular.png` com os saldos do ambiente de teste local.

### Verificações da versão inicial

Prévia isolada em `127.0.0.1:8791`, com banco fora da pasta de dados da aplicação entregue.

- Cadastro manual de `QA-ADAPTADOR-01`, explicitamente identificado como TESTE: 5 unidades, mínimo 3, meta 10.
- Retirada de 3 unidades pela interface: saldo confirmado de 2, autor/motivo e movimentação no histórico.
- Alerta de estoque baixo confirmado no painel, com sugestão de reposição de 8 unidades.
- Geração e exibição do QR Code da etiqueta.
- Busca pelo código e abertura do item correto.
- Filtro do catálogo sem resultados, navegação recolhível e fechamento do menu após a seleção.
- Inspeção visual da interface em desktop e largura de celular, incluindo tabelas com rolagem própria.
- Nenhum erro de console capturado durante esses fluxos.

A câmera física, a leitura óptica em um aparelho real e a impressão física das etiquetas não foram testadas. Foi conferida a geração/exibição do QR, além da busca por código. O banco real do projeto permanece sem equipamentos ou contas de teste; os dados da prévia não fazem parte do pacote.

## Integração e serviços externos

- Adaptador PHP e pacote preparados; protocolo do serviço testado com identidades assinadas artificiais.
- **Não executado no PHP/ERP real**. Não há PHP disponível no ambiente local usado para a entrega. Sintaxe/runtime e comportamento com o roteador, sessão e permissões do ERP precisam ser homologados em teste.
- Identificação por IA: contrato e cache testados com provedor substituído na suíte. Não houve chamada à API real, pois não foi fornecida chave de IA.
- E-mail: fila e deduplicação verificadas com transporte artificial. SMTP real e agendador não configurados nem testados.
- SSH: análise somente por leitura de código/metadados; conexão encerrada. Nenhuma instalação ou integração aplicada no servidor.
- Não realizado teste de carga, publicação, backup/restauração na infraestrutura da empresa ou auditoria completa de produção.
