# Relatório-base para planejar a integração do Inventário de TI ao Casa Nova

**Objetivo deste documento:** fornecer ao agente com acesso ao servidor e ao código do Casa Nova o contexto já levantado e solicitar um passo a passo completo para integrar o Inventário de TI ao site, sem modificar o código da empresa.

**Escopo:** análise de código e planejamento. Este documento não autoriza instalação, publicação, alteração de configurações, cadastro de permissões ou qualquer mudança no servidor.

## 1. Resumo executivo

O código examinado do Casa Nova indica que a integração é tecnicamente possível: o site usa controllers PHP, views, arquivos públicos, sessão autenticada, consulta de permissões por objeto/ação e menu dinâmico. Em princípio, a rota `/inventario_ti` pode ser encaminhada a um controller `Inventario_ti` com método `show`, desde que o agente confirme as convenções e o roteamento do ambiente em que será instalado.

O Inventário de TI existe como aplicação separada neste projeto. Ele inclui backend Flask, banco SQLite próprio, armazenamento privado de fotos, interface web e um adaptador PHP inicial para o Casa Nova. O adaptador e a interface foram preparados localmente; não foram instalados nem homologados no ERP real.

O desenho previsto mantém autoridades separadas:

- O Casa Nova autentica o usuário, determina sua identidade e decide suas permissões.
- O serviço do inventário guarda seus próprios itens, saldos, fotos, movimentações e histórico.
- O navegador conversa com um proxy PHP na mesma origem do Casa Nova.
- O proxy PHP deriva a identidade e os escopos da sessão do Casa Nova, assina a chamada e a encaminha ao serviço do inventário.
- A chave compartilhada fica somente nos servidores. O navegador não recebe a chave.

**Conclusão atual:** viável, mas ainda não pronto para instalar. Os bloqueadores são confirmar o roteamento e o ambiente de homologação do Casa Nova, fechar a revisão das rotas permitidas no proxy, configurar a comunicação privada com o backend e validar o comportamento no PHP/ERP real.

## 2. Evidências e limites da análise do Casa Nova

O relatório anterior do agente que inspecionou o Casa Nova declara que examinou `app/`, `appteste/`, `api/` e `apiteste/`, incluindo bootstrap, rewrite, controllers, models, views, menu, permissões e Composer. O agente declarou que não consultou bancos, não chamou endpoints e não alterou arquivos.

### 2.1 Arquitetura e roteamento

O relatório identificou uma aplicação PHP com rewrite para `index.php`, encaminhamento por controller/ação/parâmetros e organização aproximada:

- Controllers: `app/App/Controller/`
- Views: `app/App/View/`
- Arquivos públicos: `app/public/`

A URL `/inventario_ti` provavelmente pode carregar o controller e a ação padrão `show`, mas isso precisa ser confirmado no ambiente real e pelas convenções do roteador.

Evidências citadas no relatório do Casa Nova:

- `app/.htaccess`, linhas 1 e 8
- `app/index.php`, linhas 18, 123, 138, 155, 449, 696, 720, 735, 837 e 842
- `app/App/Controller/Chamado_claude.php`, linha 272

### 2.2 Identidade, login e permissões

O relatório identificou que o usuário autenticado fica na sessão PHP, que os controllers recebem `ID_USUARIO` e `USUARIO`, e que a função `pegarPermissao($objeto, $acao)` consulta a API de permissões.

O mecanismo de permissões parece aceitar objeto e ação como texto, portanto `INVENTARIO_TI` e as ações abaixo parecem compatíveis. Porém, não foi confirmado que estejam cadastradas ou concedidas em qualquer ambiente.

| Ação do Casa Nova | Escopo do inventário | Uso esperado |
|---|---|---|
| `EXIBIR` | `read` | Acessar e consultar o inventário |
| `ALTERAR` | `write` | Cadastrar/editar itens, enviar fotos e iniciar análise de foto |
| `MOVIMENTAR` | `move` | Entradas, retiradas, empréstimos, devoluções e ciência de alertas |
| `ADMINISTRAR` | `admin` | Ajustes administrativos; ajustes de estoque também exigem `MOVIMENTAR` |

O relatório informa um cache de permissões de aproximadamente 600 segundos/unidades no backend do ERP. O agente do servidor deve confirmar a unidade e o comportamento em homologação. O menu também é armazenado em sessão; deve-se confirmar o procedimento de atualização da versão do menu ou invalidação de sessões.

### 2.3 Cliente HTTP existente e risco de ambiente

Segundo o relatório, o wrapper cURL existente em `app/index.php` desativa verificação do certificado TLS, não define timeouts explícitos e não trata erros cURL/status HTTP de forma robusta. Ele não deve ser reutilizado cegamente para o inventário. O adaptador dedicado local configura verificação TLS e limites próprios.

