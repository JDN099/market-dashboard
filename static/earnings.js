'use strict';
(() => {
    const el = key => document.getElementById('earn-' + key);
    const node = (tag, text, cls) => {
        const n = document.createElement(tag);
        if (text != null) n.textContent = text;
        if (cls) n.className = cls;
        return n;
    };
    const shift = (day, n) => new Date(Date.parse(day) + 86400000*n).toISOString().slice(0,10);
    const fmt = (day, opts) => new Date(day).toLocaleDateString('en-US',{timeZone:'UTC',...opts});
    const short = day => fmt(day,{month:'short',day:'numeric'});
    const time = stamp => new Date(stamp).toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'});
    const today = () => new Intl.DateTimeFormat('sv-SE',{timeZone:'America/New_York'}).format(new Date());
    const monday = day => shift(day,-((new Date(day).getUTCDay()+6)%7));
    const money = value => value == null ? '—' : (value < 0 ? '−' : '') + '$' + Math.abs(value).toFixed(2);
    let week = monday(today()), selected = '', snapshot, loading = false;
    function group(day, rows) {
        const box = node('section',null,'earn-group');
        const title = node('h2',fmt(day,{weekday:'long',month:'short',day:'numeric'}));
        const checked = snapshot.days[day].checked;
        title.append(node('span', (Date.now()-Date.parse(checked)>36*3600000?'Older data · ':'Checked ') + time(checked)));
        box.append(title);
        const table = node('table',null,'earn-table');
        const head = table.createTHead().insertRow();
        for (const label of ['Company','Session','Est. EPS','Actual','Surprise']) head.append(node('th',label));
        const body = table.createTBody();
        for (const r of rows) {
            const row = body.insertRow();
            const id = row.insertCell();
            id.append(node('strong',r.symbol),node('small',r.name));
            id.title = [r.name,r.quarter].filter(Boolean).join(' · ');
            const session = row.insertCell();
            session.textContent = r.session;
            session.className = r.session === 'Before open' ? 'early-session' :
                r.session === 'After close' ? 'late-session' : 'earn-muted';
            row.insertCell().textContent = money(r.estimate);
            row.insertCell().textContent = money(r.actual);
            const surprise = row.insertCell();
            surprise.textContent = r.surprise == null ? '—' : (r.surprise > 0 ? '+' : '') + r.surprise.toFixed(1) + '%';
            if (r.actual != null && r.estimate != null) {
                const diff = r.actual - r.estimate;
                surprise.className = diff > 0 ? 'earn-up' : diff < 0 ? 'earn-down' : 'earn-muted';
                surprise.prepend(node('b',diff > 0 ? 'Beat' : diff < 0 ? 'Miss' : 'In line'));
            }
        }
        box.append(table);
        return box;
    }
    function render() {
        if (!snapshot) return;
        const dates = Object.keys(snapshot.days).sort();
        const query = el('search').value.trim().toUpperCase();
        const session = el('session').value, result = el('results').value;
        const range = Array.from({length:5},(_,i)=>shift(week,i));
        const matches = day => (snapshot.days[day]?.rows || []).filter(r => {
            if (query && !(r.symbol+' '+r.name).toUpperCase().includes(query)) return false;
            if (session && session !== r.session) return false;
            if (!result) return true;
            if (result === 'Upcoming') return r.actual == null && day >= today();
            if (result === 'Reported') return r.actual != null;
            if (r.estimate == null || r.actual == null) return false;
            return result === (r.actual > r.estimate ? 'Beat' : r.actual < r.estimate ? 'Miss' : 'In line');
        });
        el('week').textContent = query ? 'All dates' : short(week)+' – '+short(range[4]);
        const weekControl = document.activeElement;
        el('prev').disabled = !!query || week <= monday(dates[0]);
        el('next').disabled = !!query || week >= monday(dates.at(-1));
        if ((weekControl === el('prev') || weekControl === el('next')) && weekControl.disabled) el('now').focus();
        const focus = [...el('days').children].indexOf(document.activeElement);
        el('days').replaceChildren();
        for (const d of ['',...range]) {
            const button = node('button');
            button.append(node('span',d ? fmt(d,{weekday:'short'})+' '+Number(d.slice(-2)) : 'Week'),
                node('b',d ? (snapshot.days[d] ? matches(d).length : '—') : range.reduce((n,x)=>n+matches(x).length,0)));
            button.setAttribute('aria-pressed',String(d===selected && !query));
            button.onclick = () => {selected=d;el('search').value='';render();};
            el('days').append(button);
        }
        el('days').style.display=query?'none':'';
        if (focus >= 0 && !query) el('days').children[focus]?.focus({preventScroll:true});
        const list = el('list');
        list.replaceChildren();
        let count=0, reported=0, missing=0;
        for(const day of query ? dates : selected ? [selected] : range) {
            if (!snapshot.days[day]) {missing++;continue;}
            const rows=matches(day);
            if (!rows.length) continue;
            count+=rows.length;
            reported+=rows.filter(r=>r.actual!=null).length;
            list.append(group(day,rows));
        }
        el('count').textContent = count+' reports · '+reported+' reported';
        el('update').textContent = 'Last sync '+time(snapshot.updated);
        const stale=snapshot.fallback || Date.now()-Date.parse(snapshot.updated)>36*3600000;
        el('state').textContent=stale?'Older data':missing?'Partial coverage':'Delayed data';
        if (!count) list.append(node('p',missing?'No matching reports in available dates.':'No reports match this selection.', 'earn-empty'));
        if (missing) list.append(node('p','A dash in the day selector means the schedule is unavailable for that date.','earn-note'));
    }
    document.addEventListener('marketv-resume',refresh);
    async function refresh() {
        if (document.documentElement?.hasAttribute('data-paused')) return;
        if (loading) return;
        loading=true;
        try {
            const response=await fetch('/api/earnings',{signal:AbortSignal.timeout(14000)});
            if (!response.ok) throw Error();
            const data=await response.json();
            if (!Object.keys(data.days).length) throw Error();
            if (document.documentElement?.hasAttribute('data-paused')) return;
            snapshot=data;
            render();
        } catch {
            el('state').textContent='Refresh delayed';
            if (!snapshot) el('list').replaceChildren(node('p','Reports are unavailable. MarketV will retry automatically.','earn-empty'));
        } finally {loading=false;}
    }
    el('prev').onclick=()=>{week=shift(week,-7);selected='';render();};
    el('next').onclick=()=>{week=shift(week,7);selected='';render();};
    el('now').onclick=()=>{week=monday(today());selected='';el('search').value='';render();};
    el('search').oninput=render;
    el('session').onchange=el('results').onchange=render;
    DashboardShell.init();
    refresh();
    window.setInterval(()=>{if (!document.hidden) refresh();},300000);
    document.addEventListener('visibilitychange',()=>{if (!document.hidden) refresh();});
})();
