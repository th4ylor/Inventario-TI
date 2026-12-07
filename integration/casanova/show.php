<?php
// View que será empacotada com a interface compartilhada.
// O front-end usa o proxy de mesma origem; não recebe a chave compartilhada.
header('Cache-Control: no-store');
header('Referrer-Policy: same-origin');
header('X-Content-Type-Options: nosniff');
header("Content-Security-Policy: default-src 'self'; img-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'");
header('Permissions-Policy: camera=(self), microphone=(), geolocation=()');
$html = file_get_contents(__DIR__ . '/index.html');
$html = str_replace('content="/api"', 'content="/inventario_ti/proxy?resource="', $html);
$html = str_replace('name="inventory-csrf" content=""',
    'name="inventory-csrf" content="' . htmlspecialchars($_SESSION['inventario_ti_csrf'], ENT_QUOTES, 'UTF-8') . '"', $html);
$html = str_replace('/static/', '/public/inventario-ti/', $html);
echo $html;
