document.addEventListener('DOMContentLoaded', function () {
    const dateInput = document.getElementById('calendar-date');
    const countryInput = document.getElementById('calendar-country');
    const importanceInputs = Array.from(
        document.querySelectorAll('#calendar-importance input[type="checkbox"]')
    );
    const selectedDate = document.getElementById('calendar-selected-date');
    const timezoneLabel = document.getElementById('calendar-timezone');
    const status = document.getElementById('calendar-data-status');
    const lastUpdated = document.getElementById('calendar-last-updated');
    const staleWarning = document.getElementById('calendar-stale-warning');
    const eventList = document.getElementById('economic-calendar-list');
    let requestId = 0;

    function updateDateContext() {
        selectedDate.textContent = EconomicCalendarUi.formatSelectedDate(dateInput.value);
    }

    let visibleEvents = [];
    const clock = document.getElementById('release-clock');
    function countdown() {
        const now = Date.now();
        const next = visibleEvents.filter(e => e.importance === 'high' && e.actual == null &&
            !e.timing_uncertain && Date.parse(e.scheduled_at) > now)
            .sort((a,b) => Date.parse(a.scheduled_at) - Date.parse(b.scheduled_at))[0];
        clock.hidden = !next;
        const stamp = next ? Date.parse(next.scheduled_at) : null;
        eventList.querySelectorAll?.('.calendar-event').forEach((row,i) => {
            const e = visibleEvents[i];
            row.classList.toggle('up-next', Boolean(next && e?.importance === 'high' &&
                !e.timing_uncertain && e.actual == null && Date.parse(e.scheduled_at) === stamp));
            const pending = row.querySelector('.pending-result');
            if (pending && now >= Date.parse(e.scheduled_at)) pending.textContent = 'Awaiting';
        });
        if (!next) return;
        const seconds = Math.ceil((stamp-now)/1000);
        const time = [Math.floor(seconds/3600),Math.floor(seconds/60)%60,seconds%60]
            .map(v=>String(v).padStart(2,'0')).join(':');
        const names = visibleEvents.filter(e=>e.importance==='high' && !e.timing_uncertain &&
            e.actual==null && Date.parse(e.scheduled_at)===stamp).map(e=>e.name);
        clock.textContent = 'Next high impact · ' + names.join(' / ') + '  ·  ' + time;
    }
    window.setInterval(() => { if (!holdUpdates() && !document.hidden && visibleEvents.length) countdown(); }, 1000);
    let times = [];
    let lastCheck = 0;
    let busy = false;
    let today = EconomicCalendarUi.localDateIso();
    const known = new Map();

    async function loadEvents(background = false) {
        const silent = background === true;
        lastCheck = Date.now();
        busy = true;
        const currentRequestId = ++requestId;
        updateDateContext();
        if (!silent) {
            times = [];
            visibleEvents = [];
            clock.hidden = true;
            status.textContent = 'Loading data';
            staleWarning.hidden = true;
            EconomicCalendarUi.renderState(eventList, 'Loading economic events…', 'loading');
        }
        const selectedImportances = importanceInputs.filter((input) => {
            return input.checked;
        }).map((input) => {
            return input.value;
        });
        if (selectedImportances.length === 0) {
            busy = false;
            status.textContent = 'No impacts selected';
            EconomicCalendarUi.renderState(
                eventList,
                'Select at least one impact level to view economic events.',
                'empty'
            );
            return;
        }
        const parameters = new URLSearchParams({
            start: EconomicCalendarUi.shiftDate(dateInput.value, -1),
            end: EconomicCalendarUi.shiftDate(dateInput.value, 1),
            country: countryInput.value,
            importance: selectedImportances.join(',')
        });

        try {
            const response = await fetch(`/api/economic-calendar?${parameters}`, {cache: "no-store", signal: AbortSignal.timeout(18000)});
            const data = await response.json();
            if (currentRequestId !== requestId || (silent && holdUpdates())) {
                return;
            }
            if (!response.ok) {
                throw new Error(data.error || 'Economic calendar data is unavailable right now.');
            }
            const events = Array.isArray(data.events)
                ? EconomicCalendarUi.filterEventsByLocalDate(data.events, dateInput.value)
                : [];
            for (const event of events) {
                const key = JSON.stringify([event.scheduled_at, event.name]);
                if (event.actual != null) {
                    known.set(key, {actual: event.actual, actual_updated: event.actual_updated, source: event.source, source_url: event.source_url});
                } else if (known.has(key)) {
                    Object.assign(event, known.get(key));
                }
            }
            times = events.filter(e => e.actual == null).map(e => Date.parse(e.scheduled_at));
            if (events.length === 0) {
                EconomicCalendarUi.renderState(
                    eventList,
                    'No economic events match these filters for this date.',
                    'empty'
                );
            } else {
                EconomicCalendarUi.renderEvents(eventList, events);
            }
            visibleEvents = events;
            countdown();
            const meta = data.meta || {};
            const published = events.filter(e => e.actual != null).length;
            const complete = events.length > 0 && published === events.length;
            const uncertain = events.some(e => e.actual == null && e.timing_uncertain);
            const warning = uncertain || (meta.stale && (!events.length || !meta.refresh_attempt));
            status.textContent = complete ? 'Results published' : warning ? 'Check schedule'
                : published ? 'Partial results' : 'Scheduled';
            const stamp = value => EconomicCalendarUi.formatLastUpdated(value).replace(/^Updated /, '');
            const labels = [];
            if (meta.refresh_attempt) labels.push('Last sync attempt ' + stamp(meta.refresh_attempt));
            if (meta.last_updated) labels.push('BLS schedule ' + stamp(meta.last_updated));
            if (meta.schedule_partial) labels.push('Partial BLS coverage');
            else if (meta.last_updated && Date.now() - Date.parse(meta.last_updated) > 36 * 3600000) {
                labels.push('Older BLS schedule');
            }
            if (published) labels.push(published + ' of ' + events.length + ' actuals');
            lastUpdated.textContent = labels.join(' · ') || 'Update time unavailable';
            staleWarning.hidden = !warning;
            if (warning) {
                staleWarning.textContent = uncertain
                    ? 'Some release times could not be confirmed recently. Check the source before relying on them.'
                    : meta.warning || 'The schedule may be out of date.';
            }
        } catch (error) {
            if (currentRequestId !== requestId || (silent && holdUpdates())) {
                return;
            }
            if (silent) {
                status.textContent = 'Refresh delayed';
                return;
            }
            EconomicCalendarUi.renderState(eventList, error.message, 'unavailable');
            status.textContent = 'Unavailable';
            lastUpdated.textContent = 'Update unavailable';
        } finally {
            if (currentRequestId === requestId) busy = false;
        }
    }

    function selectDate(dateValue) {
        dateInput.value = dateValue;
        loadEvents();
    }

    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    timezoneLabel.textContent = timezone
        ? `Times shown in ${timezone}`
        : 'Times shown in your local timezone';
    dateInput.value = EconomicCalendarUi.localDateIso();

    document.getElementById('calendar-previous').addEventListener('click', () => {
        selectDate(EconomicCalendarUi.shiftDate(dateInput.value, -1));
    });
    document.getElementById('calendar-today').addEventListener('click', () => {
        selectDate(EconomicCalendarUi.localDateIso());
    });
    document.getElementById('calendar-next').addEventListener('click', () => {
        selectDate(EconomicCalendarUi.shiftDate(dateInput.value, 1));
    });
    dateInput.addEventListener('change', loadEvents);
    countryInput.addEventListener('change', loadEvents);
    for (const input of importanceInputs) {
        input.addEventListener('change', loadEvents);
    }

    function holdUpdates() {
        return document.documentElement?.hasAttribute('data-paused') || eventList.contains?.(document.activeElement);
    }
    document.addEventListener('marketv-resume', checkSchedule);
    function checkSchedule() {
        if (holdUpdates() || document.hidden || busy || !dateInput.value) return;
        const next = EconomicCalendarUi.localDateIso();
        const rollover = today !== next && dateInput.value === today;
        today = next;
        if (rollover) {
            selectDate(next);
            return;
        }
        const now = Date.now();
        const ages = times.map(t => now - t).filter(age => age >= 0);
        const age = Math.min(...ages);
        const interval = age < 10 * 60000 ? 30000 : age < 60 * 60000 ? 120000 : 900000;
        if (now - lastCheck >= interval) loadEvents(true);
    }
    window.setInterval(checkSchedule, 5000);
    document.addEventListener('visibilitychange', checkSchedule);
    DashboardShell.init();
    loadEvents();
});
