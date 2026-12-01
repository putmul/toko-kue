(function () {
    'use strict';

    const root = document.querySelector('[data-dashboard-tabs]');
    if (!root) return;

    const tabs = Array.from(root.querySelectorAll('[data-dashboard-tab]'));
    const panels = Array.from(root.querySelectorAll('[data-dashboard-panel]'));
    const allowedTabs = tabs.map(tab => tab.dataset.dashboardTab);

    function activate(name, updateHash) {
        if (!allowedTabs.includes(name)) name = allowedTabs[0];

        tabs.forEach((tab, index) => {
            const active = tab.dataset.dashboardTab === name;
            tab.classList.toggle('active', active);
            tab.setAttribute('aria-selected', String(active));
            tab.tabIndex = active ? 0 : -1;
            if (active) tab.focus({ preventScroll: true });
        });

        panels.forEach(panel => {
            panel.hidden = panel.dataset.dashboardPanel !== name;
        });

        if (updateHash && window.history.replaceState) {
            window.history.replaceState(null, '', `#${name}`);
        }
    }

    tabs.forEach((tab, index) => {
        tab.addEventListener('click', () => {
            activate(tab.dataset.dashboardTab, true);
        });

        tab.addEventListener('keydown', event => {
            let nextIndex = index;
            if (event.key === 'ArrowRight') nextIndex = (index + 1) % tabs.length;
            if (event.key === 'ArrowLeft') nextIndex = (index - 1 + tabs.length) % tabs.length;
            if (event.key === 'Home') nextIndex = 0;
            if (event.key === 'End') nextIndex = tabs.length - 1;
            if (nextIndex === index) return;
            event.preventDefault();
            activate(tabs[nextIndex].dataset.dashboardTab, true);
        });
    });

    const initialTab = window.location.hash.slice(1);
    activate(allowedTabs.includes(initialTab) ? initialTab : allowedTabs[0], false);
})();
