(() => {
  'use strict';
  const root = document.documentElement;
  function icon(name) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('class', 'icon');
    svg.setAttribute('aria-hidden', 'true');
    const use = document.createElementNS(ns, 'use');
    use.setAttribute('href', '#' + name);
    svg.append(use);
    return svg;
  }

  document.addEventListener('DOMContentLoaded', () => {
    const $ = s => document.querySelector(s);
    const views = document.querySelectorAll('[data-view]');
    const query = $('#query');
    function setView(view) {
      root.dataset.layout = view;
      views.forEach(btn => btn.setAttribute('aria-pressed', btn.dataset.view === view));
    }
    setView('grid');
    views.forEach(btn => btn.addEventListener('click', () => setView(btn.dataset.view)));
    window.addEventListener('keydown', e => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        query.focus();
        query.select();
      }
    });

    const subjects = new Map([['CUMCM','model'], ['CMC','math'], ['LQB','code'],
      ['NECCS','language'], ['国创赛','idea']]);
    const filter = $('.filter select');
    const rows = [...document.querySelectorAll('.directory-row')];
    const statuses = new Set();
    rows.forEach(row => {
      // Reuse the server-rendered links, including competitions added by the administrator.
      const abbr = row.querySelector('.directory-abbr');
      const status = row.querySelector('.directory-status');
      const edition = row.querySelector('.directory-meta span');
      const subject = subjects.get(abbr.textContent) || 'award';
      const badge = document.createElement('span');
      badge.className = 'badge ' + subject;
      badge.append(icon(subject));
      abbr.prepend(badge);
      row.dataset.status = status.textContent;
      statuses.add(status.textContent);
      if (status.textContent.endsWith('报名中')) status.classList.add('open');
      edition.prepend(icon('calendar'));
      const arrow = row.querySelector('.directory-arrow');
      arrow.replaceChildren(icon('right'));
      row.insertBefore(status, abbr.nextSibling);
      row.insertBefore(edition, arrow);
      edition.className = 'edition';
      row.querySelector('.directory-meta').remove();
    });
    statuses.forEach(status => filter.add(new Option(status, status)));
    $('.filter').hidden = statuses.size < 2;
    const count = $('.directory-count');
    count.setAttribute('aria-live', 'polite');
    function update() {
      let total = 0;
      rows.forEach(row => {
        row.hidden = !!filter.value && row.dataset.status !== filter.value;
        if (!row.hidden) total++;
      });
      count.textContent = '共 ' + total + ' 场';
    }
    filter.addEventListener('change', update);
    window.addEventListener('pageshow', update);
  });
})();
