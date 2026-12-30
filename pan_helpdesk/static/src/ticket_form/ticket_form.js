import { registry } from "@web/core/registry";
import { FormRenderer } from "@web/views/form/form_renderer";
import { formView } from "@web/views/form/form_view";
import { StatusBarButtons } from "@web/views/form/status_bar_buttons/status_bar_buttons";

// Every app next to Helpdesk adds a button. More than these and the stages do not fit.
const MOST = 3;

export class TicketButtons extends StatusBarButtons {
    static template = "pan_helpdesk.TicketButtons";

    get loose() {
        const names = this.visibleSlotNames;
        return names.length > MOST ? names.slice(0, MOST - 1) : names;
    }

    get others() {
        return this.visibleSlotNames.slice(this.loose.length);
    }
}

export class TicketFormRenderer extends FormRenderer {
    static components = { ...FormRenderer.components, StatusBarButtons: TicketButtons };
}

registry.category("views").add("pan_helpdesk_ticket_form", {
    ...formView,
    Renderer: TicketFormRenderer,
});
