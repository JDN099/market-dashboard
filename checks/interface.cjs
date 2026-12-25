// Read-only production smoke test. Use a clean profile and exclude synthetic traffic.
const {chromium} = require('playwright-core');
const axe = require('axe-core');
const routes = ['markets','watchlist-page','economic-calendar','earnings','sentiment','news-page'];
const ready = ['.price-levels','.watchlist-empty,.select-ticker','.calendar-event,.calendar-state--empty','.earn-group,.earn-empty:not(.skeleton)','#sent-trend','#news-history-list .news-item,#news-history-list .news-state'];
(async () => {
 for(let i=0;i<20;i++){
  const response=await fetch('https://marketv.vercel.app/markets',{headers:{DNT:'1'}});
  if((await response.text()).includes('theme-switch'))break;
  if(i===19)throw Error('Deployment not found');
  await new Promise(resolve=>setTimeout(resolve,3000));
 }
 const browser = await chromium.launch({channel:'chrome'});
 let issues=0;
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
    for(const theme of ['dark','light']){
    await page.evaluate(t=>document.documentElement.dataset.theme=t,theme);
    const violations=await page.evaluate(async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}})).violations.map(v=>[v.id,v.nodes.length,v.nodes.slice(0,3).map(n=>[n.target.join(' '),n.failureSummary])]));
    if(violations.length){issues++;console.log('AXE',theme,width,path,JSON.stringify(violations));}
    }
    await page.evaluate(()=>document.documentElement.dataset.theme='dark');
   }
   await page.keyboard.press('Tab');
   if(!await page.locator('.skip-main:focus').count())throw Error('Skip link: '+path);
   await page.keyboard.press('Enter');
   await page.locator('main:focus').waitFor({timeout:3000});
   if(mobile){
    await page.locator('[data-mobile-nav-toggle]').tap({timeout:3500});
    await page.keyboard.press('Escape');
    if(!await page.locator('[data-mobile-nav-toggle]:focus').count())console.log('Focus lost',width,path);
   }
   if(path==='markets' && await page.locator('.select-ticker').count()){
    if(mobile) await page.locator('.select-ticker').nth(1).tap();
    else await page.locator('.select-ticker').nth(1).press('Enter');
    await page.getByRole('button',{name:'3M',exact:true}).press('Space');
    await page.locator('.history-periods button:focus').waitFor({timeout:4000});
    console.log('Range focus passed',width);
    await page.locator('#ticker-input').fill('SPY');
    await page.locator('.dropdown-select').first().waitFor({timeout:8000});
    await page.keyboard.press('ArrowDown');
    await page.locator('.dropdown-select:focus').waitFor({timeout:3000});
    await page.keyboard.press('Escape');
    await page.locator('#ticker-input:focus').waitFor({timeout:3000});
    console.log('Search focus passed',width);
   }
   await page.locator('#theme-switch').press('Enter');
   if(!await page.locator('html[data-theme="light"]').count())throw Error('Theme '+path);
   await page.locator('#theme-switch').press('Space');
   if(!mobile && path!=='news-page'){
    await page.locator('#update-switch').press('Enter');
    if(!await page.locator('html[data-paused]').count())throw Error('Pause '+path);
    await page.keyboard.press('Space');
   }
   await page.addStyleTag({content:'*{line-height:1.5!important;letter-spacing:.12em!important;word-spacing:.16em!important}p{margin-bottom:2em!important}'});
   const spills=await page.evaluate(()=>[...document.querySelectorAll('main,aside,nav,body,html')].filter(e=>e.clientWidth && e.scrollWidth>e.clientWidth+2).map(e=>e.className||e.tagName));
   if(spills.length)console.log('Spacing',width,path,spills);
   await page.close();
  }
  await ctx.close();
 }
 if(issues)throw Error('Accessibility violations: '+issues);
 } finally { await browser.close(); }
})().catch(err=>{console.error(err);process.exitCode=1});
