'use strict';
(() => {
    const el = id => document.getElementById('sent-'+id);
    const node = (tag, text, cls) => {
        const n = document.createElement(tag);
        if (text != null) n.textContent = text;
        if (cls) n.className = cls;
        return n;
    };
    const line = (...children) => {
        const n = node('div', null, 'sent-line');
        n.append(...children);
        return n;
    };
    const tone = v => v>0 ? 'sent-up' : v<0 ? 'sent-down' : '';
    const pct = v => (v>0?'+':'')+v.toFixed(2)+'%';
    const stamp = d => new Date(d).toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'});
    const score = item => node('span',item ? item.stale ? 'Older data' : item.score+' / 100' : 'Unavailable',item?.stale?'sent-warn':'');
    const chart = (item,title) => {
        const ns = 'http://www.w3.org/2000/svg';
        const svg = document.createElementNS(ns,'svg');
        svg.setAttribute('viewBox','0 0 300 54');
        svg.setAttribute('preserveAspectRatio','none');
        svg.setAttribute('role','img');
        svg.setAttribute('aria-label',title+' over 20 sessions, '+pct(item.change));
        const values = item.history;
        const min = Math.min(...values), span = Math.max(...values)-min;
        const poly = document.createElementNS(ns,'polyline');
        poly.setAttribute('points',values.map((x,i)=>[2+i*296/(values.length-1),span?50-(x-min)*46/span:27].join(',')).join(' '));
        poly.setAttribute('stroke','var(--accent)');
        poly.setAttribute('stroke-width','2');
        poly.setAttribute('fill','none');
        poly.setAttribute('vector-effect','non-scaling-stroke');
        svg.append(poly);
        return svg;
    };
    function history(title,item) {
        const box=node('section',null,'sent-panel');
        box.append(line(node('h2',title),score(item)));
        if (!item) return box;
        const close=item.close.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
        const stat=line(node('strong',close,'sent-value'),node('span',pct(item.change)+' · 20 sessions',tone(item.change)));
        stat.classList.add('sent-stat');
        const day=new Date(item.date).toLocaleDateString('en-US',{month:'short',day:'numeric',timeZone:'UTC'});
        box.append(stat,chart(item,title),line(node('span',item.source+' · '+day+' close'),node('span','Checked '+stamp(item.checked))));
        return box;
    }
    function trend(data) {
        const history = {...data.history};
        const easternDay = new Intl.DateTimeFormat('sv-SE',{timeZone:'America/New_York'});
        if (data.score != null && Number.isFinite(Date.parse(data.updated))) {
            history[easternDay.format(new Date(data.updated))] = data.score;
        }
        const dates = Object.keys(history).sort().slice(-30);
        const box = el('trend');
        box.hidden = false;
        if (!dates.length) {
            box.replaceChildren(node('h2','Fear & Greed history'), node('p','Waiting for a complete daily reading.'));
            return;
        }
        const today = easternDay.format(new Date());
        const comparisons = [];
        for (const [days,label] of [[1,'Yesterday'],[7,'7 days ago']]) {
            const date = new Date(Date.parse(today)-86400000*days).toISOString().slice(0,10);
            if (history[date] != null) comparisons.push(label+' '+history[date]);
        }
        const heading = line(node('h2','Fear & Greed history'));
        if (comparisons.length) heading.append(node('span',comparisons.join(' · ')));
        box.replaceChildren(heading);
        if (dates.length >= 2) {
            const values = dates.map(d=>history[d]);
            const plot = chart({history:values,change:0},'Sentiment');
            plot.setAttribute('aria-label',dates.map(d=>d+' score '+history[d]).join(', '));
            const start = Date.parse(dates[0]), span = Date.parse(dates.at(-1))-start;
            plot.querySelector('polyline').setAttribute('points',dates.map((d,i)=>
                [2+296*(Date.parse(d)-start)/span,50-values[i]*.46].join(',')).join(' '));
            box.append(plot,line(node('span',dates[0]+' · '+values[0]),node('span',dates.at(-1)+' · '+values.at(-1))));
        }
        box.append(node('p','Latest complete snapshot per day (ET). '+(dates.length===1?'First reading · '+dates[0]+' · '+history[dates[0]]+'/100. Trend starts with the second day.':'')));
    }
    function render(data) {
        trend(data);
        const {breadth:b,sectors:s,vix,momentum}=data.indicators;
        const n=data.score;
        el('status').textContent=data.fallback?'Saved snapshot':n==null?'Partial data':'Delayed data';
        el('sync').textContent='Last sync '+stamp(data.updated);
        el('score').textContent=n??'—';
        const ticks = el('ticks');
        ticks.replaceChildren();
        for (let i=0; i<=40; i++) {
            const tick = document.createElementNS('http://www.w3.org/2000/svg','line');
            const active = n!=null && i===Math.round(n/2.5);
            const color = i<16 ? 'var(--negative)' : i>24 ? 'var(--positive)' : 'var(--text-muted)';
            const attrs = {x1:120,x2:120,y1:active?4:10,y2:active?32:24,
                transform:'rotate('+(i*4.5-90)+' 120 120)',stroke:active?'var(--marker)':color,
                'stroke-width':active?5:4,'stroke-linecap':'round',
                opacity:active?1:n==null ? .18 : ((i<16 && n<40)||(i>24 && n>60)||(i>=16 && i<=24 && n>=40 && n<=60)) ? .95 : .35};
            for (const [key,value] of Object.entries(attrs)) tick.setAttribute(key,value);
            ticks.append(tick);
        }
        el('label').textContent=n==null?'Score paused':n<20?'Extreme fear':n<40?'Fear':n<=60?'Neutral':n<=80?'Greed':'Extreme greed';
        el('label').className=n==null?'sent-warn':n<40?'sent-down':n>60?'sent-up':'';
        const sectors=Object.entries(s?.values||{}).sort((a,b)=>b[1]-a[1]);
        const green=sectors.filter(([,v])=>v>0).length;
        const facts = el('facts');
        facts.replaceChildren();
        facts.hidden = n==null;
        el('summary').hidden = n!=null;
        el('summary').textContent = 'Waiting for all four readings to be current. Available indicators are shown below.';
        if (n!=null) {
            const fact = (name,value,cls) => line(node('span',name),node('strong',value,cls));
            facts.append(fact('S&P 500 advancing',b.up+' / '+b.total),
                fact('US sectors up',green+' / '+sectors.length),
                fact('S&P 500 · 20 sessions',pct(momentum.change),tone(momentum.change)));
        }
        el('pair').replaceChildren(history('VIX volatility',vix),history('S&P 500 momentum',momentum));
        for (const [key,title,item] of [['breadth','S&P 500 breadth',b],['sectors','US sectors · 1 day',s]]) {
            el(key).hidden=false;
            el(key).replaceChildren(line(node('h2',title),score(item)));
            if(item) el(key).append(line(node('span','Stock Analysis · Checked '+stamp(item.checked))));
        }
        if (b) {
            const bar=node('div',null,'sent-bar');
            const labels=line();
            for (const [label,count,cls] of [['Advancing',b.up,'sent-up'],['Flat',b.flat,''],['Declining',b.down,'sent-down']]) {
                const segment=node('i',null,cls);
                segment.style.width=count/b.total*100+'%';
                bar.append(segment);
                labels.append(node('span',label+' '+count,cls));
            }
            el('breadth').append(bar,labels);
        }
        const max=Math.max(0.01,...sectors.map(([,v])=>Math.abs(v)));
        for (const [name,change] of sectors) {
            const row=node('div',null,'sent-sector');
            const bar=node('div',null,'sent-bar');
            const fill=node('i',null,tone(change));
            fill.style.width=Math.abs(change)/max*50+'%';
            fill.style[change<0?'right':'left']='50%';
            bar.append(fill);
            row.append(node('span',name),bar,node('strong',pct(change),tone(change)));
            el('sectors').append(row);
        }
    }
    let busy=false;
    document.addEventListener('marketv-resume',refresh);
    async function refresh() {
        if (document.documentElement?.hasAttribute('data-paused')) return;
        if (busy || document.hidden) return;
        busy=true;
        try {
            const response=await fetch('/api/sentiment',{signal:AbortSignal.timeout(14000)});
            if (!response.ok) throw Error();
            const result=await response.json();
            if (!document.documentElement?.hasAttribute('data-paused')) render(result);
        } catch {
            el('status').textContent='Refresh delayed';
            if (!el('sync').textContent) {
                el('label').textContent='Unavailable';
                el('summary').textContent='Waiting for a valid snapshot. This page will retry automatically.';
            }
        } finally {busy=false;}
    }
    DashboardShell.init();
    refresh();
    window.setInterval(refresh,300000);
    document.addEventListener('visibilitychange',refresh);
})();
