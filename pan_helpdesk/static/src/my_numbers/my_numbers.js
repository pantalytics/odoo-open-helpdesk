import { Component, onWillStart, useState } from "@odoo/owl";
import { HelpdeskKanbanViewRenderer } from "@helpdesk_mgmt/views/helpdesk_dashboard/helpdesk_team_kanban_view.esm";
import { formatFloat, formatInteger } from "@web/views/fields/formatters";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

/** The user's own results against their targets, above the teams on the dashboard. */
export class HelpdeskMyNumbers extends Component {
    static template = "pan_helpdesk.MyNumbers";
    static props = {};

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ periods: [], listView: false });
        this.measures = [
            { name: "closed", label: _t("Tickets closed") },
            { name: "sla", label: _t("SLA success rate") },
            { name: "rating", label: _t("Average rating") },
        ];
        onWillStart(() => this.load());
    }

    async load() {
        const numbers = await this.orm.call("res.users", "pan_helpdesk_numbers");
        this.state.periods = numbers ? numbers.periods : [];
        this.state.listView = numbers && numbers.list_view;
    }

    format(measure, value) {
        if (measure === "sla") {
            return `${formatInteger(value)}%`;
        }
        return measure === "rating"
            ? formatFloat(value, { digits: [16, 1] })
            : formatInteger(value);
    }

    color({ value, target }) {
        if (!target || value === null) {
            return "text-body";
        }
        return value >= target ? "text-success" : "text-warning-emphasis";
    }

    openTickets(period, measure) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: `${measure.label}: ${period.label}`,
            res_model: "helpdesk.ticket",
            domain: period[measure.name].domain,
            views: [
                [this.state.listView, "list"],
                [false, "kanban"],
                [false, "form"],
            ],
        });
    }

    async openTargets() {
        const action = await this.orm.call("res.users", "action_get");
        action.res_id = user.userId;
        await this.action.doAction(action, { onClose: () => this.load() });
    }
}

HelpdeskKanbanViewRenderer.components = {
    ...HelpdeskKanbanViewRenderer.components,
    HelpdeskMyNumbers,
};
