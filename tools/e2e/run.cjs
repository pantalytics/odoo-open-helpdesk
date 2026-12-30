// Copyright 2026 Pantalytics
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
// The helpdesk as people use it, and as they break it. Makes its own data (names end in
// RUN) as admin/admin and leaves it there: run it on a database you can throw away.
//   BASE=http://127.0.0.1:8122 DB=helpdesk node tools/e2e/run.cjs
const {BASE, RUN, Session, check, done, open, quit} = require("./lib.cjs");
const T = "helpdesk.ticket";
const ODD = `<b>Bold</b><img src=x onerror=window.hacked=1> 🔥 שלום ${RUN}`;

async function data() {
    const admin = await new Session().login("admin");
    const user = (login, group, extra) =>
        admin.create("res.users", {
            name: `${login} ${RUN}`,
            login: `${login}-${RUN}`,
            password: `${login}-${RUN}`,
            email: `${login}-${RUN}@example.com`,
            group_ids: [[6, 0, [group]]],
            ...extra,
        });
    const portal = await admin.ref("base.group_portal");
    const d = {admin, stage: {}};
    for (const name of ["new", "in_progress", "awaiting", "done"]) {
        d.stage[name] = await admin.ref(`helpdesk_mgmt.helpdesk_ticket_stage_${name}`);
    }
    d.agent = await user("agent", await admin.ref("helpdesk_mgmt.group_helpdesk_user"));
    d.one = await user("one", portal);
    d.two = await user("two", portal);
    d.partner = {
        one: (await admin.get("res.users", d.one, "partner_id"))[0],
        two: (await admin.get("res.users", d.two, "partner_id"))[0],
    };
    d.calendar = await admin.create("resource.calendar", {name: `Hours ${RUN}`});
    d.team = await admin.create("helpdesk.ticket.team", {
        name: `Team ${RUN}`,
        sequence: 0,
        use_sla: true,
        resource_calendar_id: d.calendar,
        user_ids: [[6, 0, [d.agent]]],
    });
    await admin.create("helpdesk.sla", {
        name: `Answer ${RUN}`,
        team_ids: [[6, 0, [d.team]]],
        stage_id: d.stage.in_progress,
        hours: 4,
    });
    const lang = await admin.ref("base.lang_nl");
    const install = await admin.create("base.language.install", {lang_ids: [[6, 0, [lang]]]});
    await admin.call("base.language.install", "lang_install", [[install]]);
    if (await admin.count("ir.model", [["model", "=", "website"]])) {
        const sites = await admin.call("website", "search", [[]]);
        await admin.call("website", "write", [sites, {language_ids: [[4, lang]]}]);
        d.website = true;
    }
    d.ticket = (name, values = {}) =>
        admin.create(T, {
            name: `${name} ${RUN}`,
            description: "<p>Please help.</p>",
            team_id: d.team,
            partner_id: d.partner.one,
            ...values,
        });
    d.named = (name) => admin.count(T, [["name", "=", name]]);
    return d;
}

