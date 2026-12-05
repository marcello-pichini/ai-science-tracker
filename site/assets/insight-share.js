(() => {
  'use strict';

  // The chart permalink is a normal link, even without JavaScript or clipboard access.
  if (!navigator.clipboard || typeof navigator.clipboard.writeText !== 'function') return;

  for (const controls of document.querySelectorAll('[data-insight-share]')) {
    const button = controls.querySelector('[data-copy-chart]');
    const permalink = controls.querySelector('[data-chart-permalink]');
    const status = controls.querySelector('[data-share-status]');
    if (!button || !permalink || !status) continue;

    button.addEventListener('click', async () => {
      status.textContent = '';
      try {
        await navigator.clipboard.writeText(permalink.href);
        status.textContent = 'Chart link copied.';
      } catch {
        status.textContent = 'Could not copy automatically. Use the permalink.';
      }
    });
    button.hidden = false;
  }
})();
