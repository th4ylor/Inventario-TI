# Inventário de TI · Casa Nova

Aplicação web funcional para controlar os equipamentos e materiais da sala de TI, com uma API própria e um adaptador PHP preparado para integração com o Casa Nova. O servidor analisado não foi modificado.

Leia a [análise da aplicação existente](docs/ANALISE-CASA-NOVA.md) e o [contrato de integração](docs/INTEGRACAO.md).

## Abrir neste computador

Execute **INICIAR.cmd** e abra **http://127.0.0.1:8790**. As dependências locais já foram instaladas na pasta `.dependencies` deste projeto. O script encontra o Python do runtime do Codex quando disponível.

No primeiro acesso, crie seu administrador com senha de pelo menos 12 caracteres. O inventário começa sem equipamentos cadastrados. A única localização inicial é “Sala de TI”; crie armários, prateleiras e caixas na tela de localizações. Nenhuma conta ou equipamento de teste é inserido nos dados reais.

Em outro computador, instale Python 3.12 ou mais recente, execute **CONFIGURAR.cmd** com internet e depois **INICIAR.cmd**. Também é possível usar:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server.py
```

O endereço padrão só é acessível neste computador. Para a equipe usar pelo celular, será necessária uma implantação com DNS/HTTPS e acesso autorizado na rede. Não foi feita nenhuma publicação nem alteração de firewall.

## Uso

Na **Visão geral**, use **Usar uma foto** para iniciar o cadastro ou **Localizar por código** para abrir um item pela etiqueta. O cadastro tem duas etapas. Em **Identificação**, registre o nome e a categoria e revise os dados técnicos. Em **Estoque**, confirme a quantidade, a localização e os limites de reposição.

| Aba | Onde encontrar cada informação |
| --- | --- |
| Catálogo | Busca, filtros e exportação. Abra um item para consultar o estoque, a ficha técnica ou o histórico e gerar etiquetas. |
| Movimentações | Entradas e saídas no histórico. Em **Entregas em aberto**, consulte os responsáveis, as quantidades pendentes e os prazos. |
| Reposição | Itens no mínimo ou esgotados, quantidade a repor e registro da entrada. |
| Localizações | Sala, armários e prateleiras, com indicação de disponibilidade. |
| Configurações | Situação da identificação por foto, e-mail, integração e orientações de backup. |
| Usuários e acessos | Gestão de contas pelo administrador local. |

1. Crie as localizações físicas.
2. Cadastre um modelo/variante. Escolha **por quantidade** para materiais intercambiáveis ou **individual** para cada equipamento ter seu patrimônio.
3. Anexe uma foto, se desejar. A quantidade e a condição são sempre confirmadas por uma pessoa.
4. Defina o mínimo e a meta de saldo disponível.
5. Conte o estoque inicial e imprima as etiquetas QR.
6. Registre cada entrada, retirada, empréstimo, devolução ou transferência. Não edite saldos diretamente.

Equipamentos individuais têm ciclo de disponível → em uso/manutenção → retorno ou baixa. A baixa é definitiva nesta versão. Para quantidades, diferencie **retirada**, que baixa o saldo sem devolução pendente, de **empréstimo**, que registra o destinatário e controla quanto pode ser devolvido. Devoluções parciais são permitidas. Itens por quantidade sem condição de uso devem ser transferidos para um local indisponível/quarentena.

Cada item representa uma variante: cabos de comprimentos diferentes, fontes de tensões diferentes e memórias de capacidades diferentes devem ter cadastros separados. As contagens são inteiras; para materiais a metro, registre metros inteiros ou escolha outra unidade de controle adequada.

O mínimo é consolidado por variante em todas as localizações utilizáveis. O alerta abre quando o saldo é menor ou igual ao mínimo, inclusive zero. A ciência do responsável não encerra o alerta. A reposição acima do mínimo encerra o incidente, e uma queda futura abre outro.

## Identificação por foto

Com `GROQ_API_KEY` no ambiente privado, a identificação usa a Groq e envia a foto ao modelo de visão configurado em `GROQ_MODEL` (padrão `qwen/qwen3.8-27b`). Sem essa chave, a análise por IA pode usar a OpenAI conforme a configuração. A análise visual por IA é opcional e separada do tratamento de capa.

O tratamento de capa é automático, gratuito e executado no servidor com o modelo local ISNet via `rembg`/ONNX Runtime. Ele remove o fundo e compõe a foto real sobre um fundo claro; não redesenha o equipamento. A primeira execução baixa os pesos do modelo uma vez para `DATA_DIR/image-models`; as próximas usam os arquivos locais. É necessário acesso à internet somente para essa primeira transferência. A instalação normal de dependências (`CONFIGURAR.cmd`) instala o runtime de CPU. No cadastro, **Preparar capa automaticamente** vem marcado; desmarque se não quiser gerar a capa. A foto original continua preservada na galeria. Em caso de falha, o cadastro segue com a foto original.

Copie `.env.example` para `.env` e configure `OPENAI_API_KEY`. `OPENAI_MODEL` é configurável e vem sugerido como `gpt-5.4-mini`. O acesso depende de uma conta de API habilitada e com créditos; não foi feita nenhuma chamada paga durante a implementação.

As fotos são decodificadas, limitadas e regravadas como JPEG sem metadados. A análise envia a versão tratada à API da OpenAI com `store=false`. Isso não equivale a uma garantia de retenção zero do provedor; a empresa deve avaliar o envio conforme sua política de dados. Não fotografar senhas ou telas com dados desnecessários.

O modelo sugere nome, marca, modelo, série e especificações visíveis. Campos incertos permanecem desconhecidos. A foto não comprova funcionamento, contagem ou especificações ocultas. A análise não cadastra itens nem movimenta estoque. Sugestões em uma mesma foto são reaproveitadas para evitar chamadas repetidas. Use **Anexar fotos** para escolher várias imagens de uma vez ou em seleções sucessivas. A primeira foto é a capa. Ao editar, as novas imagens são acrescentadas à galeria da ficha técnica. A análise usa a primeira foto recém-anexada.

Sem chave, o cadastro manual, o anexo de fotos e todos os controles de estoque continuam disponíveis. Referências de implementação: [visão](https://developers.openai.com/api/docs/guides/images-vision) e [saída estruturada](https://developers.openai.com/api/docs/guides/structured-outputs).

## Alertas por e-mail

O painel funciona imediatamente. Para e-mail, configurar `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY` (`starttls` ou `ssl`), `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_FROM` e `ALERT_TO` no ambiente privado. Não informar credenciais em argumentos de linha de comando.

Executar periodicamente, por exemplo a cada cinco minutos, no mesmo ambiente do serviço:

```text
python manage.py notify
```

Não há tarefa instalada automaticamente. A rotina processa uma fila persistente, repete falhas após cinco minutos e evita repetir envios já confirmados. Um incidente pode gerar aviso de estoque baixo e outro se esgotar. Se o material for reposto antes do envio, a pendência é cancelada. SMTP não oferece garantia absoluta contra duplicidade quando há falha entre entrega e confirmação local. O painel indica configuração, não comprova que um agendador está funcionando. Nenhum e-mail real foi enviado nos testes.

## Operação e segurança

- Perfis locais: consulta, operador e administrador. Operador cadastra e movimenta; administrador também gerencia acessos e ajustes de contagem.
- Sessões de até 12 horas, revogadas ao desativar/alterar uma conta; CSRF nas operações e limitação persistente de tentativas de login.
- Chaves e credenciais ficam no ambiente ou arquivos privados, nunca em JavaScript.
- O banco usa transações e restrições para impedir saldo negativo, dupla atribuição e repetição de operações. A trilha de movimentações não permite UPDATE/DELETE pela aplicação.
- A imutabilidade de histórico não é proteção contra um administrador do sistema operacional que altere o arquivo do banco. Proteja o diretório de dados e as cópias.
- Fotos e QR exigem autenticação. O QR abre o cadastro; não funciona como autorização para retirar itens.
- A leitura de QR pela própria câmera do navegador depende de `BarcodeDetector`. Quando indisponível, use a câmera do celular para abrir o link ou digite/leia o código no campo de localização.
- Baixa individual e ajustes devem ser usados com cuidado. Corrija movimentos indevidos por movimentos compensatórios e mantenha o motivo.
- SQLite deve ficar em disco local e uma instância do serviço. Escala, alta disponibilidade e integração em produção exigem homologação específica.

`APP_ENV=production` exige `SECRET_KEY` aleatória com pelo menos 32 caracteres. Configurar HTTPS, cookies seguros, `TRUSTED_HOSTS`, diretório de dados privado e inicialização supervisionada. O primeiro administrador de produção é criado pelo terminal privado, sem senha em argumentos:

```text
python manage.py create-admin
python manage.py reset-password
```

O setup pelo navegador só é permitido em desenvolvimento e via loopback. `INTEGRATION_ONLY=1` desabilita login local pela interface; o adaptador integrado utiliza as permissões do ERP.

## Backup e restauração

```text
python manage.py backup caminho/novo-backup.sqlite3
```

O comando usa a API de backup do SQLite e verifica integridade; recusa sobrescrever uma cópia existente. Além desse banco, faça cópia protegida de `data/photos/`, `data/session.key` se utilizado e da configuração privada/chaves. O CSV do catálogo não contém todo o histórico ou patrimônios e não substitui o backup.

Para restauração: encerrar o serviço, preservar a instalação atual, repor uma cópia consistente do banco e as fotos/configurações correspondentes, verificar integridade e abrir em ambiente isolado antes de recolocar em uso. O restauro pode recuperar sessões antigas; apague as linhas de `sessions` com uma ferramenta administrativa em ambiente controlado para revogá-las. Backups e restauração na infraestrutura da empresa não foram executados.

Fotos anexadas e abandonadas antes do cadastro permanecem privadas no diretório de dados. Defina uma política de retenção/limpeza antes da implantação ampla. Não há rotina automática de descarte nesta versão.

## Testes e limites de validação

```text
python -m unittest discover -s tests -v
node --check web/app.js
python scripts/package_integration.py
```

Os testes usam bancos e imagens temporários, transportes de IA/e-mail substituídos exclusivamente na suíte e identidades artificiais. Não acessam o servidor SSH nem dados da empresa. Consulte [VALIDACAO.md](docs/VALIDACAO.md) para o resultado desta entrega e os limites de homologação.
#   I n v e n t a r i o - T I  
 
