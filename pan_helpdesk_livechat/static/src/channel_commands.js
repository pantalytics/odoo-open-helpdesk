import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

registry.category("discuss.channel_commands").add("ticket", {
    channel_types: ["livechat"],
    condition: ({ store }) => store.has_access_livechat && store.pan_can_create_ticket,
    help: _t("Create a new ticket (/ticket ticket title)"),
    methodName: "execute_command_ticket",
});
