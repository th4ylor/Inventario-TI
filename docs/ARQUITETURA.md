# Guia de arquitetura

Este guia mostra onde cada parte do Inventário de TI vive e como uma operação
percorre a aplicação. Use-o como ponto de partida antes de alterar uma regra.

## Mapa do projeto

| Caminho | Responsabilidade |
| --- | --- |
| `server.py` | Carrega o ambiente e inicia o servidor HTTP. |
| `inventory/app.py` | Cria a aplicação Flask, configura o ambiente e declara as rotas HTTP. |
| `inventory/security.py` | Sessões, autenticação local e do ERP, permissões, CSRF, idempotência e auditoria. |
| `inventory/domain.py` | Regras de itens, saldos, patrimônios, empréstimos, alertas e movimentações. |
| `inventory/db.py` | Esquema SQLite, conexão por requisição e transações. |
| `inventory/vision.py` | Sugestões de cadastro feitas a partir de fotos. |
| `inventory/illustration.py` | Edição de fotos e cache de capas do catálogo pela API do Gemini. |
| `inventory/notifications.py` | Processamento da fila de e-mails de reposição. |
| `web/index.html` | Estrutura inicial da interface e pontos de montagem. |
| `web/app.js` | Estado da interface, chamadas à API, navegação e formulários. |
| `web/app.css` | Tokens visuais, componentes, layout e adaptações para telas menores. |
| `web/liquid-glass.js` | Efeito visual de vidro e sua alternativa compatível. |
| `integration/casanova/Inventario_ti.php` | Controlador e proxy autenticado para integração com o Casa Nova. |
| `integration/casanova/show.php` | Preparação da página da interface dentro do ERP. |
| `scripts/` | Empacotamento da aplicação e dos arquivos de integração. |
| `manage.py` | Comandos administrativos executados no terminal. |
| `tests/test_inventory.py` | Testes automatizados do comportamento da aplicação. |

## Caminho de uma operação

1. A interface monta a tela em `web/app.js` e envia uma requisição JSON.
2. A rota correspondente em `inventory/app.py` autentica a sessão e valida a
   permissão necessária.
3. Operações que alteram dados passam pelo decorador `proteger_mutacao` em
   `inventory/security.py`. Ele exige uma chave de idempotência e grava a
   resposta junto com os dados na mesma transação.
4. A rota delega a regra de negócio a `inventory/domain.py` quando a operação
   envolve estoque, localização ou patrimônio.
5. `inventory/db.py` fornece a conexão SQLite da requisição e controla o
   commit ou rollback da transação.
6. A interface atualiza os dados visíveis após receber a resposta.

Na integração, o navegador fala com o proxy PHP na mesma origem. O proxy deriva
a identidade e as permissões da sessão do Casa Nova, assina a chamada e a envia
à API. A chave compartilhada fica no servidor e não deve ser exposta à
interface.

## Onde alterar uma regra

- **Novo endpoint ou mudança no formato HTTP:** `inventory/app.py` e o
  consumidor correspondente em `web/app.js`.
- **Regra de estoque, empréstimo, saldo ou alerta:** `inventory/domain.py`.
- **Permissão, sessão ou assinatura do ERP:** `inventory/security.py` e, para
  o lado do ERP, `integration/casanova/Inventario_ti.php`.
- **Tabela ou índice:** `inventory/db.py`. Se a estrutura existente mudar,
  acrescente uma migração versionada; não altere dados existentes apenas
  modificando o `CREATE TABLE`.
- **Identificação ou capa de foto:** `inventory/vision.py` ou
  `inventory/illustration.py`, respectivamente. A capa envia a foto original à API
  do Gemini; a chave fica no ambiente privado do servidor e a foto original não é
  substituída.
- **Conteúdo, layout ou estilo de uma tela:** `web/app.js`, `web/index.html` e
  `web/app.css`.
- **Comando operacional:** `manage.py`.

## Convenções de manutenção

- Preserve transações que agrupam a alteração de estoque, o histórico e os
  alertas relacionados.
- Não atualize nem remova linhas de `movements`; correções são novas
  movimentações compensatórias.
- Toda operação que altera estado deve manter autorização, validação CSRF e
  chave de idempotência no caminho local. A integração também valida assinatura
  e nonce.
- Mantenha nomes e mensagens apresentados ao usuário em português.
- Deixe segredos e dados de execução fora do código-fonte; use o ambiente
  privado descrito em `README.md`.