// Who does not see what: another company, another language, somebody without an account.
async function others(d) {
    const company = await d.admin.create("res.company", {name: `Second ${RUN}`});
    const group = await d.admin.ref("helpdesk_mgmt.group_helpdesk_user");
    await d.admin.create("res.users", {
        name: `else ${RUN}`,
        login: `else-${RUN}`,
        password: `else-${RUN}`,
        lang: "nl_NL",
        company_id: company,
        company_ids: [[6, 0, [company]]],
        group_ids: [[6, 0, [group]]],
    });
    const mine = await d.admin.get("res.users", (await d.admin.call("res.users", "search", [[["login", "=", "admin"]]]))[0], "company_id");
    await d.admin.call("helpdesk.ticket.team", "write", [[d.team], {company_id: mine[0]}]);
    const id = await d.ticket("Of the first");
    const u = await open(`else-${RUN}`);
    await check("O01", "an agent of another company, in Dutch: the queue without that ticket", async () => {
        await u.go("odoo/helpdesk-queue");
        await u.page.waitForSelector(".o_list_view"); // the first page in a new language is slow
        const text = await u.page.innerText("body");
        return !text.includes(`Of the first ${RUN}`);
    });
    await check("O02", "nor through its address", async () => {
        await u.go(`odoo/helpdesk-queue/${id}`);
        return !(await u.page.innerText("body")).includes(`Of the first ${RUN}`);
    });
    await check("O03", "and a new ticket there works", async () => {
        await u.go("odoo/helpdesk-queue/new");
        await u.page.locator(".o_field_widget[name=name] input, .o_field_widget[name=name] textarea").fill(`Tweede ${RUN}`);
        await u.page.locator(".o_field_widget[name=description] .odoo-editor-editable").fill("Hallo");
        await u.page.click(".o_form_button_save");
        await u.settle();
        const found = await d.admin.count(T, [["name", "=", `Tweede ${RUN}`]]);
        return found === 1 || found;
    });
    await u.close();

    const rated = await d.ticket("Rated", {user_id: d.agent});
    const stage = await d.admin.create("helpdesk.ticket.stage", {
        name: `Rate ${RUN}`,
        team_ids: [[6, 0, [d.team]]],
        rating_mail_template_id: await d.admin.ref("helpdesk_mgmt_rating.rating_ticket_email_template"),
    });
    await d.admin.call(T, "write", [[rated], {stage_id: stage}]);
    const [rating] = await d.admin.call("rating.rating", "search_read", [[["res_model", "=", T], ["res_id", "=", rated]], ["access_token"]]);
    const v = await open(null, {phone: true});
    const rate = async (value, text) => {
        await v.go(`rate/${rating.access_token}/${value}`);
        await v.page.fill("textarea[name=feedback]", text);
        await v.page.locator("form:has(textarea[name=feedback]) button[type=submit]").click();
        await v.settle();
    };
    const given = () => d.admin.call("rating.rating", "search_read", [[["res_model", "=", T], ["res_id", "=", rated]], ["rating", "feedback"]]);
    await check("O04", "rating by the link, without an account", async () => {
        await rate(5, "Quick");
        const all = await given();
        return (all.length === 1 && all[0].rating === 5) || all;
    });
    await check("O05", "the link again: the second thought counts, still one rating", async () => {
        await rate(1, "Broken again");
        const all = await given();
        return (all.length === 1 && all[0].rating === 1 && all[0].feedback.includes("again")) || all;
    });
    await v.close();
}

