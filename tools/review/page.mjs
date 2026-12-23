// 검토 화면의 오프라인 사용성과 로컬 링크를 확인한다. HTML이나 배포 ZIP을 생성하지 않는다.
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";

const args = JSON.parse(fs.readFileSync(0, "utf8"));
const load = createRequire(path.join(args.engine, "package.json"));
const { chromium } = load("playwright-core");
const browser = await chromium.launch({
  executablePath: args.browser, headless: true, timeout: 30000,
  args: ["--disable-background-networking", "--disable-sync", "--disable-extensions", "--enable-webgl"]
});

function local(url) {
  if (!url.startsWith("file:")) return false;
  try {
    const filename = fileURLToPath(url);
    const rel = path.relative(args.root, fs.realpathSync(filename));
    return !rel.startsWith(".."+path.sep) && rel!==".." && !path.isAbsolute(rel)
      && fs.statSync(filename).isFile();
  } catch { return false; }
}

const results = [];
try {
  for (const [width,height] of args.sizes) {
    const context = await browser.newContext({
      viewport: {width, height}, acceptDownloads: false, serviceWorkers:"block", offline:true
    });
    const page = await context.newPage();
    page.setDefaultTimeout(15000);
    const errors = [], denied = [];
    page.on("pageerror", e=>errors.push(e.message));
    await context.route("**/*", route=>{
      const url=route.request().url();
      if (local(url) || url.startsWith("data:") || url.startsWith("blob:")) return route.continue();
      denied.push(new URL(url).protocol);
      return route.abort();
    });
    await page.goto(pathToFileURL(args.file).href,{waitUntil:"load",timeout:60000});
    if (args.ready) await page.locator(args.ready).first().waitFor({state:"visible",timeout:60000});
    for (const key of args.keys) await page.keyboard.press(key);
    const result=await page.evaluate(async()=>{
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      const images=Array.from(document.images).filter(im=>im.currentSrc||im.getAttribute('src'));
      for (const im of images) im.loading="eager";
      const loaded=await Promise.allSettled(images.map(im=>im.decode()));
      return {overflow:Math.max(0,document.documentElement.scrollWidth-window.innerWidth),
              images:images.length, brokenImages:loaded.filter(x=>x.status==='rejected').length,
              links:Array.from(document.querySelectorAll("a[href]"),x=>x.href),
              canvases:Array.from(document.querySelectorAll("canvas"),x=>[x.width,x.height])};
    });
    const links=result.links.filter(k=>k.startsWith("file:"));
    const broken=links.filter(k=>!local(k)).map(x=>path.basename(new URL(x).pathname));
    delete result.links;
    const status={width,height,...result,localLinks:links.length,broken,denied,errors};
    status.ok = !errors.length && !denied.length && !broken.length && !result.overflow && !result.brokenImages;
    results.push(status);
    if(args.dest) await page.screenshot({path:path.join(args.dest,width+"x"+height+".png"),fullPage:false});
    await context.close();
  }
  process.stdout.write(JSON.stringify(results));
} finally { await browser.close(); }
