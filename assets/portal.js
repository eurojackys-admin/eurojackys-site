(() => {
  const toggle = document.querySelector('.menu-toggle');
  const nav = document.getElementById('site-nav');
  if (toggle && nav) {
    const groups = [...nav.querySelectorAll('.ej-nav-group')];
    const breakpoint = window.matchMedia('(max-width: 1050px)');
    const closeGroups = except => groups.forEach(group => { if (group !== except) group.open = false; });
    const close = () => {
      nav.classList.remove('open');
      toggle.setAttribute('aria-expanded', 'false');
      closeGroups();
    };
    toggle.closest('header').classList.add('ej-menu-ready');
    toggle.addEventListener('click', () => {
      if (nav.classList.contains('open')) close();
      else { nav.classList.add('open'); toggle.setAttribute('aria-expanded', 'true'); }
    });
    groups.forEach(group => group.querySelector('summary').addEventListener('click', () => {
      if (!group.open) closeGroups(group);
    }));
    nav.addEventListener('click', event => {
      if (!event.target.closest('a')) return;
      const group = event.target.closest('details');
      if (breakpoint.matches) close();
      else if (group) group.open = false;
    });
    document.addEventListener('click', event => {
      if (!nav.contains(event.target) && !toggle.contains(event.target)) close();
    });
    document.addEventListener('keydown', event => {
      if (event.key !== 'Escape') return;
      const focused = event.target.closest && event.target.closest('details[open]');
      if (focused && nav.contains(focused)) {
        focused.open = false;
        focused.querySelector('summary').focus();
      } else if (nav.classList.contains('open')) {
        close();
        toggle.focus();
      } else {
        closeGroups();
      }
    });
    breakpoint.addEventListener('change', close);
  }
  const lang = document.documentElement.lang === 'en' ? 'en' : 'fr';
  try { localStorage.setItem('ej-lang', lang); } catch (_) {}
  const query = document.getElementById('article-search');
  const category = document.getElementById('article-category');
  if (!query || !category) return;
  const cards = [...document.querySelectorAll('.article-listing .item')];
  const count = document.getElementById('result-count');
  const empty = document.getElementById('no-results');
  const normalize = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const otherLanguage = document.querySelector('.lang-switch a:not(.active)');
  const filter = () => {
    if (otherLanguage) {
      const other = new URL(otherLanguage.href);
      for (const [key, value] of [['category', category.value], ['q', query.value.trim()]]) {
        if (value) other.searchParams.set(key, value);
        else other.searchParams.delete(key);
      }
      otherLanguage.href = other.href;
    }
    const words = normalize(query.value).trim().split(/\s+/).filter(Boolean);
    let visible = 0;
    cards.forEach(card => {
      const matches = words.every(word => normalize(card.textContent).includes(word)) && (!category.value || category.value === card.dataset.category);
      card.hidden = !matches;
      if (matches) visible++;
    });
    count.textContent = lang === 'fr' ? `${visible} article${visible > 1 ? 's' : ''}` : `${visible} article${visible !== 1 ? 's' : ''}`;
    empty.hidden = visible !== 0;
  };
  const params = new URLSearchParams(location.search);
  query.value = params.get('q') || '';
  const initialCategory = params.get('category');
  if ([...category.options].some(option => option.value === initialCategory)) category.value = initialCategory;
  query.addEventListener('input', filter);
  category.addEventListener('change', filter);
  filter();
})();

// Start official players only on an intentional click; outbound links remain visible.
document.addEventListener('click', (event) => {
  const button = event.target.closest('.music-load');
  if (!button) return;
  const frame = document.createElement('iframe');
  frame.src = button.dataset.player;
  frame.title = button.dataset.title;
  frame.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen';
  frame.referrerPolicy = 'strict-origin-when-cross-origin';
  button.replaceWith(frame);
  frame.focus();
});
