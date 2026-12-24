'use strict';
(() => {
    const privacy = navigator.doNotTrack === '1' || navigator.globalPrivacyControl;
    const disabled = () => privacy || document.cookie.split('; ').includes('marketv_no_metrics=1');
    const record = label => {
        if (!disabled() && label) navigator.sendBeacon?.('/analytics/event', label);
    };
    const toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.style.cssText = 'background:none;border:none;color:inherit;text-decoration:underline;cursor:pointer;font:inherit;margin-left:.6rem';
    function display() {
        toggle.textContent = privacy ? 'Analytics off (browser setting)' : disabled() ? 'Enable analytics' : 'Opt out of analytics';
        toggle.disabled = Boolean(privacy);
    }
    toggle.onclick = () => {
        document.cookie = 'marketv_no_metrics=1; Path=/; SameSite=Lax; Max-Age=' + (disabled() ? 0 : 31536000);
        display();
    };
    display();
    document.querySelector('.educational-notice')?.append(toggle);
    record(document.body.dataset.page);
    const clicks = [
        ['#ticker-search-button','ticker.search'],
        ['.ticker-card,.dropdown-select','instrument.select'],
        ['#calendar-previous,#calendar-next,#calendar-today','calendar.date'],
        ['.calendar-source-link','calendar.source'],
        ['#earn-prev,#earn-now,#earn-next','earnings.week'],
        ['#earn-days button','earnings.day'],
        ['.sent-notes summary','sentiment.method'],
        ['.news-filter','news.range'],
        ['#load-more-news','news.more'],
        ['.news-item a','news.article']
    ];
    document.addEventListener('click', ({target}) => {
        if (target.closest('.remove-card-btn')) return;
        const period = target.closest('.history-periods button')?.textContent.trim();
        if (['1D','5D','1M','3M','1Y'].includes(period)) return record('chart.'+period);
        record(clicks.find(([selector]) => target.closest(selector))?.[1]);
    }, true);
    document.addEventListener('keydown', e => {
        if (e.key === 'Enter' && !e.repeat && e.target.id === 'ticker-input') record('ticker.search');
    }, true);
    const changes = new Map([['watchlist-sort','watchlist.sort'],['calendar-date','calendar.date'],
        ['earn-session','earnings.session'],['earn-results','earnings.results'],['earn-search','earnings.search']]);
    document.addEventListener('change', ({target}) => {
        record(target.matches('#calendar-importance input') ? 'calendar.impact' : changes.get(target.id));
    }, true);
})();
