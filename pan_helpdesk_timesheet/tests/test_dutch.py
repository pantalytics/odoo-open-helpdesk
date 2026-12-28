# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_helpdesk.tests.bridge_dutch import BridgeDutch
from odoo.tests.common import tagged


@tagged("post_install", "-at_install")
class TestDutch(BridgeDutch):
    module = "pan_helpdesk_timesheet"
    oca = (
        "helpdesk_mgmt_timesheet",
        "helpdesk_mgmt_timesheet_sale",
        "helpdesk_mgmt_sale",
    )