async function agent(d) {
    const u = await open(`agent-${RUN}`);
    const {page} = u;
    const title = page.locator(".o_field_widget[name=name] input, .o_field_widget[name=name] textarea");
    const save = page.locator(".o_form_button_save");
    const ticket = async (id) => u.go(`odoo/helpdesk-queue/${id}`);

    await check("A01", "the app opens on the queue", async () => {
        await u.go("odoo/helpdesk-queue");
        return page.locator(".o_list_view").isVisible();
    });
    await check("A02", "a new ticket is there with title and description, in the own team", async () => {
        await page.click(".o_list_button_add");
        await title.fill(`By phone ${RUN}`);
        await page.locator(".o_field_widget[name=description] .odoo-editor-editable").fill("Rang.");
        await save.dblclick();
        await u.settle();
        const found = await d.admin.call(T, "search_read", [[["name", "=", `By phone ${RUN}`]], ["team_id"]]);
        return found.length === 1 && found[0].team_id[0] === d.team;
    });
    await check("A03", "saving without a title says so and saves nothing", async () => {
        const before = await d.admin.count(T, []);
        await u.go("odoo/helpdesk-queue/new");
        await page.locator(".o_field_widget[name=partner_name] input").fill("Nobody");
        await save.click();
        await page.waitForSelector(".o_notification, .o_field_invalid");
        return (await d.admin.count(T, [])) === before;
    });
    await check("A04", "back with half a ticket: asked, and nothing is left behind", async () => {
        await u.go("odoo/helpdesk-queue");
        await page.click(".o_list_button_add");
        await page.locator(".o_field_widget[name=partner_name] input").fill("Half");
        await page.locator(".o_back_button, .breadcrumb-item a").first().click();
        await u.settle();
        return (await d.admin.count(T, [["partner_name", "=", "Half"]])) === 0;
    });
    await check("A05", "HTML, emoji and right-to-left in a title are text", async () => {
        await ticket(await d.ticket(ODD, {name: ODD}));
        return (await title.inputValue()) === ODD && !(await page.evaluate(() => window.hacked));
    });
    await check("A06", "a reply moves New to In Progress, on the screen too", async () => {
        const id = await d.ticket("Reply");
        await ticket(id);
        await page.click(".o-mail-Chatter-sendMessage");
        const composer = page.locator(".o-mail-Composer-input:not(.o-mail-Composer-fake), .o-mail-Composer .odoo-editor-editable");
        await composer.first().fill("We are on it.");
        await page.click(".o-mail-Composer-send");
        await u.settle(1500);
        const stage = await d.admin.get(T, id, "stage_id");
        const shown = await page.locator(".o_statusbar_status .o_arrow_button_current").innerText();
        return (stage[0] === d.stage.in_progress && shown.includes("In Progress")) || [stage, shown];
    });
    await check("A07", "a late ticket is red in the queue and says so in the form", async () => {
        const id = await d.ticket("Late", {priority: "3"});
        const [line] = await d.admin.call(T, "read", [[id], ["ticket_sla_ids"]]);
        await d.admin.call("helpdesk.ticket.sla", "write", [line.ticket_sla_ids, {state: "expired"}]);
        await u.go("odoo/helpdesk-queue");
        const row = page.locator(".o_data_row", {hasText: `Late ${RUN}`});
        const badge = await row.locator("td[name=pan_sla_status]").innerText();
        await row.locator("td[name=name]").click();
        const alert = await page.locator(".alert-danger").innerText();
        return (badge.includes("Breached") && alert.includes("past its SLA")) || [badge, alert];
    });
    const merge = async (names) => {
        await u.go("odoo/helpdesk-queue");
        for (const name of names) {
            await page.locator(".o_data_row", {hasText: `${name} ${RUN}`}).locator("input").check();
        }
        await page.locator(".o_cp_action_menus button", {hasText: "Actions"}).click();
        await page.locator(".o-dropdown-item, .o_menu_item", {hasText: "Merge Helpdesk Tickets"}).click();
        await u.dialog().waitFor();
    };
    await check("A08", "merging one ticket with itself is refused in words", async () => {
        const id = await d.ticket("Alone");
        await merge(["Alone"]);
        await u.dialog().getByText("Merge Tickets", {exact: true}).last().click();
        await page.getByText("at least two").waitFor();
        return (await d.admin.get(T, id, "active")) === true;
    });
    await check("A09", "Esc in the merge dialog merges nothing; then merging does, once", async () => {
        const [a, b] = [await d.ticket("MergeA"), await d.ticket("MergeB")];
        d.merged = {a, b};
        await merge(["MergeA", "MergeB"]);
        await page.keyboard.press("Escape");
        await u.settle();
        if (await page.locator(".modal-dialog").count()) return "still open";
        if (!(await d.admin.get(T, b, "active"))) return "merged";
        await merge(["MergeA", "MergeB"]);
        await u.dialog().locator("button[name=merge_tickets]").dblclick();
        await u.settle(1500);
        const old = await d.admin.call(T, "search_read", [[["id", "in", [a, b]], ["active", "=", false]], ["pan_merged_into_id"]]);
        const kept = old.length === 1 && [a, b].find((id) => id !== old[0].id);
        d.merged = {gone: old[0]?.id, kept};
        const notes = await d.admin.count("mail.message", [["res_id", "=", kept], ["model", "=", T], ["body", "ilike", "Merged with"]]);
        return (old.length === 1 && old[0].pan_merged_into_id[0] === kept && notes === 1) || [old, notes];
    });
    await check("A10", "two tabs on one ticket: both changes are kept", async () => {
        const id = await d.ticket("Tabs");
        const other = await u.context.newPage();
        await ticket(id);
        await other.goto(`${BASE}/odoo/helpdesk-queue/${id}`);
        const phone = other.locator(".o_field_widget[name=pan_partner_phone] input");
        await phone.fill("+31 10 000 0000");
        await title.fill(`Tabs changed ${RUN}`);
        await save.click();
        await u.settle();
        // Odoo saves a tab by itself when it goes to the background.
        const second = other.locator(".o_form_button_save");
        if (await second.isVisible()) await second.click();
        await other.waitForTimeout(1000);
        await other.close();
        const [now] = await d.admin.call(T, "read", [[id], ["name", "pan_partner_phone"]]);
        return (now.name === `Tabs changed ${RUN}` && now.pan_partner_phone.includes("10 000")) || now;
    });
    await check("A11", "no network while saving: said, and saved when it is back", async () => {
        const id = await d.ticket("Offline");
        await ticket(id);
        await title.fill(`Online again ${RUN}`);
        await u.context.setOffline(true);
        await save.click().catch(() => {});
        await page.waitForTimeout(1500);
        const kept = await title.inputValue();
        const before = await d.admin.get(T, id, "name");
        await u.context.setOffline(false);
        await page.waitForTimeout(3000);
        if (await page.locator(".modal-dialog").count()) await page.keyboard.press("Escape");
        if (await save.isVisible()) await save.click();
        await u.settle(1000);
        const after = await d.admin.get(T, id, "name");
        return (kept === after && before !== after) || [kept, before, after];
    });
    await check("A12", "a ticket deleted under your feet: said in words", async () => {
        const id = await d.ticket("Gone");
        await ticket(id);
        await d.admin.call(T, "unlink", [[id]]);
        await title.fill(`Too late ${RUN}`);
        await save.click();
        const said = page.locator(".modal-dialog, .o_notification").first();
        await said.waitFor();
        return /deleted|exist|Missing/i.test(await said.innerText()) || said.innerText();
    });
    await check("A13", "the ticket on a phone: title, stage and chatter, no sideways scroll", async () => {
        const phone = await open(`agent-${RUN}`, {phone: true});
        await phone.go(`odoo/helpdesk-queue/${await d.ticket("Phone")}`);
        const wide = await phone.page.evaluate(() => document.documentElement.scrollWidth);
        const shown = await phone.page.locator(".o_field_widget[name=name]").first().isVisible();
        await phone.close();
        return (wide <= 390 && shown) || wide;
    });
    await check("A14", "an agent sets up nothing: no Configuration menu", async () => {
        await u.go("odoo/helpdesk-queue");
        return (await page.locator(".o_menu_sections", {hasText: "Configuration"}).count()) === 0;
    });
    await check("A16", "a caller, a title and Save: nothing else is asked", async () => {
        await u.go("odoo/helpdesk-queue/new");
        await title.fill(`On the phone ${RUN}`);
        await save.dblclick();
        await u.settle(1000);
        const found = await d.named(`On the phone ${RUN}`);
        return found === 1 || found;
    });
    await check("A15", "every screen of an agent opened without an error", () => u.errors.length === 0 || u.errors);
    await u.close();
}

