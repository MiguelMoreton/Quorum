const { chromium } = require(process.argv[2]);
const dns = require("node:dns").promises;
const rl = require("node:readline");
const fs = require("node:fs");
let browser, context, page, login = false;

async function publicSite(address) {
    const url = new URL(address);
    if (url.protocol !== "https:" || url.port || url.username || url.password) return false;
    const ips = await dns.lookup(url.hostname, {all:true});
    return ips.length && ips.every(({address, family}) => family === 6
        ? /^[23]/.test(address)
        : !/^(0|10|127|169|192|100|198|22[4-9]|2[3-5]\d)\.|^172\.(1[6-9]|2\d|3[01])\./.test(address));
}

async function open(auth) {
    if (browser) await browser.close();
    login = auth;
    const options = { headless: !auth, chromiumSandbox: true };
    try {
        browser = await chromium.launch({ ...options, channel: "msedge" });
    } catch (error) {
        if (!String(error.message).includes("distribution 'msedge' is not found")) throw error;
        browser = await chromium.launch({ ...options, channel: "chrome" });
    }
    context = await browser.newContext({acceptDownloads:true,serviceWorkers:"block"});
    context.setDefaultTimeout(18000);
    await context.route("**/*",async route=>{
        const req=route.request();
        const ok = await publicSite(req.url()).catch(()=>false);
        if (!ok || (!login && !["GET","HEAD"].includes(req.method()))) await route.abort();
        else await route.continue();
    });
    if (!login) await context.routeWebSocket("**/*", ws=>ws.close());
    page = await context.newPage();
}

async function act(a) {
    if (a.action==="login" || !page || page.isClosed()) await open(a.action==="login");
    if (["go","login"].includes(a.action)) {
        if (!await publicSite(a.url)) throw Error("Solo HTTPS público");
        await page.goto(a.url,{waitUntil:"domcontentloaded"});
    } else if (a.action==="fixture" && process.argv[3]==="test") {
        await page.setContent("<button onclick=\"document.body.innerText='Resultado 42'\">Calcular</button>");
    } else if (a.action==="click") {
        await page.getByText(a.target,{exact:true}).first().click();
    } else if (a.action==="fill") {
        const field=page.getByLabel(a.target,{exact:true}).first();
        if (!["text","search",null].includes(await field.getAttribute("type"))) throw Error("Campo protegido");
        await field.fill(a.value);
    } else if (a.action==="download") {
        const [file]=await Promise.all([
            page.waitForEvent("download"),
            page.getByText(a.target,{exact:true}).first().click()
        ]);
        const temp=await file.path();
        if (fs.statSync(temp).size>16000000) throw Error("Descarga demasiado grande");
        if (a.path.endsWith(".pdf") && fs.readFileSync(temp).subarray(0,4).toString()!=="%PDF") throw Error("PDF inválido");
        fs.copyFileSync(temp,a.path,fs.constants.COPYFILE_EXCL);
        return "Descarga guardada";
    } else if (a.action==="shot") {
        fs.writeFileSync(a.path, await page.screenshot({mask:[page.locator("input,textarea")]}),{flag:"wx"});
        return "Captura guardada";
    }
    if (a.action==="login") return "Inicio de sesión manual";
    await page.waitForTimeout(800);
    const summary=await page.evaluate(()=>{
        const controls=[...document.querySelectorAll("button,label,input,select")].slice(0,45)
            .map(e=>e.innerText || e.ariaLabel || e.placeholder || e.tagName);
        return [document.title,controls.join(" | "),document.body.innerText].join("\n");
    });
    return (login ? "" : page.url()+"\n") + summary.slice(a.offset||0,(a.offset||0)+3300);
}

(async()=>{
    try {
        for await (const line of rl.createInterface({input:process.stdin})) {
            try { console.log(JSON.stringify({result:await act(JSON.parse(line))})); }
            catch(err) {console.log(JSON.stringify({error:login?"Error en sesión privada":String(err).slice(0,460)}));}
        }
    } finally { if(browser) await browser.close(); }
})();
