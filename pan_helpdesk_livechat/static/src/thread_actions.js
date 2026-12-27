import { LivechatCommandDialog } from "@im_livechat/core/common/livechat_command_dialog";
import { registerThreadAction } from "@mail/core/common/thread_actions";
import { _t } from "@web/core/l10n/translation";
import { usePopover } from "@web/core/popover/popover_hook";

// Odoo runs the command on every click, and a double click made two tickets.
class CreateTicketDialog extends LivechatCommandDialog {
    executeCommand() {
        if (!this.done) {
            this.done = true;
            super.executeCommand();
        }
    }
}

const ID = "pan-create-ticket";

registerThreadAction(ID, {
    actionPanelComponent: CreateTicketDialog,
    actionPanelComponentProps: ({ action }) => ({
        close: () => action.close(),
        commandName: "ticket",
        icon: "fa fa-life-ring",
        placeholderText: _t("e.g. The printer does not start"),
        title: _t("Create Ticket"),
    }),
    close: ({ action }) => action.popover?.close(),
    condition: ({ owner, store, thread }) =>
        thread?.channel_type === "livechat" &&
        store.pan_can_create_ticket &&
        !owner.isDiscussSidebarChannelActions,
    icon: "fa fa-life-ring",
    name: _t("Create Ticket"),
    open({ owner, thread }) {
        // No popover, and no root, in a chat window: that shows the panel itself.
        this.popover?.open(owner.root.el.querySelector(`[name="${ID}"]`), {
            thread,
            ...this.actionPanelComponentProps,
        });
    },
    panelOuterClass: "bg-100",
    sequence: 12,
    sequenceGroup: 25,
    setup({ owner }) {
        if (!owner.env.inChatWindow) {
            this.popover = usePopover(CreateTicketDialog, {
                onClose: () => this.close(),
                popoverClass: this.panelOuterClass,
            });
        }
    },
    toggle: true,
});
