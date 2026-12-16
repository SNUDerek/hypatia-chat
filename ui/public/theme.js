// Apply the saved theme before the stylesheet loads to avoid a light flash.
(() => {
  const root = document.documentElement;
  const key = 'local-chat-theme';
  let dark = matchMedia('(prefers-color-scheme: dark)').matches;
  try {
    const saved = localStorage.getItem(key);
    if (saved) dark = saved === 'dark';
  } catch { /* Storage may be disabled. */ }
  root.dataset.theme = dark ? 'dark' : 'light';

  document.addEventListener('DOMContentLoaded', () => {
    const toggle = document.getElementById('theme');
    if (!toggle) return;
    function update() {
      toggle.setAttribute('aria-pressed', String(dark));
      toggle.title = dark ? 'Switch to light mode' : 'Switch to dark mode';
    }
    toggle.onclick = () => {
      dark = !dark;
      root.dataset.theme = dark ? 'dark' : 'light';
      update();
      try { localStorage.setItem(key, root.dataset.theme); } catch { /* Session only. */ }
    };
    update();
  });
})();
