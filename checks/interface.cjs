// Read-only production smoke test. Use a clean profile and exclude synthetic traffic.
const {chromium} = require('playwright-core');
const axe = require('axe-core');
const routes = ['markets','watchlist-page','economic-calendar','earnings','sentiment','news-page'];
const ready = ['.price-levels','.watchlist-empty,.select-ticker','.calendar-event,.calendar-state--empty','.earn-group,.earn-empty:not(.skeleton)','#sent-trend','#news-history-list .news-item,#news-history-list .news-state'];
(async () => {
 const browser = await chromium.launch({channel:'chrome'});
 try {
 for (const width of [1440,390,320,768]) {
  const mobile = width < 841;
  const ctx = await browser.newContext({viewport:{width,height:900},isMobile:mobile,hasTouch:mobile,extraHTTPHeaders:{DNT:'1'}});
  for (const [i,path] of routes.entries()) {
   const page = await ctx.newPage();
   page.on('pageerror',e=>console.log('Script error',path,e.message.slice(0,120)));
   await page.addInitScript(()=>{
    window.vitals={shift:0};
    new PerformanceObserver(l=>{for(const e of l.getEntries())window.vitals.lcp=Math.round(e.startTime)}).observe({type:'largest-contentful-paint',buffered:true});
    new PerformanceObserver(l=>{for(const e of l.getEntries())if(!e.hadRecentInput)window.vitals.shift+=e.value}).observe({type:'layout-shift',buffered:true});
   });
   await page.goto('https://marketv.vercel.app/'+path,{timeout:30000});
   await page.locator(ready[i]).first().waitFor({timeout:12000}).catch(()=>console.log('Check readiness',width,path));
   const metrics = await page.evaluate(()=>{
    const nav=performance.getEntriesByType('navigation')[0];
    const overflow=[...document.querySelectorAll('main,main *')].filter(e=>e.clientWidth && e.scrollWidth>e.clientWidth+2 && getComputedStyle(e).overflowX==='visible').map(e=>e.className?.baseVal||e.className||e.tagName);
    return [Math.round(nav.responseStart),Math.round(nav.loadEventEnd),Math.round(performance.now()),window.vitals.lcp,Number(window.vitals.shift.toFixed(3)),overflow.slice(0,5)];
   });
   console.log('METRIC',width,path,JSON.stringify(metrics));
   if(width===1440||width===390){
    await page.addScriptTag({content:axe.source});
    const violations=await page.evaluate(async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}})).violations.map(v=>[v.id,v.nodes.length,v.nodes.slice(0,3).map(n=>n.target.join(' '))]));
    if(violations.length)console.log('AXE',width,path,JSON.stringify(violations));
   }
   if(mobile){
    await page.locator('[data-mobile-nav-toggle]').tap({timeout:3500});
    await page.keyboard.press('Escape');
    if(!await page.locator('[data-mobile-nav-toggle]:focus').count())console.log('Focus lost',width,path);
   }
   if(path==='markets' && await page.locator('.select-ticker').count()){
    if(mobile) await page.locator('.select-ticker').nth(1).tap();
    else await page.locator('.select-ticker').nth(1).press('Enter');
    await page.getByRole('button',{name:'3M',exact:true}).press('Space');
    console.log('Range focus',width,await page.locator('.history-periods button:focus').count());
   }
   await page.close();
  }
  await ctx.close();
 }
 } finally { await browser.close(); }
})().catch(err=>{console.error(err);process.exitCode=1});
