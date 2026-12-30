// Copyright 2026 Pantalytics
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
// Shared by the end-to-end checks: sessions over HTTP, a browser, pass/fail lines.
const {chromium} = require("playwright");
const BASE = process.env.BASE || "http://127.0.0.1:8122";
const DB = process.env.DB || "helpdesk";
const RUN = process.env.RUN || Date.now().toString(36);

class Session {
    constructor() {
        this.cookies = {};
    }
    async fetch(path, options = {}) {
        const cookie = Object.entries(this.cookies).map(([k, v]) => `${k}=${v}`).join("; ");
        const url = path.startsWith("http") ? path : BASE + path;
        const headers = {cookie, ...(options.headers || {})};
        const res = await fetch(url, {redirect: "manual", ...options, headers});
        for (const line of res.headers.getSetCookie()) {
            const [pair] = line.split(";");
            const at = pair.indexOf("=");
            this.cookies[pair.slice(0, at)] = pair.slice(at + 1);
        }
        return res;
    }
    async json(path, params) {
        const res = await this.fetch(path, {
            method: "POST",
            headers: {"content-type": "application/json"},
            body: JSON.stringify({jsonrpc: "2.0", method: "call", params}),
        });
        const body = await res.json();
        if (body.error) {
            throw new Error(body.error.data?.message || body.error.message);
        }
        return body.result;
    }
    call(model, method, args = [], kwargs = {}) {
        return this.json(`/web/dataset/call_kw/${model}/${method}`, {model, method, args, kwargs});
    }
    async create(model, vals) {
        return (await this.call(model, "create", [[vals]]))[0];
    }
    async get(model, id, field) {
        return (await this.call(model, "read", [[id], [field]]))[0][field];
    }
    count(model, domain) {
        return this.call(model, "search_count", [domain]);
    }
    // The id behind an xml id.
    async ref(xmlid) {
        const [module, name] = xmlid.split(".");
        const domain = [["module", "=", module], ["name", "=", name]];
        const found = await this.call("ir.model.data", "search_read", [domain, ["res_id"]]);
        return found[0].res_id;
    }
    async login(login, password = login) {
        await this.fetch("/web/login");
        await this.json("/web/session/authenticate", {db: DB, login, password});
        return this;
    }
}

const results = [];
async function check(id, what, test) {
    let said = false;
    try {
        said = await test();
    } catch (error) {
        said = String(error.message || error).split("\n")[0];
    }
    const ok = said === true || said === undefined;
    results.push(ok);
    const why = ok ? "" : ` | ${JSON.stringify(said)?.slice(0, 300)}`;
    console.log(`${ok ? "PASS" : "FAIL"} ${id} ${what}${why}`);
}
function done() {
    const failed = results.filter((ok) => !ok).length;
    console.log(`${results.length - failed} passed, ${failed} failed`);
    process.exitCode = failed ? 1 : 0;
}

// One browser, a clean session per person. phone: 390 pixels wide.
let browser = null;
async function open(login, {password = login, phone = false} = {}) {
    browser ||= await chromium.launch();
    const size = phone ? {width: 390, height: 844} : {width: 1440, height: 900};
    const context = await browser.newContext({viewport: size, hasTouch: phone, isMobile: phone});
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(String(error).slice(0, 200)));
    page.on("response", (r) => r.status() >= 500 && errors.push(`${r.status()} ${r.url()}`));
    page.setDefaultTimeout(15000);
    if (login) {
        await page.goto(`${BASE}/web/login`);
        await page.fill("#login", login);
        await page.fill("#password", password);
        await page.click(".oe_login_form button[type=submit]");
        await page.waitForURL((url) => !url.pathname.startsWith("/web/login"));
    }
    const settle = async (ms = 300) => {
        await page.waitForLoadState("networkidle", {timeout: 2500}).catch(() => {});
        await page.waitForTimeout(ms);
    };
    const go = async (path) => {
        await page.goto(`${BASE}/${path}`);
        await settle();
    };
    const dialog = () => page.locator(".modal-dialog:visible").last();
    return {context, page, errors, settle, go, dialog, close: () => context.close()};
}
const quit = async () => browser && browser.close();

module.exports = {BASE, RUN, Session, check, done, open, quit};
