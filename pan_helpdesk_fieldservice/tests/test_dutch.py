# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.addons.pan_helpdesk.tests.bridge_dutch import BridgeDutch
from odoo.tests.common import tagged


@tagged("post_install", "-at_install")
class TestDutch(BridgeDutch):
    module = "pan_helpdesk_fieldservice"
    oca = ("helpdesk_mgmt_fieldservice",)