async function manager(d) {
    const u = await open("admin");
    const {page} = u;
    const save = page.locator(".o_form_button_save");
    await check("M01", "a new SLA with only a name and a stage has time", async () => {
        await u.go("odoo/helpdesk-sla/new");
        return (await page.locator(".o_field_widget[name=hours] input").inputValue()) === "8";
    });
    const cannotDelete = async (path) => {
        await u.go(path);
        await page.locator(".o_cp_action_menus button").first().click();
        await page.locator(".o-dropdown-item, .o_menu_item", {hasText: "Delete"}).click();
        await u.dialog().locator("button", {hasText: "Delete"}).click();
        await page.waitForTimeout(1500);
        const text = await u.dialog().innerText();
        return /cannot be completed|requires|another model/i.test(text) || text;
    };
    await check("M02", "working hours a team uses are not deleted, and it says why", async () => {
        const action = await d.admin.ref("resource.action_resource_calendar_form");
        return cannotDelete(`odoo/action-${action}/${d.calendar}`);
    });
    await check("M03", "a stage with tickets in it is not deleted, and it says why", async () => {
        const stage = await d.admin.create("helpdesk.ticket.stage", {name: `Used ${RUN}`, team_ids: [[6, 0, [d.team]]], sequence: 3});
        await d.ticket("In a stage", {stage_id: stage});
        const action = await d.admin.ref("helpdesk_mgmt.helpdesk_ticket_stage_action");
        return cannotDelete(`odoo/action-${action}/${stage}`);
    });
    await check("M04", "SLAs without working hours: refused in words", async () => {
        const team = await d.admin.create("helpdesk.ticket.team", {name: `Bare ${RUN}`});
        await u.go(`odoo/helpdesk-teams/${team}`);
        await page.locator(".o_field_widget[name=use_sla] input").check();
        await page.locator(".o_field_widget[name=resource_calendar_id] input").fill("");
        await page.keyboard.press("Tab");
        await save.click();
        await page.waitForSelector(".o_notification, .modal-dialog, .o_field_invalid");
        return (await d.admin.get("helpdesk.ticket.team", team, "use_sla")) === false;
    });
    await check("M05", "hiding a team from customers takes away its place in the form", async () => {
        await u.go(`odoo/helpdesk-teams/${d.team}`);
        await page.locator(".o_field_widget[name=pan_portal_visible] input").uncheck();
        await page.locator(".o_field_widget[name=show_in_portal]").waitFor({state: "detached", timeout: 5000});
        await page.click(".o_form_button_cancel"); // leaving the page would save it
        return true;
    });
    for (const [id, what, path] of [
        ["M06", "the dashboard", "odoo/helpdesk-dashboard"],
        ["M07", "the settings", "odoo/settings#helpdesk_mgmt"],
        ["M08", "the teams", "odoo/helpdesk-teams"],
        ["M09", "the SLAs", "odoo/helpdesk-sla"],
    ]) {
        await check(id, `${what} opens`, async () => {
            await u.go(path);
            const wrong = await page.locator(".o_error_dialog").count();
            return (!wrong && !u.errors.length) || u.errors;
        });
    }
    await check("M10", "the SLA report opens", async () => {
        const action = await d.admin.ref("helpdesk_mgmt_sla.helpdesk_sla_report_act_window");
        await u.go(`odoo/action-${action}`);
        return page.locator(".o_pivot_view, .o_view_nocontent").first().isVisible();
    });
    await u.close();
}

