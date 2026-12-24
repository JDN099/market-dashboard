#!/usr/bin/env bash
# Isolated Linux screen reader test, no account or sound output required.
set -eu
export ACCESSIBILITY_ENABLED=1
export GTK_MODULES=gail:atk-bridge
export NO_AT_BRIDGE=0
gsettings set org.gnome.desktop.interface toolkit-accessibility true
log=$(mktemp)
orca --disable=speech --enable=braille-monitor --debug-file="$log" > /tmp/orca-session.log 2>&1 &
reader=$!
trap 'kill "$reader" 2>/dev/null || true; rm -f "$log"' EXIT
sleep 4
if ! kill -0 "$reader"; then head -20 /tmp/orca-session.log; exit 1; fi
node <<'JS'
const {chromium}=require('playwright-core');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:false,args:['--force-renderer-accessibility']});
 try {
 const page=await browser.newPage({extraHTTPHeaders:{DNT:'1'}});
 for (const path of ['markets','watchlist-page','economic-calendar','earnings','sentiment','news-page']){
  await page.goto('https://marketv.vercel.app/'+path);
  const link=page.getByRole('link',{name:'Skip to main content'});
  await link.focus();
  await page.waitForTimeout(500);
  await page.keyboard.press('Enter');
  await page.locator('main:focus').waitFor({timeout:4000});
  await page.keyboard.press('Tab');
  await page.waitForTimeout(600);
  console.log('Keyboard',path,await page.evaluate(()=>document.activeElement.tagName));
 }
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
JS
echo "ORCA focus evidence"
grep -Ei 'braille.*(Skip to main content|Search by ticker|Previous day|Previous week|Last 24 hours|calculates the score)' "$log" | cut -c1-170 | tail -18 || true
grep -qi 'skip to main content' "$log" || { echo "No reader signal"; tail -8 /tmp/orca-session.log; exit 1; }
