# Adaptador para o Casa Nova

Esta é uma proposta executável para homologação. Os arquivos foram preparados localmente e não foram instalados no servidor. A API atual do ERP não foi alterada.

## Contrato de autorização

Cadastrar o objeto `INVENTARIO_TI` e estas ações na API de permissões existente:

| Ação ERP | Escopo no inventário | Uso |
| --- | --- | --- |
| `EXIBIR` | `read` | Abrir módulo, consultar itens, fotos, etiquetas e exportar catálogo |
| `ALTERAR` | `write` | Cadastrar/editar itens, localizações, fotos e solicitar identificação por IA |
| `MOVIMENTAR` | `move` | Entradas, retiradas, empréstimos, devoluções e ciência de alertas |
| `ADMINISTRAR` | `admin` | Ajustes de contagem; exige também `MOVIMENTAR` para executar o ajuste |

Conceder `EXIBIR` junto dos demais escopos. Ações de conta local não passam pelo proxy. No módulo integrado, os acessos devem ser geridos pelo ERP. O adaptador recalcula as permissões a cada requisição; o serviço valida os escopos novamente. O fato de alguém integrar a equipe de chamados dos setores 17/18 não gera concessão automática.

## Preparação do pacote

```powershell
python scripts/package_integration.py
```

O arquivo `dist/integracao-casanova-revisao.zip` contém:

```text
App/Controller/Inventario_ti.php
App/View/inventario_ti/show.php
App/View/inventario_ti/index.html
public/inventario-ti/app.js
public/inventario-ti/app.css
public/inventario-ti/mark.svg
```

Este pacote é apenas a camada PHP/interface. O backend Python deve ser instalado como serviço separado. Copiar o ZIP sozinho não cria um inventário funcional no ERP.

## Configuração futura no ambiente de testes

No serviço de inventário:

- `APP_ENV=production` e `SECRET_KEY` aleatória longa.
- `INTEGRATION_ENABLED=1`, `INTEGRATION_ONLY=1` e `INTEGRATION_SHARED_KEY` aleatória com pelo menos 32 caracteres.
- `TRUSTED_HOSTS` com o hostname real usado pelo PHP para acessar o backend. Em loopback, incluir `127.0.0.1`.
- `ERP_PUBLIC_URL=https://appteste.casanova.imb.br/inventario_ti` durante a homologação, para os QR Codes abrirem o ambiente correto.
- Banco e fotos em `DATA_DIR`, fora do diretório público, com acesso restrito ao usuário do serviço.

No PHP-FPM/Apache, disponibilizar ao processo do ERP:

- `INVENTORY_BACKEND_URL`, somente origem sem caminho final. Exemplo local: `http://127.0.0.1:8790`. Fora do loopback, deve ser HTTPS com certificado válido.
- `INTEGRATION_SHARED_KEY` idêntica à do backend, ou arquivo privado `/etc/casanova/inventario-ti.key` contendo a chave.

O inventário não reutiliza a credencial SSH fornecida para a análise. Crie uma chave de integração específica e distinta. O navegador nunca recebe essa chave.

Depois da instalação revisada, cadastrar o menu **TI / Inventário**, apontando para `/inventario_ti`, associado à permissão de exibição. Fazer novo login para renovar o menu em cache. Não incluir a rota nas listas de acesso externo/anônimo.

## Protocolo entre PHP e serviço

Cabeçalhos `X-Inventory-Time`, `X-Inventory-Nonce`, `X-Inventory-Identity` e `X-Inventory-Signature`. Identidade: JSON em base64url, com `id=erp:<ID_USUARIO>`, nome e lista de escopos. A chave HMAC não aparece no navegador.

Assinatura hexadecimal HMAC-SHA256 sobre, separados por quebra de linha:

```text
MÉTODO_HTTP
/api/recurso?query=exatamente_como_enviada
timestamp_unix
nonce_hexadecimal_32_caracteres
identidade_base64url
sha256_hex_do_corpo_bruto
```

O serviço aceita diferença de relógio de até 60 segundos e rejeita o uso repetido de um nonce. Para repetir uma tentativa por falha de rede, gerar um novo nonce, mantendo o mesmo `Idempotency-Key` e o mesmo corpo. O recibo da operação e a atualização de estoque são confirmados na mesma transação.

O proxy tem lista de rotas/verbos permitidos, não segue redirects e verifica TLS. O CSRF é específico da sessão PHP do módulo e enviado em `X-CSRF-Token`. A seleção da identidade não é aceita como campo do formulário. HTTP Basic/senha do ERP não são enviados ao serviço.

## Chamados e avisos

O campo `ticket_id` é uma referência opcional, sem consulta da existência do chamado. No modo ERP, o histórico abre `/chamado_claude/ti?id_chamado=N`; a permissão de acesso ao chamado continua sendo responsabilidade desse módulo. Esta versão não baixa peças ao encerrar chamados nem cria chamados automaticamente.

Para cards de reposição na central de avisos, o agregador da API existente pode consultar `GET /api/alerts` com uma identidade técnica restrita a `read`, filtrar destinatários e retornar o card pelo contrato nativo do ERP. Isso exige código no repositório da API e ainda não foi implementado. Evitar avisos urgentes para faltas rotineiras, pois o módulo encontrado bloqueia a tela.

## Verificação ainda necessária

Os testes locais validam o protocolo e o domínio do inventário. O adaptador PHP necessita de validação sintática/runtime com PHP 8.2 e de teste no ERP real. A inspeção não executou PHP, endpoints ou migrações no servidor.
