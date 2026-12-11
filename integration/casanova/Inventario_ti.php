<?php
/** Módulo proposto. Não instalado no ERP durante a análise. PHP 8.2+. */
class Inventario_ti
{
    public function show(): void
    {
        if (!pegarPermissao('INVENTARIO_TI', 'EXIBIR')) {
            http_response_code(403);
            echo 'Você não tem permissão para acessar o inventário de TI.';
            return;
        }
        if (empty($_SESSION['inventario_ti_csrf'])) {
            $_SESSION['inventario_ti_csrf'] = bin2hex(random_bytes(32));
        }
        loadView('inventario_ti/show');
    }

    public function proxy(): void
    {
        header('Cache-Control: no-store');
        header('X-Content-Type-Options: nosniff');
        if (!pegarPermissao('INVENTARIO_TI', 'EXIBIR')) {
            $this->erro(403, 'Acesso ao inventário não autorizado.');
            return;
        }
        $metodo = strtoupper($_SERVER['REQUEST_METHOD'] ?? 'GET');
        if (!in_array($metodo, ['GET', 'POST', 'PATCH'], true)) {
            $this->erro(405, 'Método não autorizado.');
            return;
        }
        $recurso = (string) ($_GET['resource'] ?? '');
        if (strlen($recurso) > 2000 || preg_match('/[\x00-\x20\x7f#\\\\]/', $recurso)) {
            $this->erro(400, 'Recurso inválido.');
            return;
        }
        $caminho = explode('?', $recurso, 2)[0];
        $padraoDeLeitura = '~^/api/(session|summary|locations|items(?:/[1-9][0-9]*(?:/qr)?)?|movements|lookup|alerts|photos/[a-f0-9]{32}(?:/analysis)?|export)$~D';
        $padraoDeEnvio = '~^/api/(items(?:/[1-9][0-9]*/movements)?|locations|photos(?:/[a-f0-9]{32}/(?:analyze|illustrate))?|alerts/[1-9][0-9]*/acknowledge)$~D';
        $padraoDeAlteracao = '~^/api/items/[1-9][0-9]*$~D';
        $padrao = $metodo === 'GET' ? $padraoDeLeitura : ($metodo === 'POST' ? $padraoDeEnvio : $padraoDeAlteracao);
        if (!preg_match($padrao, $caminho)) {
            $this->erro(403, 'Recurso fora do contrato do inventário.');
            return;
        }
        if ($metodo !== 'GET') {
            $tokenCsrf = (string) ($_SERVER['HTTP_X_CSRF_TOKEN'] ?? '');
            if (empty($_SESSION['inventario_ti_csrf']) || !hash_equals($_SESSION['inventario_ti_csrf'], $tokenCsrf)) {
                $this->erro(403, 'Atualize a página do inventário antes de continuar.');
                return;
            }
            if (stripos((string) ($_SERVER['CONTENT_TYPE'] ?? ''), 'application/json') !== 0) {
                $this->erro(415, 'Envie os dados em JSON.');
                return;
            }
        }
        $permissoes = ['read'];
        foreach (['write' => 'ALTERAR', 'move' => 'MOVIMENTAR', 'admin' => 'ADMINISTRAR'] as $permissao => $acao) {
            if (pegarPermissao('INVENTARIO_TI', $acao)) $permissoes[] = $permissao;
        }
        $permissaoNecessaria = $metodo === 'GET' ? 'read' :
            (preg_match('~/movements$|/acknowledge$~', $caminho) ? 'move' : 'write');
        if (!in_array($permissaoNecessaria, $permissoes, true)) {
            $this->erro(403, 'Você não tem permissão para esta operação.');
            return;
        }
        $servicoDeInventario = rtrim((string) (getenv('INVENTORY_BACKEND_URL') ?: ''), '/');
        $chaveCompartilhada = (string) (getenv('INTEGRATION_SHARED_KEY') ?: '');
        if ($chaveCompartilhada === '' && is_readable('/etc/casanova/inventario-ti.key')) {
            $chaveCompartilhada = trim(file_get_contents('/etc/casanova/inventario-ti.key'));
        }
        $componentesDaUrl = parse_url($servicoDeInventario);
        $httpLocal = is_array($componentesDaUrl) && ($componentesDaUrl['scheme'] ?? '') === 'http' &&
            in_array($componentesDaUrl['host'] ?? '', ['127.0.0.1', 'localhost', '::1'], true);
        if (strlen($chaveCompartilhada) < 32 || !is_array($componentesDaUrl) || isset($componentesDaUrl['user']) || isset($componentesDaUrl['pass']) ||
            isset($componentesDaUrl['query']) || isset($componentesDaUrl['fragment']) ||
            !empty($componentesDaUrl['path']) || (!$httpLocal && ($componentesDaUrl['scheme'] ?? '') !== 'https')) {
            $this->erro(503, 'Integração ainda não configurada pelo administrador.');
            return;
        }
        $fluxoDeEntrada = fopen('php://input', 'rb');
        $corpo = stream_get_contents($fluxoDeEntrada, 12 * 1024 * 1024 + 1);
        fclose($fluxoDeEntrada);
        if (strlen($corpo) > 12 * 1024 * 1024) {
            $this->erro(413, 'Imagem ou requisição acima do limite.');
            return;
        }
        // Identidade calculada no servidor; nenhum id ou escopo vem do navegador.
        // USUARIO é o login definido pelo index.php. Não encaminhar a senha do ERP.
        $identidade = rtrim(strtr(base64_encode(json_encode([
            'id' => 'erp:' . (int) ID_USUARIO,
            'name' => substr((string) USUARIO, 0, 120),
            'scopes' => $permissoes,
        ], JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES)), '+/', '-_'), '=');
        $instante = (string) time();
        $codigoUnico = bin2hex(random_bytes(16));
        $conteudoAssinado = implode("\n", [$metodo, $recurso, $instante, $codigoUnico, $identidade, hash('sha256', $corpo)]);
        $cabecalhos = [
            'Content-Type: application/json', 'X-Inventory-Time: ' . $instante,
            'X-Inventory-Nonce: ' . $codigoUnico, 'X-Inventory-Identity: ' . $identidade,
            'X-Inventory-Signature: ' . hash_hmac('sha256', $conteudoAssinado, $chaveCompartilhada),
        ];
        $chaveDaOperacao = (string) ($_SERVER['HTTP_IDEMPOTENCY_KEY'] ?? '');
        if ($metodo !== 'GET' && preg_match('/^[A-Za-z0-9_-]{12,100}$/D', $chaveDaOperacao)) {
            $cabecalhos[] = 'Idempotency-Key: ' . $chaveDaOperacao;
        }
        // Libera a sessão PHP durante a chamada, especialmente na análise de imagem.
        session_write_close();
        $requisicaoCurl = curl_init($servicoDeInventario . $recurso);
        curl_setopt_array($requisicaoCurl, [CURLOPT_CUSTOMREQUEST => $metodo,
            CURLOPT_RETURNTRANSFER => true, CURLOPT_FOLLOWLOCATION => false,
            CURLOPT_CONNECTTIMEOUT => 5, CURLOPT_TIMEOUT => (str_ends_with($caminho, '/illustrate') ? 150 : 60),
            CURLOPT_SSL_VERIFYPEER => true, CURLOPT_SSL_VERIFYHOST => 2,
            CURLOPT_HTTPHEADER => $cabecalhos]);
        if ($metodo !== 'GET') curl_setopt($requisicaoCurl, CURLOPT_POSTFIELDS, $corpo);
        $respostaDoServico = curl_exec($requisicaoCurl);
        $codigoHttp = (int) curl_getinfo($requisicaoCurl, CURLINFO_HTTP_CODE);
        $tipoDeConteudo = (string) curl_getinfo($requisicaoCurl, CURLINFO_CONTENT_TYPE);
        curl_close($requisicaoCurl);
        if ($respostaDoServico === false || $codigoHttp < 100 || $codigoHttp >= 600) {
            $this->erro(502, 'O serviço de inventário não respondeu. Tente novamente.');
            return;
        }
        http_response_code($codigoHttp);
        if (stripos($tipoDeConteudo, 'image/png') === 0) header('Content-Type: image/png');
        elseif (stripos($tipoDeConteudo, 'image/jpeg') === 0) header('Content-Type: image/jpeg');
        elseif (stripos($tipoDeConteudo, 'text/csv') === 0) {
            header('Content-Type: text/csv; charset=utf-8');
            header('Content-Disposition: attachment; filename="inventario-ti.csv"');
        } else header('Content-Type: application/json; charset=utf-8');
        echo $respostaDoServico;
    }

    private function erro(int $codigoHttp, string $mensagem): void
    {
        http_response_code($codigoHttp);
        header('Content-Type: application/json; charset=utf-8');
        echo json_encode(['error' => $mensagem], JSON_UNESCAPED_UNICODE);
    }
}