O controller genérico `app/App/Controller/Api.php` recebe verbo/caminho para encaminhar chamadas à API do Casa Nova. Ele não deve ser ampliado para se tornar um proxy arbitrário do inventário.

**Bloqueador para homologação:** o relatório identificou que a cópia `appteste/index.php`, linha 131, escolhe backend de teste conforme o hostname; se a condição de host falhar, pode escolher o backend de produção. O agente no servidor deve explicar exatamente essa condição e um método seguro de confirmar o destino de teste sem chamar endpoint com efeitos colaterais.

**Limites do que foi comprovado:** não houve acesso à versão efetiva do PHP/FPM, extensões carregadas, configuração de DNS/TLS/firewall, configuração privada nem banco. Não foi confirmado se o código inspecionado é o código publicado em produção.

## 3. Contrato real do Inventário de TI disponível neste projeto

Ao contrário do que o primeiro relatório do servidor conseguiu verificar, o código do serviço e do adaptador está disponível aqui. As rotas e verbos abaixo foram observados em `inventory/app.py`; não são exemplos genéricos.

### 3.1 Rotas de leitura

| Método | Caminho real | Uso |
|---|---|---|
| GET | `/api/session` | Identidade/recursos da sessão do inventário |
| GET | `/api/summary` | Resumo do catálogo e estoque |
| GET | `/api/items` | Lista e busca no catálogo |
| GET | `/api/items/{id}` | Detalhe, patrimônios, empréstimos e histórico do item |
| GET | `/api/movements` | Histórico/entregas pendentes |
| GET | `/api/lookup?code=...` | Localizar item por código, patrimônio ou série |
| GET | `/api/alerts` | Alertas de reposição |
| GET | `/api/photos/{photo_id}` | Obter foto protegida |
| GET | `/api/photos/{photo_id}/analysis` | Consultar análise da foto; backend exige escopo `write` |
| GET | `/api/items/{id}/qr` | Gerar QR do item/patrimônio |
| GET | `/api/export` | Exportar catálogo CSV |
| GET | `/api/providers` | Listar prestadores |
| GET | `/api/categories` | Listar categorias; backend exige `admin` |
| GET | `/api/users` | Listar usuários locais; backend exige `admin` |

### 3.2 Rotas de alteração

| Método | Caminho real | Escopo exigido pelo backend | Uso |
|---|---|---|---|
| POST | `/api/items` | `write` | Criar item |
| PATCH | `/api/items/{id}` | `write` | Editar item |
| DELETE | `/api/items/{id}` | `write` | Excluir item |
| POST | `/api/items/{id}/movements` | `move`; `admin` adicional para ajuste de contagem | Movimentar estoque/patrimônio |
| POST | `/api/photos` | `write` | Enviar foto |
| POST | `/api/photos/{photo_id}/analyze` | `write` | Solicitar análise de foto |
| POST | `/api/alerts/{id}/acknowledge` | `move` | Registrar ciência de alerta |
| POST | `/api/providers` | `write` | Criar prestador |
| PATCH | `/api/providers/{id}` | `write` | Editar prestador |
| POST | `/api/categories` | `admin` | Criar categoria |
| PATCH | `/api/categories/{id}` | `admin` | Editar/ativar/desativar categoria |
| POST | `/api/users` | `admin` | Criar usuário local do inventário |
| PATCH | `/api/users/{id}` | `admin` | Alterar conta local do inventário |

O backend não oferece, neste contrato, os exemplos genéricos `/api/search`, `/api/items/{id}/history`, `/api/items/{id}/photos`, `/api/photos/analyze`, `/api/qr/{code}`, `/api/items/export`, `/api/movements` como endpoint de escrita, nem os verbos `PUT` mostrados como candidatos no relatório anterior. A busca usa `/api/lookup`; fotos são enviadas em `/api/photos`; movimentação é subordinada a `/api/items/{id}/movements`; edição usa `PATCH`.

### 3.3 Diferença atual no adaptador PHP

`integration/casanova/Inventario_ti.php` já possui uma allowlist explícita para parte das rotas acima. Ela cobre sessões, resumo, itens, movimentos, busca, alertas, fotos, QR, exportação, movimentação e ciência de alerta.

Há incompatibilidades conhecidas entre a interface/backend e o allowlist PHP atual:

