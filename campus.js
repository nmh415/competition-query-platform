// Shared web navigation. Retain local section links and the original logout handler.
(() => {
  const nav = document.querySelector('.masthead nav');
  if (!nav) return;
  const path = location.pathname.replace(/\/$/, '');
  const detail = path.startsWith('/events/');
  const shortcuts = [...nav.querySelectorAll('a[href^="#"]')];
  const logout = document.querySelector('#logout');
  const pages = [['/', '赛事目录'], ['/select', 'AI 智能选赛'], ['/plans', '我的备赛'],
                 ['/practice', '模拟训练'], ['/admin', '赛事管理']];
  nav.setAttribute('aria-label', '主导航');
  nav.replaceChildren(...pages.map(([href, name]) => {
    const link = document.createElement('a');
    link.href = href;
    link.textContent = name;
    if (href === (detail ? '/' : path)) link.setAttribute('aria-current', 'page');
    return link;
  }));
  if (shortcuts.length) {
    const local = document.createElement('nav');
    local.className = 'local-links';
    local.setAttribute('aria-label', '本页导航');
    local.append(...shortcuts);
    document.querySelector('main').prepend(local);
  }
  if (logout) document.querySelector('main').prepend(logout);
})();