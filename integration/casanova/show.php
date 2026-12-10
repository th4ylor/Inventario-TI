<?php
// Tela empacotada junto com a interface compartilhada.
// A interface usa um proxy da mesma origem e não recebe a chave compartilhada.
header('Cache-Control: no-store');
header('Referrer-Policy: same-origin');
header('X-Content-Type-Options: nosniff');
header("Content-Security-Policy: default-src 'self'; img-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'");
header('Permissions-Policy: camera=(self), microphone=(), geolocation=()');
$documento_html = file_get_contents(__DIR__ . '/index.html');
$documento_html = str_replace('content="/api"', 'content="/inventario_ti/proxy?resource="', $documento_html);
$documento_html = str_replace('name="inventory-csrf" content=""',
    'name="inventory-csrf" content="' . htmlspecialchars($_SESSION['inventario_ti_csrf'], ENT_QUOTES, 'UTF-8') . '"', $documento_html);
$documento_html = str_replace('/static/', '/public/inventario-ti/', $documento_html);
echo $documento_html;