1. **Prestadores:** a interface chama `/api/providers`, mas o controller PHP não permite essas rotas. A aba aparece na interface e suas consultas/alterações falharão no proxy.
2. **Categorias:** a interface de configurações chama `/api/categories`, mas o controller PHP não permite essas rotas. A consulta e a administração de categorias falharão.
3. **Permissão das categorias:** o proxy atual classifica operações não relacionadas a movimentação como `write`. Se as rotas de categorias forem adicionadas sem regra de permissão específica, o controller PHP exigirá `ALTERAR`, enquanto o backend exige `ADMINISTRAR`. O proxy deve classificar as rotas de categorias explicitamente como `ADMINISTRAR`.
4. **Usuários:** a interface esconde a administração de usuários no modo integrado e a documentação define que acessos são geridos pelo Casa Nova. Manter `/api/users` fora do proxy é coerente. Não encaminhar criação/edição de usuários locais do inventário sem uma decisão explícita de arquitetura.
5. **Análise de foto:** o GET de análise é encaminhado como leitura pelo proxy, mas o backend exige `write`; o backend faz a segunda validação. A regra do proxy pode ser refinada para exigir `ALTERAR` também nesse GET.

Recomendação de regras para o futuro allowlist, após revisão:

- `/api/providers`: GET exige `EXIBIR`; POST/PATCH exigem `ALTERAR`.
- `/api/categories`: GET/POST/PATCH exigem `ADMINISTRAR`.
- `/api/users`: continuar bloqueado no módulo ERP.
- `/api/photos/{id}/analysis`: exigir `ALTERAR` já no proxy, alinhando a checagem PHP à do backend.
- Manter regras específicas de método e caminho. Não criar proxy genérico nem permitir `/api/*`.

## 4. Fluxo proposto de uma requisição

1. Usuário autenticado no Casa Nova abre `/inventario_ti`.
2. O roteador do Casa Nova resolve `Inventario_ti::show()` e o controller consulta `INVENTARIO_TI / EXIBIR`.
3. A view inclui a interface e arquivos estáticos do inventário na origem do Casa Nova. O PHP cria/injeta um token CSRF da sessão do ERP.
4. O navegador chama somente `/inventario_ti/proxy?resource=...`, com cookie da sessão do Casa Nova, CSRF para mutações e `Idempotency-Key` para operações mutáveis.
5. O controller valida método, recurso, CSRF, tamanho do corpo e permissão ERP. Reconsulta permissões; identidade e escopos são derivados no servidor a partir de `ID_USUARIO`, `USUARIO` e `pegarPermissao`.
6. O PHP cria timestamp e nonce, assina método, caminho/query, identidade e hash do corpo com HMAC-SHA256 e encaminha ao backend.
7. O backend valida chave, assinatura, horário (janela de até 60 segundos), nonce não repetido, formato da identidade e escopos. Depois aplica autorização do endpoint e regra de negócio.
8. A resposta passa de volta pelo controller ao navegador. A chave compartilhada nunca é enviada à interface.

Para mutações repetidas após falha de rede, o contrato do inventário pede novo nonce e nova assinatura, mantendo o mesmo corpo e o mesmo `Idempotency-Key`. O backend grava a resposta idempotente junto com a operação quando a rota usa o mecanismo de mutação protegido.

## 5. Arquivos do Inventário de TI a usar como referência

- `docs/INTEGRACAO.md` — contrato de autorização, variáveis, protocolo HMAC, menu e limitações.
- `docs/ANALISE-CASA-NOVA.md` — análise inicial do ERP, arquitetura proposta e integrações fora do escopo.
- `docs/ARQUITETURA.md` — componentes locais do inventário.
- `integration/casanova/Inventario_ti.php` — controller/proxy PHP inicial.
- `integration/casanova/show.php` — montagem da tela integrada.
- `web/index.html`, `web/app.js` e `web/app.css` — interface e chamadas reais da API.
- `inventory/app.py` — rotas e permissões do backend.
- `inventory/security.py` — assinatura, nonce, escopos, CSRF e idempotência.
- `scripts/package_integration.py` — montagem local de ZIP para revisão; não instala no Casa Nova.

## 6. Configuração de serviço prevista

No serviço do inventário, a documentação prevê:

- `APP_ENV=production`
- `SECRET_KEY` aleatória longa, com pelo menos 32 caracteres
- `INTEGRATION_ENABLED=1`
- `INTEGRATION_ONLY=1`
- `INTEGRATION_SHARED_KEY` aleatória com pelo menos 32 caracteres
- `TRUSTED_HOSTS` contendo o hostname que o PHP usa para chegar ao backend
- `ERP_PUBLIC_URL` contendo a URL completa do módulo no ambiente correto
- `DATA_DIR` privado para SQLite e fotos

No processo PHP-FPM/Apache:

- `INVENTORY_BACKEND_URL` com a origem do backend, sem caminho de API
- `INTEGRATION_SHARED_KEY` igual à do serviço, ou arquivo privado equivalente
- PHP 8.2+ e cURL/TLS disponíveis, a confirmar no ambiente