async function customer(d) {
    const u = await open(`one-${RUN}`, {phone: true});
    const {page} = u;
    const send = async (subject, text = "Please help.") => {
        await u.go("new/ticket");
        await page.fill("input[name=subject]", subject);
        await page.fill("textarea[name=description]", text);
    };
    const button = page.locator("form[action='/submitted/ticket'] button[type=submit]");
    await check("P01", "a double click on Submit makes one ticket", async () => {
        await send(`Portal ${RUN}`);
        await button.dblclick();
        await page.waitForURL(/my\/ticket\/\d+/);
        d.portal = Number(page.url().match(/ticket\/(\d+)/)[1]);
        return (await d.named(`Portal ${RUN}`)) === 1;
    });
    await check("P02", "refreshing the ticket makes no second one", async () => {
        await page.reload();
        return (await d.named(`Portal ${RUN}`)) === 1;
    });
    await check("P03", "the ticket fits a phone and shows its number", async () => {
        const number = await d.admin.get(T, d.portal, "number");
        const wide = await page.evaluate(() => document.documentElement.scrollWidth);
        return ((await page.innerText("body")).includes(number) && wide <= 390) || wide;
    });
    await check("P04", "an empty form is not sent", async () => {
        await u.go("new/ticket");
        await button.click();
        return page.url().endsWith("/new/ticket");
    });
    await check("P05", "a subject of spaces gets a name", async () => {
        await send("    ", `Spaces ${RUN}`);
        await button.click();
        await page.waitForURL(/my\/ticket\/\d+/);
        const id = Number(page.url().match(/ticket\/(\d+)/)[1]);
        return (await d.admin.get(T, id, "name")) === "No Subject";
    });
    await check("P06", "HTML in a subject and a text is text", async () => {
        await send(ODD, ODD);
        await button.click();
        await page.waitForURL(/my\/ticket\/\d+/);
        await u.settle();
        const shown = await page.innerText("body");
        return shown.includes("<b>Bold</b>") && !(await page.evaluate(() => window.hacked));
    });
    await check("P07", "files: empty, odd name, and two at a time", async () => {
        await send(`Files ${RUN}`);
        await page.setInputFiles("input[name=attachment]", [
            {name: "empty.txt", mimeType: "text/plain", buffer: Buffer.alloc(0)},
            {name: "é<b> 🔥.png", mimeType: "image/png", buffer: Buffer.from("not a picture")},
        ]);
        await button.click();
        await page.waitForURL(/my\/ticket\/\d+/);
        const id = Number(page.url().match(/ticket\/(\d+)/)[1]);
        return (await d.admin.count("ir.attachment", [["res_model", "=", T], ["res_id", "=", id]])) === 2;
    });
    await check("P08", "another customer's ticket by its number: not shown, not closed", async () => {
        const secret = await d.ticket("Secret", {partner_id: d.partner.two});
        await u.go(`my/ticket/${secret}`);
        if ((await page.innerText("body")).includes(`Secret ${RUN}`)) return "shown";
        await u.go(`ticket/close?ticket_id=${secret}&stage_id=${d.stage.done}`);
        return (await d.admin.get(T, secret, "stage_id"))[0] === d.stage.new;
    });
    await check("P09", "a typed address gives a page, no server error", async () => {
        for (const path of ["ticket/close", "ticket/close?ticket_id=x&stage_id=y", "my/ticket/99999999"]) {
            const answer = await page.goto(`${BASE}/${path}`);
            if (answer.status() >= 500) return path;
        }
        return true;
    });
    await check("P10", "closing, and after reopening the button to close is back", async () => {
        const close = page.locator("form[action='/ticket/close'] button", {hasText: "My question is solved"});
        await u.go(`my/ticket/${d.portal}`);
        await close.click();
        await u.settle();
        if ((await d.admin.get(T, d.portal, "stage_id"))[0] !== d.stage.done) return "not closed";
        if (await close.count()) return "closed, and the button is still there";
        await d.admin.call(T, "write", [[d.portal], {stage_id: d.stage.in_progress}]);
        await page.reload();
        return close.isVisible();
    });
    await check("P11", "the link to a merged ticket opens the one it became", async () => {
        await u.go(`my/ticket/${d.merged.gone}`);
        return page.url().includes(`/my/ticket/${d.merged.kept}`) || page.url();
    });
    await check("P12", "a message on the portal reaches the ticket once", async () => {
        await u.go(`my/ticket/${d.portal}`);
        const box = page.locator("#chatterRoot, .o_portal_chatter").first();
        await box.scrollIntoViewIfNeeded();
        await page.locator(".o-mail-Composer-input:not(.o-mail-Composer-fake)").first().fill(`Extra ${RUN}`);
        await page.locator(".o-mail-Composer-send").first().dblclick();
        await u.settle(1000);
        const found = await d.admin.count("mail.message", [["res_id", "=", d.portal], ["model", "=", T], ["body", "ilike", `Extra ${RUN}`]]);
        return found === 1 || found;
    });
    await check("P14", "withdrawing asks first, and Go back leaves the ticket as it was", async () => {
        await u.go(`my/ticket/${d.portal}`);
        await page.getByRole("button", {name: "Withdraw my question"}).first().click();
        await u.dialog().getByText("Go back").click();
        await u.settle(600);
        const kept = (await d.admin.get(T, d.portal, "stage_id"))[0];
        await page.getByRole("button", {name: "Withdraw my question"}).first().click();
        await u.dialog().getByRole("button", {name: "Withdraw my question"}).click();
        await u.settle(600);
        const after = (await d.admin.get(T, d.portal, "stage_id"))[1];
        return (kept === d.stage.in_progress && after === "Cancelled") || [kept, after];
    });
    await check("P15", "the page of a ticket in Dutch", async () => {
        const id = await d.ticket("Dutch");
        await u.context.addCookies([{name: "frontend_lang", value: "nl_NL", url: BASE}]);
        await u.go(`${d.website ? "nl/" : ""}my/ticket/${id}`);
        const buttons = (await page.locator("form[action='/ticket/close'] button, [data-bs-toggle=modal]").allInnerTexts()).join("|");
        await u.context.clearCookies({name: "frontend_lang"});
        const good = buttons.includes("Mijn vraag is opgelost") && buttons.includes("Mijn vraag intrekken");
        return (good && !/Done|Cancelled|question/.test(buttons)) || buttons;
    });
    await check("P13", "no script error on any of these pages", () => u.errors.length === 0 || u.errors);
    await u.close();
}

(async () => {
    const d = await data();
    await agent(d);
    await manager(d);
    await customer(d);
    await others(d);
    await quit();
    done();
})();
