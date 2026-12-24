const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

test('calendar polls a due release quietly, stops when filled and skips hidden tabs', async () => {
    let now = Date.parse('2027-01-13T13:28:00Z'), poll, start, calls=0, rendered, loads=0;
    const elements = {};
    const document = {
        hidden: false,
        addEventListener: (key, fn) => { if (key === 'DOMContentLoaded') start=fn; },
        getElementById: id => elements[id] ||= {addEventListener(){}},
        querySelectorAll: () => [{checked:true, value:'high', addEventListener(){}}]
    };
    const context = {document, Intl, URLSearchParams, AbortSignal,
        Date: {now:()=>now, parse:Date.parse},
        window:{setInterval(fn){poll=fn;}},DashboardShell:{init(){}},
        EconomicCalendarUi:{
            localDateIso:()=> '2027-01-13', shiftDate:d=>d, formatSelectedDate:d=>d,
            filterEventsByLocalDate:e=>e, formatLastUpdated:()=>'', renderState:()=>loads++,
            renderEvents:(_,e)=>{rendered=e[0].actual;}
        },
        fetch:async()=>{calls++;return {ok:true,json:async()=>({events:[{
            scheduled_at:'2027-01-13T13:30:00Z',name:'CPI',actual:calls>=3?'0.1%':null
        }]})};}
    };
    vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../static/economic-calendar.js'),'utf8'),context);
    const tick=async seconds=>{now+=seconds*1000;poll();await new Promise(r=>setImmediate(r));};
    start(); await tick(0); await tick(115); assert.equal(calls,1);
    await tick(5);assert.equal(calls,2);
    document.hidden=true;await tick(90);assert.equal(calls,2);
    document.hidden=false;await tick(5);assert.equal(rendered,'0.1%');
    await tick(45);assert.equal(calls,3);assert.equal(loads,1);
});
