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
        $method = strtoupper($_SERVER['REQUEST_METHOD'] ?? 'GET');
        if (!in_array($method, ['GET', 'POST', 'PATCH'], true)) {
            $this->erro(405, 'Método não autorizado.');
            return;
        }
        $resource = (string) ($_GET['resource'] ?? '');
        if (strlen($resource) > 2000 || preg_match('/[\x00-\x20\x7f#\\\\]/', $resource)) {
            $this->erro(400, 'Recurso inválido.');
            return;
        }
        $path = explode('?', $resource, 2)[0];
        $getPattern = '~^/api/(session|summary|locations|items(?:/[1-9][0-9]*(?:/qr)?)?|movements|lookup|alerts|photos/[a-f0-9]{32}|export)$~D';
        $postPattern = '~^/api/(items(?:/[1-9][0-9]*/movements)?|locations|photos(?:/[a-f0-9]{32}/(?:analyze|illustrate))?|alerts/[1-9][0-9]*/acknowledge)$~D';
        $patchPattern = '~^/api/items/[1-9][0-9]*$~D';
        $pattern = $method === 'GET' ? $getPattern : ($method === 'POST' ? $postPattern : $patchPattern);
        if (!preg_match($pattern, $path)) {
            $this->erro(403, 'Recurso fora do contrato do inventário.');
            return;
        }
        if ($method !== 'GET') {
            $csrf = (string) ($_SERVER['HTTP_X_CSRF_TOKEN'] ?? '');
            if (empty($_SESSION['inventario_ti_csrf']) || !hash_equals($_SESSION['inventario_ti_csrf'], $csrf)) {
                $this->erro(403, 'Atualize a página do inventário antes de continuar.');
                return;
            }
            if (stripos((string) ($_SERVER['CONTENT_TYPE'] ?? ''), 'application/json') !== 0) {
                $this->erro(415, 'Envie os dados em JSON.');
                return;
            }
        }
        $scopes = ['read'];
        foreach (['write' => 'ALTERAR', 'move' => 'MOVIMENTAR', 'admin' => 'ADMINISTRAR'] as $scope => $action) {
            if (pegarPermissao('INVENTARIO_TI', $action)) $scopes[] = $scope;
        }
        $required = $method === 'GET' ? 'read' :
            (preg_match('~/movements$|/acknowledge$~', $path) ? 'move' : 'write');
        if (!in_array($required, $scopes, true)) {
            $this->erro(403, 'Você não tem permissão para esta operação.');
            return;
        }
        $backend = rtrim((string) (getenv('INVENTORY_BACKEND_URL') ?: ''), '/');
        $key = (string) (getenv('INTEGRATION_SHARED_KEY') ?: '');
        if ($key === '' && is_readable('/etc/casanova/inventario-ti.key')) {
            $key = trim(file_get_contents('/etc/casanova/inventario-ti.key'));
        }
        $parts = parse_url($backend);
        $localHttp = is_array($parts) && ($parts['scheme'] ?? '') === 'http' &&
            in_array($parts['host'] ?? '', ['127.0.0.1', 'localhost', '::1'], true);
        if (strlen($key) < 32 || !is_array($parts) || isset($parts['user']) || isset($parts['pass']) ||
            isset($parts['query']) || isset($parts['fragment']) ||
            !empty($parts['path']) || (!$localHttp && ($parts['scheme'] ?? '') !== 'https')) {
            $this->erro(503, 'Integração ainda não configurada pelo administrador.');
            return;
        }
        $stream = fopen('php://input', 'rb');
        $body = stream_get_contents($stream, 12 * 1024 * 1024 + 1);
        fclose($stream);
        if (strlen($body) > 12 * 1024 * 1024) {
            $this->erro(413, 'Imagem ou requisição acima do limite.');
            return;
        }
        // Identidade calculada no servidor; nenhum id ou escopo vem do navegador.
        // USUARIO é o login definido pelo index.php. Não encaminhar a senha do ERP.
        $identity = rtrim(strtr(base64_encode(json_encode([
            'id' => 'erp:' . (int) ID_USUARIO,
            'name' => substr((string) USUARIO, 0, 120),
            'scopes' => $scopes,
        ], JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES)), '+/', '-_'), '=');
        $timestamp = (string) time();
        $nonce = bin2hex(random_bytes(16));
        $canonical = implode("\n", [$method, $resource, $timestamp, $nonce, $identity, hash('sha256', $body)]);
        $headers = [
            'Content-Type: application/json', 'X-Inventory-Time: ' . $timestamp,
            'X-Inventory-Nonce: ' . $nonce, 'X-Inventory-Identity: ' . $identity,
            'X-Inventory-Signature: ' . hash_hmac('sha256', $canonical, $key),
        ];
        $operationKey = (string) ($_SERVER['HTTP_IDEMPOTENCY_KEY'] ?? '');
        if ($method !== 'GET' && preg_match('/^[A-Za-z0-9_-]{12,100}$/D', $operationKey)) {
            $headers[] = 'Idempotency-Key: ' . $operationKey;
        }
        // Libera a sessão PHP durante a chamada, especialmente na análise de imagem.
        session_write_close();
        $curl = curl_init($backend . $resource);
        curl_setopt_array($curl, [CURLOPT_CUSTOMREQUEST => $method,
            CURLOPT_RETURNTRANSFER => true, CURLOPT_FOLLOWLOCATION => false,
            CURLOPT_CONNECTTIMEOUT => 5, CURLOPT_TIMEOUT => (str_ends_with($path, '/illustrate') ? 150 : 60),
            CURLOPT_SSL_VERIFYPEER => true, CURLOPT_SSL_VERIFYHOST => 2,
            CURLOPT_HTTPHEADER => $headers]);
        if ($method !== 'GET') curl_setopt($curl, CURLOPT_POSTFIELDS, $body);
        $result = curl_exec($curl);
        $status = (int) curl_getinfo($curl, CURLINFO_HTTP_CODE);
        $type = (string) curl_getinfo($curl, CURLINFO_CONTENT_TYPE);
        curl_close($curl);
        if ($result === false || $status < 100 || $status >= 600) {
            $this->erro(502, 'O serviço de inventário não respondeu. Tente novamente.');
            return;
        }
        http_response_code($status);
        if (stripos($type, 'image/png') === 0) header('Content-Type: image/png');
        elseif (stripos($type, 'image/jpeg') === 0) header('Content-Type: image/jpeg');
        elseif (stripos($type, 'text/csv') === 0) {
            header('Content-Type: text/csv; charset=utf-8');
            header('Content-Disposition: attachment; filename="inventario-ti.csv"');
        } else header('Content-Type: application/json; charset=utf-8');
        echo $result;
    }

    private function erro(int $status, string $message): void
    {
        http_response_code($status);
        header('Content-Type: application/json; charset=utf-8');
        echo json_encode(['error' => $message], JSON_UNESCAPED_UNICODE);
    }
}