Exemplo local documentado para mesma máquina: `http://127.0.0.1:8790`. Em serviços ou containers diferentes, loopback não conecta entre eles; é necessário DNS/rede apropriados e HTTPS com certificado válido. Segredos não devem ser adicionados ao repositório, ao pacote público, ao JavaScript ou a argumentos de linha de comando.

## 7. Limites funcionais atuais

- O inventário mantém um banco separado e começa sem importação automática dos saldos do Casa Nova.
- Não há gravação direta no Firebird do ERP nem sincronização automática de saldos.
- `ticket_id` é referência opcional; sua existência não é validada pelo inventário.
- Não há baixa automática de peças ao encerrar chamado, criação automática de chamados nem cards de reposição na central do Casa Nova.
- E-mail de reposição e análise por IA são opcionais e precisam de suas próprias configurações.
- Em modo ERP, a interface esconde a administração local de usuários; o acesso deve ser administrado no Casa Nova.
- Fotos e arquivos de banco precisam de armazenamento e backup privados.

## 8. Solicitação para o agente com acesso ao servidor Casa Nova

Use este relatório como contexto. Faça nova inspeção somente de leitura no código e no ambiente de homologação que puder consultar com segurança. Não altere nenhum arquivo, configuração, banco, permissão, menu ou serviço. Não instale pacotes, não execute migrações, não reinicie processos e não faça chamadas HTTP a endpoints que possam ter efeitos colaterais. Não copie segredos, credenciais, tokens, dados pessoais ou conteúdo sensível para o relatório.

Entregue um **passo a passo completo, em linguagem simples e detalhada**, ensinando como integrar este módulo no site da Casa Nova. Antes de recomendar comandos ou edições, confirme os caminhos e convenções reais do servidor. O relatório final deve conter:

1. Como o roteador reconhece o controller `Inventario_ti`, qual URL/método o usuário acessa e exatamente em quais diretórios ficam controller, view, JavaScript, CSS e imagens.
2. Quais arquivos locais do inventário correspondem aos diretórios do Casa Nova e quais mudanças seriam necessárias em cada arquivo/componente — sem implementá-las.
3. Quais permissões/ações precisam ser cadastradas, como concedê-las a grupos e como invalidar/renovar o cache de permissões e do menu.
4. Como garantir que o ambiente chamado `appteste` se conecta somente ao backend/API de teste, incluindo a condição exata de host identificada no código. Indique uma forma segura e não invasiva de conferir esse roteamento sem chamar endpoints de aplicação.
5. Como configurar backend, URL, TLS, chave HMAC e `TRUSTED_HOSTS`, onde guardar segredos, como o PHP-FPM recebe variáveis/arquivo e quais requisitos PHP/cURL precisam ser confirmados.
6. A matriz final de rotas com métodos, caminhos reais do backend listados neste documento, permissão ERP necessária e regra que o controller deve aplicar. Corrija qualquer diferença que encontrar no servidor; não use os caminhos candidatos genéricos do relatório anterior sem confirmá-los no código do serviço.
7. A forma de implementar o proxy dedicado: allowlist exata, CSRF, identidade derivada da sessão, assinatura, nonce, idempotência, limites, timeout, TLS verificado e respostas de erro. Explique como preservar o controller `/Api` existente sem torná-lo um proxy genérico do inventário.
8. O que ficará visível para cada perfil de usuário e o que continuará sendo administrado no Casa Nova.
9. Passos de homologação e critérios de aceite: usuários sem permissão, leitura, alteração, movimentação, administração, rotas negadas, sessão expirada, indisponibilidade, fotos, QR, exportação, ajustes e comportamento de `appteste`.
10. Lista de bloqueadores e decisões ainda necessárias, separando comprovado no código, dependente de configuração e não confirmado.
11. Plano de publicação futuro e rollback, descritos como instruções, sem realizar nenhuma mudança.

Cite caminhos dos arquivos e linhas como evidência. Não inclua valores secretos. Ao final, deixe claro que nenhuma mudança foi realizada e destaque qualquer autorização, arquivo ou decisão de negócio que ainda seja necessária antes de uma implementação.

## 9. Resultado esperado

O próximo agente deve devolver um guia operacional sequencial, adequado para uma pessoa acompanhar a integração no servidor. O guia precisa distinguir:

- preparação do serviço Python;
- alterações futuras no código do Casa Nova;
- configurações administrativas de permissões/menu;
- configurações privadas de PHP-FPM/rede;
- testes em homologação;
- ações futuras de produção.

A tarefa do agente termina no relatório e no passo a passo. Nenhuma alteração deve ser aplicada nesta etapa.
