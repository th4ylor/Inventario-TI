'use strict';

(function () {
  const chave = 'inventario-ti:tema';
  const metaTema = document.querySelector('meta[name="theme-color"]');
  const preferenciaDoSistema = window.matchMedia('(prefers-color-scheme: dark)');

  function lerTemaSalvo() {
    try {
      const tema = window.localStorage.getItem(chave);
      return tema === 'light' || tema === 'dark' ? tema : null;
    } catch (_) {
      return null;
    }
  }

  let temaSalvo = lerTemaSalvo();

  function temaAtual() {
    return temaSalvo || (preferenciaDoSistema.matches ? 'dark' : 'light');
  }

  function criarIcone(nome) {
    const lua = '<path d="M20.5 15.1A8.5 8.5 0 0 1 8.9 3.5 8.5 8.5 0 1 0 20.5 15.1Z"/>';
    const sol = '<circle cx="12" cy="12" r="3.5"/><path d="M12 2v2M12 20v2M4.93 4.93l1.42 1.42M17.65 17.65l1.42 1.42M2 12h2M20 12h2M4.93 19.07l1.42-1.42M17.65 6.35l1.42-1.42"/>';
    return '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">' + (nome === 'moon' ? lua : sol) + '</svg>';
  }

  function atualizarControles() {
    const escuro = document.documentElement.dataset.theme === 'dark';
    document.querySelectorAll('[data-theme-toggle]').forEach(botao => {
      const titulo = escuro ? 'Ativar modo claro' : 'Ativar modo noturno';
      botao.innerHTML = criarIcone(escuro ? 'sun' : 'moon');
      botao.setAttribute('aria-label', titulo);
      botao.setAttribute('title', titulo);
      botao.setAttribute('aria-pressed', escuro ? 'true' : 'false');
    });
  }

  function aplicarTema(tema) {
    document.documentElement.dataset.theme = tema;
    if (metaTema) metaTema.setAttribute('content', tema === 'dark' ? '#070d19' : '#0b1c36');
    atualizarControles();
  }

  aplicarTema(temaAtual());

  document.addEventListener('DOMContentLoaded', function () {
    atualizarControles();
    document.querySelectorAll('[data-theme-toggle]').forEach(botao => {
      botao.addEventListener('click', function () {
        temaSalvo = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
        try {
          window.localStorage.setItem(chave, temaSalvo);
        } catch (_) {}
        aplicarTema(temaSalvo);
      });
    });
  });

  const aoMudarSistema = function () {
    if (temaSalvo === null) aplicarTema(temaAtual());
  };
  if (typeof preferenciaDoSistema.addEventListener === 'function') {
    preferenciaDoSistema.addEventListener('change', aoMudarSistema);
  } else if (typeof preferenciaDoSistema.addListener === 'function') {
    preferenciaDoSistema.addListener(aoMudarSistema);
  }

  window.addEventListener('storage', function (evento) {
    if (evento.key !== chave) return;
    temaSalvo = evento.newValue === 'light' || evento.newValue === 'dark' ? evento.newValue : null;
    aplicarTema(temaAtual());
  });
})();
