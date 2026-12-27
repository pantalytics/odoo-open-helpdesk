import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

registry.category("website.form_editor_actions").add("pan_create_ticket", {
    formFields: [
        {
            type: "char",
            required: true,
            name: "partner_name",
            fillWith: "name",
            string: _t("Your Name"),
        },
        {
            type: "email",
            modelRequired: true,
            name: "partner_email",
            fillWith: "email",
            string: _t("Your Email"),
        },
        {
            type: "char",
            modelRequired: true,
            name: "name",
            string: _t("Subject"),
        },
        {
            type: "text",
            required: true,
            name: "description",
            string: _t("Your Question"),
        },
        {
            type: "binary",
            custom: true,
            name: _t("Attachments"),
        },
    ],
    fields: [
        {
            name: "team_id",
            type: "many2one",
            relation: "helpdesk.ticket.team",
            domain: [["is_published", "=", true]],
            string: _t("Helpdesk Team"),
            title: _t("The team that gets the tickets."),
        },
    ],
    successPage: "/helpdesk/thank-you",
});
