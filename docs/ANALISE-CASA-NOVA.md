# Análise do Casa Nova e integração do inventário

Inspeção em 02/12/2026, por SSH em `100.100.0.20`, diretório `/mnt/ct101-var/www/app`.

## Escopo e limites

Foram consultados nomes de arquivos, código PHP, views, configuração de dependências e documentação técnica do projeto. A conexão foi encerrada ao concluir a leitura. Não foram editados arquivos, instalados pacotes, reiniciados serviços, consultadas tabelas ou executados scripts da aplicação no servidor. Não foram chamados endpoints do ERP: algumas rotas GET existentes também produzem efeitos, como confirmar avisos.

As conclusões descrevem o código encontrado nessa pasta. A versão efetivamente servida, a disponibilidade da API, o conteúdo do banco, os agendamentos e o funcionamento da IA existente não foram homologados. Credenciais encontradas no código/documentação foram omitidas deste relatório e não foram reaproveitadas no inventário.

## O que foi identificado

| Área | Evidência no código remoto | Implicação |
| --- | --- | --- |
| PHP com MVC próprio | `index.php:33–34`, `124–140`, `739` em diante; `vendor/casanova/` | É possível adicionar um controller e uma view ao lado dos módulos existentes. Não há evidência de Laravel nesta aplicação. |
| Camada de API | `index.php:146–147`, `289–344`; `App/Controller/Api.php:16–48` | O app encaminha operações para uma API separada. A URL configurada no código é `http://10.10.0.61:8081`. A conexão não foi testada. |
| Banco existente | `CLAUDE.md:18–38` e documentação de chamados | O projeto documenta Firebird 5 e proíbe acesso direto pelo app. Versão do motor não verificada por consulta. |
| Autenticação | `index.php:18–31`, `112–115`, `635–690` | Há HTTP Basic, sessão PHP e identidade `ID_USUARIO`/`USUARIO` após autenticação pela API. |
| Permissões | `index.php:174–181`; `App/Controller/Permissao.php` | O helper `pegarPermissao(objeto, acao)` consulta autorização na API. Permissões novas precisam ser criadas e concedidas no sistema existente. |
| Menu dinâmico | `App/View/Include/menu.php:11–114`; `App/Controller/Menu.php` | O menu tem permissões e cache de sessão. Um novo item pode apontar para `/inventario_ti`. A inclusão do controller, sozinha, não cadastra o menu. |
| Chamados legados | `App/Controller/Chamado.php` | Há operações de chamados, responsáveis e mensagens pela API. |
| Chamados novos | `App/Controller/Chamado_claude.php:4–18`, `155–178`, `272–300` | Há painel `/chamado_claude/ti`, equipe de responsáveis e setores 17/18. Isso não autoriza automaticamente administrar estoque. |
| Avisos normais | `App/Controller/Avisos.php`, com comentários sobre avisos montados na API | Um card de reposição pode ser acrescentado ao agregador de avisos, após análise do repositório da API. |
| Avisos urgentes | `App/Controller/Avisos_urgentes.php:6–18`, `58–87` | Existe contrato para mensagens por destinatário, com permissão própria. Os avisos urgentes bloqueiam a tela; por isso não são a escolha inicial para reposição rotineira. Nenhum aviso foi enviado. |
| QR Code | `App/Controller/Gerar_qrcode.php:2–24` | O sistema já utiliza PHP QR Code. O inventário também gera etiquetas, sem depender das rotas existentes. |
| Hospedagem | `.htaccess:6–20` | Comentários indicam uso por CT101 e CT111/PHP-FPM 8.2. A inspeção não determinou o caminho de tráfego ativo nem a configuração do proxy. |

Não foi identificado um módulo de inventário de TI entre os controllers ativos inspecionados. Isso não prova ausência de tabelas ou recursos de patrimônio na API, cujo repositório e banco não fizeram parte da inspeção.

## Arquitetura escolhida para a primeira entrega

```mermaid
flowchart LR
    U[Usuário autenticado no Casa Nova] --> P[Controller PHP Inventario_ti]
    P --> A[API atual: checagem de permissões]
    P -->|Identidade e requisição assinadas| I[API de inventário]
    I --> D[(Banco próprio de inventário)]
    I --> F[Fotos privadas]
    I --> V[Análise de imagem opcional]
    D --> N[Fila de alertas e e-mail]
```

