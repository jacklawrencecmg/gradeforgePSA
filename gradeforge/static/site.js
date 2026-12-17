// Shared navigation and the access panels on the homepage and pricing page.
(() => {
  const menu = document.querySelector('.gg-menu');
  const nav = document.getElementById('gg-nav');
  function toggle(open) {
    nav.classList.toggle('gg-open', open);
    menu.setAttribute('aria-expanded', String(open));
    menu.setAttribute('aria-label', open ? 'Close navigation' : 'Open navigation');
  }
  for (const link of nav.querySelectorAll('a')) {
    if (link.pathname === location.pathname && !link.hash) link.setAttribute('aria-current', 'page');
  }
  menu.addEventListener('click', () => toggle(!nav.classList.contains('gg-open')));
  document.addEventListener('click', event => {
    if (!menu.contains(event.target)) toggle(false);
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && nav.classList.contains('gg-open')) {
      toggle(false);
      menu.focus();
    }
  });
  window.matchMedia('(max-width:860px)').addEventListener('change', () => toggle(false));

  async function access() {
    const heading = document.getElementById('gg-price-title');
    if (!heading) return;
    const status = document.getElementById('gg-price-status');
    try {
      const response = await fetch('/api/me', {cache: 'no-store', credentials: 'same-origin'});
      if (!response.ok) throw new Error('Access status unavailable');
      const data = await response.json();
      if (data.paywall === false) {
        heading.textContent = 'Free access currently available';
        status.textContent = 'Card analysis is currently available without paid billing. Open the analysis app to get started.';
      } else if (data.paywall === true) {
        heading.textContent = data.free_available ? 'Free analysis available' : 'Current account access';
        status.textContent = data.billing_ready
          ? 'Check your available analysis access in the app. Payment options depend on eligibility.'
          : 'Billing is not currently configured. Open the app to check available access.';
        if (data.billing_ready && typeof data.price === 'string' && typeof data.per_grade === 'string') {
          document.getElementById('gg-monthly').textContent = data.price;
          document.getElementById('gg-per-grade').textContent = data.per_grade;
          document.getElementById('gg-paid').hidden = false;
        }
      } else {
        throw new Error('Missing access information');
      }
    } catch {
      status.textContent = 'Current access could not be checked. Open the analysis app for availability.';
    }
  }
  access();
})();
