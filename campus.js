// Shared web navigation. Retain local section links and the original logout handler.
(() => {
  const nav = document.querySelector('.masthead nav');
  if (!nav) return;
  const path = location.pathname.replace(/\/$/, '');
  const detail = path.startsWith('/events/');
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
  if (detail) setupEventSections();
  if (logout) document.querySelector('main').prepend(logout);

  function setupEventSections() {
    const main = document.querySelector('#main');
    const cover = main.querySelector('.cover');
    const sections = [
      ['guide', '赛事介绍'], ['dates', '关键日期'], ['benefits', '保研与综测'],
      ['registration', '报名指南'], ['sources', '官方资料'], ['ask', 'AI 问答']
    ];
    const grid = main.querySelector('.reading-grid');
    const sources = main.querySelector('#sources');
    grid.after(sources);
    grid.querySelector('aside').setAttribute('aria-label', '参赛信息');
    const bar = document.createElement('nav');
    bar.className = 'event-tabs';
    bar.setAttribute('aria-label', '赛事栏目');
    cover.after(bar);
    const views = sections.map(([id, label]) => {
      const link = document.createElement('a');
      link.href = '#' + id;
      link.textContent = label;
      bar.append(link);
      const panel = id === 'guide' ? grid : document.getElementById(id);
      panel.classList.add('event-panel');
      return {link, panel};
    });

    function show(scroll) {
      const target = document.getElementById(location.hash.slice(1));
      const active = views.find(v => v.panel.contains(target)) || views[0];
      for (const view of views) {
        view.panel.hidden = view !== active;
        if (view === active) view.link.setAttribute('aria-current', 'location');
        else view.link.removeAttribute('aria-current');
      }
      if (scroll && active.panel.contains(target)) bar.scrollIntoView({block:'start'});
    }
    // Preserve shareable section URLs and keep the question form mounted between visits.
    main.addEventListener('click', event => {
      const a = event.target.closest('a[href^="#"]');
      if (!a || event.button || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
      const view = views.find(v => v.link.hash === a.hash);
      if (!view) return;
      event.preventDefault();
      if (a.hash !== location.hash) history.pushState(null, '', a.hash);
      show(!bar.contains(a));
      view.link.focus({preventScroll:true});
      if (bar.contains(a) && bar.getBoundingClientRect().top <= 1) bar.scrollIntoView();
    });
    window.addEventListener('hashchange', () => show(true));
    show(!!location.hash);
  }
})();
