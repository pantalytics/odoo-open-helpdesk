# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.fields import Domain

# (xml id, name, priority, working hours to a first response, and to a solution)
SLAS = [
    ("very_high", "Very high", "3", 1, 4),
    ("high", "High", "2", 4, 8),
    ("medium", "Medium", "1", 8, 24),
    ("low", "Low", "0", 8, 40),
]


def post_init_hook(env):
    # The companies there already got OCA's default, see models/res_company.py.
    companies = env["res.company"].with_context(active_test=False).search([])
    companies.helpdesk_mgmt_ticket_auto_assign = False
    announce_old_breaches(env)
    keep_old_inactive_warnings(env)
    everything = {"active_test": False}
    if not any(
        env[model].with_context(**everything).search_count([], limit=1)
        for model in ("helpdesk.ticket.team", "helpdesk.ticket")
    ):
        first_setup(env)


def uninstall_hook(env):
    """The team, its address and its SLAs are the company's by now: they stay, and
    mail to the team still becomes a ticket."""
    names = ["team_support", "team_support_mail_alias"]  # Odoo names the alias
    for xml_id, *_rest in SLAS:
        names += [f"sla_{xml_id}_response", f"sla_{xml_id}_resolution"]
    env["ir.model.data"].search(
        [("module", "=", "pan_helpdesk"), ("name", "in", names)]
    ).unlink()


def announce_old_breaches(env):
    """What was late or nearly late before this module is no news: no warnings."""
    now = fields.Datetime.now()
    Line = env["helpdesk.ticket.sla"].with_context(active_test=False)
    late = Domain("state", "=", "expired") | (
        Domain("state", "=", "in_progress") & Domain("deadline", "<", now)
    )
    Line.search(late).write({"pan_warned": True, "pan_breach_notified": True})
    Line.search([("pan_warning_date", "<=", now)]).write({"pan_warned": True})


def keep_old_inactive_warnings(env):
    """The job warned on one calendar day and did not write that down. A ticket that
    was past that day when it last ran has had its warning."""
    cron = env.ref(
        "helpdesk_ticket_close_inactive.ir_cron_close_inactive_tickets",
        raise_if_not_found=False,
    )
    if not cron or not cron.lastcall:
        return
    teams = env["helpdesk.ticket.team"].search([("close_inactive_tickets", "=", True)])
    for team in teams:
        days = timedelta(days=team.inactive_tickets_day_limit_warning)
        if not days:
            continue
        tickets = env["helpdesk.ticket"].search(
            [
                ("team_id", "=", team.id),
                ("stage_id", "in", team.ticket_stage_ids.ids),
                ("pan_inactive_warned_date", "=", False),
                ("last_stage_update", "<=", cron.lastcall - days + timedelta(days=1)),
            ]
        )
        for ticket in tickets:
            day = ticket.last_stage_update.date() + days
            if day <= cron.lastcall.date():
                ticket.pan_inactive_warned_date = datetime.combine(
                    day, cron.lastcall.time()
                )


def first_setup(env):
    """One team with an address, and SLAs per priority on its working hours.

    Made here and not in a data file: an upgrade must not need, or bring back,
    what somebody deleted. A stage that is gone leaves its SLAs out.
    """

    def stage(name):
        return (
            env.ref(
                f"helpdesk_mgmt.helpdesk_ticket_stage_{name}", raise_if_not_found=False
            )
            or env["helpdesk.ticket.stage"].browse()
        )

    def make(model, xml_id, values):
        data = {"xml_id": f"pan_helpdesk.{xml_id}", "values": values, "noupdate": True}
        return env[model]._load_records([data])

    new, progress = stage("new"), stage("in_progress")
    awaiting, done = stage("awaiting"), stage("done")
    admin = env.ref("base.user_admin")
    team = make(
        "helpdesk.ticket.team",
        "team_support",
        {
            "name": "Support",
            "sequence": 1,
            "company_id": False,  # a customer of any company finds a team
            "use_sla": bool(env.company.resource_calendar_id),
            # The customer writes on a ticket that waits or is closed: back to work.
            "autoupdate_ticket_stage": bool(progress and (awaiting | done)),
            "autopupdate_src_stage_ids": [Command.set((awaiting | done).ids)],
            "autopupdate_dest_stage_id": progress.id,
            "user_id": admin.id,
            "user_ids": [Command.link(admin.id)],
        },
    )
    give_address(team, "support")
    for xml_id, label, priority, response, resolution in SLAS:
        for kind, hours, reach, ignore in (
            ("response", response, progress, awaiting.browse()),
            ("resolution", resolution, done, awaiting),
        ):
            if reach:
                values = {
                    "name": f"{label} priority: {kind} in {hours}h",
                    "team_ids": [Command.set(team.ids)],
                    "stage_id": reach.id,
                    "ignore_stage_ids": [Command.set(ignore.ids)],
                    "hours": hours,
                    "domain": f'[("priority", "=", "{priority}")]',
                }
                make("helpdesk.sla", f"sla_{xml_id}_{kind}", values)
    if new and not new.mail_template_id:
        new.mail_template_id = env.ref("pan_helpdesk.mail_template_ticket_received")


def give_address(team, name):
    """The address, unless something else in this database has it."""
    if team.env["mail.alias"].sudo().search_count([("alias_name", "=", name)], limit=1):
        return
    try:
        with team.env.cr.savepoint():
            team.alias_name = name
            team.env.flush_all()
    except UserError:  # the catchall or bounce address of a mail domain
        team.invalidate_recordset()