O Casa Nova continua sendo a autoridade sobre suas contas e permissões. A API de inventário é a única autoridade sobre o estoque novo. O app PHP não acessa Firebird nem o banco do inventário diretamente. Não há espelhamento de saldos em duas bases.

A versão local usa Flask, SQLite WAL e arquivos privados. É uma implantação de uma instância, em disco local. Para múltiplas réplicas ou volume maior, será necessário migrar a persistência e homologar concorrência/carga. A alternativa de implementar as tabelas e rotinas dentro da API Firebird continua possível, mas exige acesso ao repositório dessa API, desenho de migrações e validação em teste antes de qualquer instalação.

O uso de Snipe-IT, sugerido na fase de arquitetura inicial, foi substituído nesta implementação por um serviço próprio para preparar o vínculo com a identidade e os fluxos do ERP encontrado. O sistema entregue não depende de uma instalação de Snipe-IT.

## O que já está implementado localmente

- Catálogo, variantes, equipamentos com patrimônio/série e materiais por quantidade.
- Endereços hierárquicos; locais indisponíveis excluídos do saldo para uso.
- Entrada, retirada, empréstimo, devolução, transferência, manutenção e baixa de equipamentos, além de ajustes administrativos de quantidade.
- Histórico preservado, operações transacionais, identificadores contra repetição e prevenção de saldo negativo.
- Fotos privadas, reprocessadas sem metadados; identificação opcional por API de visão, sem baixar estoque ou cadastrar automaticamente.
- Alertas no painel, ciência do responsável, encerramento por reposição e fila de e-mail.
- Referência numérica a chamado em cada movimentação. Pelo adaptador, a interface abre o painel de chamados do ERP. A existência do chamado não é consultada nem validada nesta versão.
- Adaptador PHP de mesma origem, com identidade assinada, prazo curto, nonce contra repetição, autorização por operação e proteção CSRF própria.

## Integrações preparadas e pendentes

| Integração | Situação |
| --- | --- |
| Login e identidade do Casa Nova | Adaptador escrito e protocolo testado localmente; não instalado nem homologado no ERP. |
| Permissões do inventário | Contrato definido; exige cadastro de objeto/ações e concessão aos grupos no ERP. |
| Acesso pelo menu | Rota e pacote preparados; item do menu ainda não cadastrado. |
| Vínculo com chamado | Referência e link implementados; validar vínculo por API é evolução posterior. |
| Cards na central de avisos | Possível pelos pontos encontrados; depende de mudança no agregador da API existente. Não implementado. |
| Criação automática de chamado de reposição | Não implementada. Deve ter regra e deduplicação próprias para não lotar a fila de TI. |
| Reaproveitamento do worker de IA atual | Há documentação de worker na API, fora desta pasta. Não foi acessado. O conector de visão do inventário é independente. |

## Cuidados específicos para integrar

1. Não encaminhar senhas do ERP para o inventário. O adaptador utiliza somente identidade e escopos assinados.
2. Não usar o proxy genérico `/Api` como fronteira de autorização do novo serviço. O adaptador limita rotas e verbos.
3. Não reaproveitar cegamente o cliente cURL antigo: `index.php:392` desabilita verificação TLS. O novo adaptador verifica o certificado e exige HTTPS fora do loopback.
4. O backend pode rodar em outro container. Nesse caso, `127.0.0.1` do PHP não aponta para ele; configurar uma URL HTTPS alcançável entre os ambientes.
5. Manter chave de integração e fotos fora do webroot. O pacote não contém credenciais.
6. Sincronizar relógios para a assinatura de até 60 segundos e renovar a sessão/menu após instalar novas permissões.
7. Publicar o acesso móvel em HTTPS para usar a câmera fora do computador local.

## Homologação necessária antes de produção

Preparar um ambiente de teste com cópia de código e dados apropriados; criar os escopos; instalar o pacote revisado; confirmar que o usuário sem permissão não lê fotos nem movimenta estoque; testar câmera/QR em celular; configurar SMTP e IA se desejado; executar a rotina de notificações; ensaiar backup e restauração. Nenhuma dessas mudanças foi aplicada ao servidor analisado.
