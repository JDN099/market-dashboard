// Set the palette before first paint. Storage can be unavailable in private browsing.
(() => {
    const root = document.documentElement;
    const read = key => { try { return localStorage.getItem(key); } catch { return null; } };
    const save = (key, value) => { try { localStorage.setItem(key,value); } catch {} };
    root.dataset.theme = read('marketv-theme') === 'light' ? 'light' : 'dark';
    document.addEventListener('DOMContentLoaded', () => {
        const theme = document.getElementById('theme-switch');
        const updates = document.getElementById('update-switch');
        function sync() {
            const label = root.dataset.theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode';
            theme.title = label;
            theme.setAttribute('aria-label',label);
            if (!updates) return;
            updates.textContent = root.hasAttribute('data-paused') ? 'Resume updates' : 'Pause updates';
            updates.title = updates.textContent + ' on this page';
        }
        if (updates) document.addEventListener('marketv-resume', () => {
            if (typeof DashboardShell !== 'undefined') DashboardShell.loadNews();
        });
        theme.onclick = () => {
            root.dataset.theme = root.dataset.theme === 'light' ? 'dark' : 'light';
            save('marketv-theme',root.dataset.theme);
            sync();
        };
        if (updates) updates.onclick = () => {
            if (!root.toggleAttribute('data-paused')) document.dispatchEvent(new Event('marketv-resume'));
            sync();
        };
        sync();
    });
})();
