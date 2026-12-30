# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields, models
from odoo.fields import Domain
from odoo.tools import (
    email_normalize,
    email_split,
    html2plaintext,
    parse_contact_from_email,
)

SLA_STATUS = [
    ("none", "No SLA"),
    ("ok", "On track"),
    ("at_risk", "At risk"),
    ("breached", "Breached"),
    ("on_hold", "On hold"),
    ("done", "Met"),
]
# What the policies look at: a change here can ask for another SLA.
SLA_FIELDS = {"team_id", "priority", "category_id", "tag_ids", "partner_id"}

# What the record rules look at: a change here can take a ticket out of sight.
# Tags: by them a team can hand it out.
SIGHT_FIELDS = {"team_id", "user_id", "partner_id", "company_id", "tag_ids"}

# Fields of OCA, also of modules that may stand beside this one, without a group of
# their own: a customer read them over RPC, and without sales rights an agent could
# not read the whole ticket. Here and not in a module per app, so that an update of
# this module is enough.
ORDER_FIELDS = {"sale_order_ids", "so_count"}
COLLEAGUE_FIELDS = {
    "assigned_user_id",
    "can_create_activity",
    "duplicate_count",
    "duplicate_id",
    "duplicate_ids",
    "duplicate_tracking_enabled",
    "is_new_stage",
    "next_stage_id",
    "record_ref",
    "related_ticket_ids",
    "res_id",
    "res_model",
    "source_activity_type_id",
}

# The same form again within this time is a mistake, not a second question.
SENT_AGAIN = timedelta(minutes=10)


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    pan_sla_deadline = fields.Datetime(
        string="Due",
        compute="_compute_pan_sla_deadline",
        store=True,
        groups="base.group_user",
        help="The earliest deadline of the SLAs still to reach, breached ones "
        "included, so the queue puts the most overdue ticket first.",
    )
    pan_sla_status = fields.Selection(
        SLA_STATUS,
        string="SLA",
        compute="_compute_pan_sla_status",
        search="_search_pan_sla_status",
    )
    pan_first_response_date = fields.Datetime(
        string="First response",
        copy=False,
        readonly=True,
        groups="base.group_user",
    )
    pan_partner_phone = fields.Char(
        string="Phone",
        compute="_compute_pan_partner_phone",
        store=True,
        readonly=False,
    )

    # A copy is new: nobody left it lying since the original last moved.
    last_stage_update = fields.Datetime(copy=False)
    pan_merged_into_id = fields.Many2one(
        "helpdesk.ticket",
        string="Merged into",
        copy=False,
        readonly=True,
        index="btree_not_null",
        groups="base.group_user",
    )
    pan_inactive_warned_date = fields.Datetime(
        string="Warned about closing on",
        copy=False,
        readonly=True,
        groups="base.group_user",
    )

    # A customer may read their ticket, over RPC any field of it. These are ours.
    notes = fields.Html(groups="base.group_user")
    properties = fields.Properties(groups="base.group_user")
    ticket_sla_ids = fields.One2many(groups="base.group_user")
    sla_ids = fields.Many2many(groups="base.group_user")
    sla_expired = fields.Boolean(groups="base.group_user")
    sla_deadline = fields.Datetime(groups="base.group_user")

    @api.depends("partner_id")
    def _compute_pan_partner_phone(self):
        for ticket in self:
            ticket.pan_partner_phone = ticket.partner_id.phone or False

    @api.model
    def default_get(self, fields_list):
        """A mail or a portal request is made by OdooBot or a customer. Neither
        is who works on it, also when OCA's "assign to the creator" is on."""
        defaults = super().default_get(fields_list)
        if self.env.user.share or self.env.user._is_superuser():
            if "default_user_id" not in self.env.context:
                defaults.pop("user_id", None)
        return defaults

    @api.model
    def _pan_default_team(self):
        """The team of a ticket nobody named one for: the user's own, else the first.
        For a customer that is one they see, and best one that takes portal tickets."""
        teams = self.env["helpdesk.ticket.team"].search(
            [("company_id", "in", [False, self.env.company.id])]
        )
        if self.env.user.share:
            return teams.sorted(
                lambda t: (not t.pan_portal_visible, not t.show_in_portal)
            )[:1]
        return (teams.filtered(lambda t: self.env.user in t.user_ids) or teams)[:1]

    def onchange(self, values, field_names, fields_spec):
        """An empty form opens with a team, so it has stages and an SLA."""
        if not self and not field_names and "default_team_id" not in self.env.context:
            self = self.with_context(default_team_id=self._pan_default_team().id)
        return super().onchange(values, field_names, fields_spec)

    @api.depends("number", "name")
    def _compute_display_name(self):
        new = self.filtered(lambda t: not t.id and not t._origin)
        new.display_name = self.env._("New")
        return super(HelpdeskTicket, self - new)._compute_display_name()

    @api.model
    def _pan_server_fields(self):
        """Fields that lead to another record, with more rights than the user has: a
        merged ticket opens the one it became. Readonly holds on the screen only."""
        return {"pan_merged_into_id"}

    def _has_field_access(self, field, operation):
        if not super()._has_field_access(field, operation):
            return False
        if self.env.su:
            return True
        if operation == "write" and field.name in self._pan_server_fields():
            return False
        if field.name in ORDER_FIELDS:
            return self.env.user.has_group("sales_team.group_sale_salesman")
        return field.name not in COLLEAGUE_FIELDS or self.env.user._is_internal()

    def _pan_project_domain(self):
        """The projects a task of these tickets can be in."""
        return Domain("is_template", "=", False)

    def copy_data(self, default=None):
        """Without what this user may not read, or an agent without sales rights
        could not duplicate a ticket."""
        closed = [
            name
            for name, field in self._fields.items()
            if field.copy and not self._has_field_access(field, "read")
        ]
        default = {**dict.fromkeys(closed, False), **(default or {})}
        return [
            {name: value for name, value in vals.items() if name not in closed}
            for vals in super().copy_data(default)
        ]

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.user.share:
            # The portal's form names no team when customers may not choose one. Such
            # a ticket has no stage and no SLA, and an agent does not see it.
            for vals in vals_list:
                category = self.env["helpdesk.ticket.category"].browse(
                    vals.get("category_id") or []
                )
                if not vals.get("team_id") and not category.sudo().default_team_id:
                    company = vals.get("company_id") or self.env.company.id
                    team = self.sudo().with_company(company)._pan_default_team()
                    if team:
                        vals["team_id"] = team.id
                if not vals.get("stage_id"):
                    vals.pop("stage_id", None)
        tickets = super().create(vals_list)
        for team, of_team in tickets.sudo().grouped("team_id").items():
            if team:  # also when Odoo filled in the team, see _message_auto_subscribe
                of_team._message_subscribe(team._pan_ticket_followers().ids)
        tickets._pan_assign()
        tickets._pan_tell_unassigned()
        return tickets

    def _pan_assign(self):
        """Hand out what nobody is assigned to, the way its team does that."""
        for ticket in self.sudo():
            if ticket.team_id and not ticket.user_id and not ticket.closed:
                user = ticket.team_id._pan_next_assignee(
                    ticket.company_id, ticket.tag_ids
                )
                if user:
                    ticket.user_id = user

    def _pan_tell_unassigned(self):
        """Tell who the team names for it that nobody is assigned to these tickets."""
        context = self.env.context
        if context.get("pan_merging") or context.get("tracking_disable"):
            return  # the agent who merges is at it, and so is who imports
        actor = self.env.user
        for ticket in self.sudo():
            users = ticket.team_id.pan_unassigned_user_ids - actor
            if ticket.user_id or ticket.closed or not users:
                continue
            ticket.flush_recordset()
            for user in users.filtered("active"):
                theirs = ticket.with_user(user).with_context(
                    allowed_company_ids=user.company_ids.ids
                )
                if not theirs.has_access("read"):
                    continue
                # From Odoo: the one who made the ticket can be the customer.
                message = ticket.with_user(SUPERUSER_ID).with_context(lang=user.lang)
                message.message_notify(
                    partner_ids=user.partner_id.ids,
                    subject=message.env._("New ticket: %s", ticket.name),
                    body=message.env._(
                        "Nobody is assigned to ticket %(number)s of %(team)s.",
                        number=ticket.number,
                        team=message.team_id.name,
                    ),
                )

    @api.model
    def _pan_hand_over_tickets_of(self, users):
        """These users left. Their open tickets go the way of a new one, or somebody
        is asked to look at them."""
        tickets = self.sudo().search(
            [("user_id", "in", users.ids), ("closed", "=", False)]
        )
        for ticket in tickets:
            name = ticket.user_id.name
            ticket.user_id = False
            ticket._pan_assign()
            user = not ticket.user_id and (
                ticket._pan_who_acts() or ticket.team_id._pan_manager(ticket.company_id)
            )
            if user:
                # No mail for each: it can be a hundred at once.
                ticket = ticket.with_context(
                    lang=user.lang, mail_activity_quick_update=True
                )
                ticket.activity_schedule(
                    "mail.mail_activity_data_todo",
                    summary=ticket.env._("Assign this ticket: %s left", name),
                    user_id=user.id,
                )

    def _message_auto_subscribe(self, updated_values, followers_existing_policy="skip"):
        """The followers of all tickets of a team, before the message that a ticket was
        made: that one is for them too."""
        team_id = updated_values.get("team_id")
        team = self.env["helpdesk.ticket.team"].sudo().browse(team_id or [])
        followers = team and team._pan_ticket_followers()
        if followers:
            subtypes = self.env["mail.message.subtype"]
            inside, _internal, outside = subtypes.default_subtypes(self._name)
            made = self._creation_subtype()
            self.env["mail.followers"]._insert_followers(
                self._name,
                self.ids,
                followers.ids,
                subtypes={
                    partner.id: (
                        (outside if partner.partner_share else inside) | made
                    ).ids
                    for partner in followers
                },
                existing_policy="skip",
            )
        if team.pan_private:
            updated_values = {**updated_values, "team_id": False}
        return super()._message_auto_subscribe(
            updated_values, followers_existing_policy=followers_existing_policy
        )

    def write(self, vals):
        if "stage_id" in vals:
            # In the cache before: who hands the ticket over does not see its SLAs after.
            self.sudo().mapped("ticket_sla_ids")
            stage = self.env["helpdesk.ticket.stage"].browse(vals["stage_id"])
            if stage and not stage.sudo().closed:
                # Open again: the portal shows the buttons to close by this date.
                vals = {"closed_date": False, **vals}
        moved = self.sudo().browse()
        if vals.get("team_id") and not vals.get("user_id"):
            # The form empties the assignee itself when the team changes.
            moved = self.sudo().filtered(lambda t: t.team_id.id != vals["team_id"])
        tagged = self.browse()
        if "tag_ids" in vals and "user_id" not in vals:
            tagged = self.filtered(
                lambda t: t.sudo().team_id.pan_assign_method == "tags"
            )
            tags = {ticket: ticket.sudo().tag_ids for ticket in tagged}
        result = super().write(vals)
        if tagged:
            moved |= tagged.sudo().filtered(lambda t: t.active and t.tag_ids - tags[t])
        moved._pan_assign()
        if "team_id" in vals:
            moved._pan_tell_unassigned()
        if SLA_FIELDS & vals.keys():
            for ticket in self.sudo().filtered(lambda t: not t.closed):
                ticket.refresh_sla()
        return result

    def web_save(self, vals, specification, next_id=None):
        """Handing a ticket over can take it out of the user's sight. The form reads
        the ticket after it saved it, and the error about that undid the save. It gets
        what the user could read before, and what was changed."""
        if len(self) != 1 or next_id or not SIGHT_FIELDS & vals.keys():
            return super().web_save(vals, specification, next_id=next_id)
        [ticket] = self.with_context(bin_size=True).web_read(specification)
        super().web_save(vals, {})
        if self.has_access("read"):
            return self.with_context(bin_size=True).web_read(specification)
        # Names only: what is asked of a record behind it, sudo would give as well.
        changed = {
            name: {"fields": {"display_name": {}}} if field.type == "many2one" else {}
            for name in (vals.keys() | {"user_id", "stage_id"}) & specification.keys()
            if not (field := self._fields[name]).type.endswith("2many")
        }
        return [{**ticket, **self.sudo().web_read(changed)[0]}]

    def _pan_who_acts(self):
        """Who is asked to look at this ticket: the assignee, else the team leader,
        else a member. Not somebody who left, no longer works in the helpdesk, or
        works for other companies than the ticket's."""
        ticket = self.sudo()
        team = ticket.team_id
        for user in (*ticket.user_id, *team.user_id, *team.user_ids):
            if (
                user.active
                and ticket.company_id <= user.company_ids
                and user.has_group("helpdesk_mgmt.group_helpdesk_user_own")
            ):
                return user
        return self.env["res.users"]

    def refresh_sla(self):
        """ "Set SLA", for an agent too.

        A policy that takes the place of another goes on with its clock: what was
        used and what was on hold. Once the stage was reached the outcome stands,
        in time or late.
        """
        self.ensure_one()
        self.check_access("write")
        ticket = self.sudo()
        if not ticket.team_id.use_sla:
            ticket.ticket_sla_ids.unlink()
            return None

        def key(line):
            return line.expected_stage_id, line.sla_id.ignore_stage_ids

        clock = ("consumed_time", "last_state_date")
        before = ticket.ticket_sla_ids
        clocks = {key(line): {f: line[f] for f in clock} for line in before}
        outcome = ("state", "pan_reached_date", "pan_warned", "pan_breach_notified")
        reached = before.filtered("pan_reached_date")
        settled = {  # of two for the same stage the late one
            line.expected_stage_id: {f: line[f] for f in outcome}
            for line in reached.sorted(lambda s: s.state == "expired")
        }
        ticket._pan_broken_slas()._pan_tell_broken_filter()
        result = super(HelpdeskTicket, ticket).refresh_sla()
        for line in ticket.ticket_sla_ids - before:
            line.write(
                clocks.get(key(line), {}) | settled.get(line.expected_stage_id, {})
            )
        return result

    def _get_sla_ticket_domain(self):
        """Mail comes in as the superuser, whom no company rule holds back."""
        company = Domain("company_id", "in", [False, self.company_id.id])
        domain = Domain(super()._get_sla_ticket_domain()) & company
        broken = self._pan_broken_slas()
        return domain & Domain("id", "not in", broken.ids) if broken else domain

    def set_sla(self):
        for ticket in self.sudo().filtered("team_id.use_sla"):
            ticket._pan_broken_slas()._pan_tell_broken_filter()
        return super().set_sla()

    def _pan_broken_slas(self):
        """The policies with a filter that no longer works, on a field that is gone
        for example. They must not keep the ticket out."""
        slas = self.env["helpdesk.sla"].search([("domain", "not in", [False, "[]"])])
        return slas.filtered(lambda sla: not sla._pan_filter_works(self.sudo()))

    @api.depends(
        "ticket_sla_ids.deadline",
        "ticket_sla_ids.state",
        "ticket_sla_ids.pan_reached_date",
    )
    def _compute_pan_sla_deadline(self):
        for ticket in self:
            ticket.pan_sla_deadline = min(
                ticket.ticket_sla_ids.filtered(
                    lambda s: (
                        s.state in ("in_progress", "expired")
                        and s.deadline
                        and not s.pan_reached_date
                    )
                ).mapped("deadline"),
                default=False,
            )

    @api.depends(
        "ticket_sla_ids.state",
        "ticket_sla_ids.deadline",
        "ticket_sla_ids.pan_warning_date",
    )
    @api.depends_context("uid", "su")
    def _compute_pan_sla_status(self):
        if self.env.user.share and not self.env.su:  # not for the customer
            self.pan_sla_status = "none"
            return
        now = fields.Datetime.now()
        rank = ["done", "on_hold", "ok", "at_risk", "breached"]
        for ticket in self:
            statuses = [s._pan_status(now) for s in ticket.ticket_sla_ids]
            ticket.pan_sla_status = (
                max(statuses, key=rank.index) if statuses else "none"
            )

    def _search_pan_sla_status(self, operator, value):
        if operator not in ("=", "!=", "in", "not in"):
            raise ValueError(f"Unsupported operator {operator} on SLA status")
        values = [value] if operator in ("=", "!=") else list(value)
        now = fields.Datetime.now()
        late = Domain("state", "=", "in_progress") & Domain("deadline", "<", now)
        breached = Domain(
            "ticket_sla_ids", "any", Domain("state", "=", "expired") | late
        )
        running = Domain("state", "=", "in_progress") & Domain("deadline", ">=", now)
        at_risk = ~breached & Domain(
            "ticket_sla_ids",
            "any",
            running & Domain("pan_warning_date", "<=", now),
        )
        ok = (
            ~breached
            & ~at_risk
            & Domain("ticket_sla_ids", "any", Domain("state", "=", "in_progress"))
        )
        none = Domain("ticket_sla_ids", "=", False)
        still = ~none & ~breached & ~at_risk & ~ok
        waits = Domain("ticket_sla_ids", "any", Domain("state", "=", "on_hold"))
        by_status = {
            "breached": breached,
            "at_risk": at_risk,
            "ok": ok,
            "none": none,
            "on_hold": still & waits,
            "done": still & ~waits,
        }
        domain = Domain.OR(by_status[v] for v in values if v in by_status)
        return ~domain if operator in ("!=", "not in") else domain

    # Mail in

    @api.model
    def message_new(self, msg, custom_values=None):
        custom_values = dict(custom_values or {})
        if not custom_values.get("channel_id"):
            channel = self.env.ref(
                "helpdesk_mgmt.helpdesk_ticket_channel_email", raise_if_not_found=False
            )
            if channel:
                custom_values["channel_id"] = channel.id
        if not msg.get("author_id") and "partner_name" not in custom_values:
            name, email = parse_contact_from_email(msg.get("email_from") or "")
            custom_values["partner_name"] = name or email
        team = self.env["helpdesk.ticket.team"].browse(custom_values.get("team_id"))
        team = team.sudo()
        company = self.env["res.partner"].browse(msg.get("author_id")).sudo().company_id
        members = team.user_ids.filtered(lambda user: user.active and not user.share)
        if company and not team.company_id and company in members.company_ids:
            # A team of every company: the ticket is for the customer's, when
            # somebody in the team can open it there.
            custom_values.setdefault("company_id", company.id)
        ticket = super().message_new(msg, custom_values=custom_values)
        ticket._pan_apply_triage()
        return ticket

    @api.private
    def message_update(self, msg, update_vals=None):
        """Updating a ticket asks for edit rights. An answer by mail does it from
        message_process."""
        return super().message_update(msg, update_vals=update_vals)

    def _pan_apply_triage(self):
        """Let an assistant (AI) fill in what it can. Empty by default."""
        assistant = self.env["pan.helpdesk.assistant"]
        for ticket in self:
            values = assistant._triage(ticket)
            if values:
                ticket.write(values)
                ticket.refresh_sla()

    def pan_action_suggest_reply(self):
        """The assistant's draft reply, or False when there is no assistant."""
        self.ensure_one()
        self.check_access("write")
        return self.env["pan.helpdesk.assistant"]._suggest_reply(self)

    def _pan_merged_target(self):
        """The ticket this one goes on in, also when that one was merged later. Not
        when somebody took it out of the archive to go on with it."""
        ticket = seen = self.sudo()
        while (
            not ticket.active
            and ticket.pan_merged_into_id
            and ticket.pan_merged_into_id not in seen
        ):
            ticket = ticket.pan_merged_into_id
            seen |= ticket
        return ticket

    # Mail out

    def _get_customer_information(self):
        """A contact made from a ticket gets the name and phone that are on it."""
        information = super()._get_customer_information()
        for ticket in self.sudo():
            email = email_normalize(ticket.partner_email)
            if email and not ticket.partner_id:
                values = {
                    "name": ticket.partner_name,
                    "phone": ticket.pan_partner_phone,
                }
                information.setdefault(email, {}).update(
                    {name: value for name, value in values.items() if value}
                )
        return information

    def _partner_find_from_emails_single(self, emails, no_create=False, **kwargs):
        """The form names who an answer goes to, also somebody who is no contact yet.
        From an agent who may not make contacts Odoo leaves them out and says nothing:
        the ticket was answered, and the customer never heard."""
        user = self.env.user
        if (
            no_create
            and self
            and not self.env.su
            and user.has_group("helpdesk_mgmt.group_helpdesk_user_own")
            and self.has_access("write")
        ):
            named = {
                recipient["email"]
                for recipient in self._message_get_suggested_recipients(
                    reply_discussion=True
                )
            }
            new = [email for email in emails if email_normalize(email) in named]
            super(HelpdeskTicket, self.sudo())._partner_find_from_emails_single(
                new, no_create=False, **kwargs
            )
        return super()._partner_find_from_emails_single(
            emails, no_create=no_create, **kwargs
        )

    def _partner_find_from_emails(self, records_emails, no_create=False, **kwargs):
        """The first mail to somebody new makes a contact of them. That is the
        customer of the ticket."""
        found = super()._partner_find_from_emails(
            records_emails, no_create=no_create, **kwargs
        )
        if not no_create:
            for ticket in self.sudo().filtered(lambda t: not t.partner_id):
                email = email_normalize(ticket.partner_email)
                contact = found[ticket.id].filtered(
                    lambda p, email=email, company=ticket.company_id: (
                        email
                        and p.email_normalized == email
                        and p.company_id in (company, company.browse())
                    )
                )[:1]
                if contact:
                    ticket.partner_id = contact
        return found

    def _notify_get_reply_to_batch(self, defaults=None, author_ids=None):
        """Also a mail from a template is answered to the team's address. OCA does it
        for what an agent writes. An answer that lost its headers on the way is a new
        ticket there, and is refused at the catchall."""
        result = super()._notify_get_reply_to_batch(
            defaults=defaults, author_ids=author_ids
        )
        for ticket in self.sudo().filtered("team_id"):
            team = ticket.team_id
            result[ticket.id] = team._notify_get_reply_to(
                default=(defaults or {}).get(ticket.id, False),
                author_id=(author_ids or {}).get(ticket.id, False),
            )[team.id]
        return result

    def _track_template(self, tracking):
        """No mail to nobody, as for a customer without an address: it could only fail.
        And none in answer to a program: two would go on for ever."""
        res = super()._track_template(tracking)
        if "stage_id" in res and (
            self.env.context.get("pan_no_acknowledgement")
            or not self[0]._pan_has_recipient(res["stage_id"][0])
        ):
            del res["stage_id"]
        if "stage_id" in res and self.env.context.get("pan_queue_mail"):
            template, options = res["stage_id"]
            res["stage_id"] = (template, {**options, "force_send": False})
        return res

    def _send_ticket_rating_mail(self, force_send=False):
        """From a job the mails wait in the queue: one that dies has sent nothing."""
        queued = self.env.context.get("pan_queue_mail")
        return super()._send_ticket_rating_mail(force_send=force_send and not queued)

    def _pan_has_recipient(self, template):
        names = ("email_to", "email_cc", "partner_to")
        found = template.sudo()._generate_template(self.ids, names)[self.id]
        partners = self.env["res.partner"].sudo().browse(found.get("partner_ids") or [])
        addresses = f"{found.get('email_to') or ''},{found.get('email_cc') or ''}"
        return bool(any(partners.mapped("email")) or email_split(addresses))

    def message_post(self, **kwargs):
        if self.env.context.get("pan_as_note"):
            kwargs["subtype_id"] = self.env.ref("mail.mt_note").id
        message = super().message_post(**kwargs)
        if message and self._pan_nobody_wrote():
            message.sudo().pan_automatic = True
        if len(self) == 1 and message:
            self._pan_on_public_reply(message)
            self._pan_on_outside_message(message)
        return message

    def _pan_nobody_wrote(self):
        """An out-of-office answer, which keeps no ticket open.

        Some say no more than that a program sent them, as what a customer wrote does
        behind a forwarder. An answer nobody typed comes at once: only right after the
        warning is such a mail taken for one.
        """
        kind = self.env.context.get("pan_automatic_mail")
        warned = len(self) == 1 and self.sudo().pan_inactive_warned_date
        return kind == "reply" or bool(
            kind and warned and fields.Datetime.now() - warned < timedelta(hours=1)
        )

    def _pan_on_public_reply(self, message):
        """An agent's first answer to the customer is the first response.

        It is timestamped, and a ticket still in a stage that counts as
        unattended moves to the next open stage, which is what the default
        response SLAs measure. An internal note does neither.
        """
        context = self.env.context
        if (
            context.get("pan_merging")
            or context.get("pan_automatic_mail")
            or message.message_type not in ("comment", "email")
            or message.subtype_id != self.env.ref("mail.mt_comment")
        ):
            return
        # A colleague who follows the ticket may answer without the right to edit it.
        self, message = self.sudo(), message.sudo()
        author = message.author_id
        if author == self.partner_id or all(author.user_ids.mapped("share")):
            return
        if not self.pan_first_response_date:
            self.pan_first_response_date = fields.Datetime.now()
        if self.stage_id.unattended:
            stages = self.team_id._get_applicable_stages().filtered(
                lambda s: (
                    not s.unattended
                    and not s.closed
                    and s.sequence > self.stage_id.sequence
                )
            )
            if stages:
                self.stage_id = stages.sorted("sequence")[0]

    # The customer answers, and the ticket is back (helpdesk_ticket_partner_response)

    def _skip_ticket_stage_update_from_autoreply(self):
        automatic = self.env.context.get("pan_automatic_mail")
        return automatic or super()._skip_ticket_stage_update_from_autoreply()

    def _pan_on_outside_message(self, message):
        """What came in from outside, and did not bring a waiting or closed ticket back.

        A colleague of the customer does bring it back, as the customer would. For
        anybody else, and for a mail a program sent that may carry a customer's
        words (a forwarder, a web shop), somebody is asked to look. An out-of-office
        reply does neither.
        """
        context = self.env.context
        ticket, message = self.sudo(), message.sudo()
        team = ticket.team_id
        automatic = context.get("pan_automatic_mail")
        author = message.author_id.with_context(active_test=False)
        ours = author.user_ids.filtered(lambda user: not user.share)
        if message.message_type == "email":
            # An employee without helpdesk rights is no more one of us than others.
            ours = ours.filtered(
                lambda u: u.has_group("helpdesk_mgmt.group_helpdesk_user_own")
            )
        if (
            context.get("pan_merging")
            or context.get("pan_rating")
            or automatic == "reply"
            or message.message_type not in ("comment", "email")
            or message.subtype_id != self.env.ref("mail.mt_comment")
            or ours
        ):
            return
        if (
            not automatic
            and not ticket.active
            and ticket == ticket._pan_merged_target()
        ):
            ticket.active = True  # nobody reads it in the archive
        if (
            not team.autoupdate_ticket_stage
            or ticket.stage_id not in team.autopupdate_src_stage_ids
        ):
            return
        theirs = author.commercial_partner_id
        customer = theirs and theirs == ticket.commercial_partner_id
        user = ticket._pan_who_acts()
        if (customer and not automatic) or not user:
            ticket.stage_id = team.autopupdate_dest_stage_id or ticket.stage_id
            return
        ticket = ticket.with_context(lang=user.lang)
        summary = ticket.env._("New message on a ticket that is not open")
        if summary not in ticket.activity_ids.mapped("summary"):
            ticket.activity_schedule(
                "mail.mail_activity_data_todo",
                summary=summary,
                note=ticket.env._(
                    "It did not reopen the ticket. Read it, and reopen the ticket "
                    "when it is a question from the customer."
                ),
                user_id=user.id,
            )

    def rating_apply(self, *args, **kwargs):
        rated = self.with_context(pan_rating=True)
        return super(HelpdeskTicket, rated).rating_apply(*args, **kwargs)

    def _message_post_after_hook(self, message, msg_vals):
        """Only what the customer writes is an answer: a rating is not, and neither
        is a mail Odoo sends because of what they did."""
        answer = (
            message.message_type == "comment"
            and message.subtype_id == self.env.ref("mail.mt_comment")
            and not self.env.context.get("pan_rating")
        )
        ticket = self if answer else self.with_user(SUPERUSER_ID)
        return super(HelpdeskTicket, ticket)._message_post_after_hook(message, msg_vals)

    # Portal

    def _pan_hidden_from_customer(self):
        """The team keeps its tickets out of the portal. A link in an old mail does
        not open them either, see also controllers/portal.py."""
        team = self.sudo().team_id
        return bool(team) and not team.pan_portal_visible

    @api.model
    def _get_thread_with_access(self, thread_id, **kwargs):
        thread = super()._get_thread_with_access(thread_id, **kwargs)
        if self.env.user.share and thread and thread._pan_hidden_from_customer():
            return self.browse()
        return thread

    def _notify_get_recipients_groups(self, message, model_description, msg_vals=False):
        """No button to a page the customer cannot open."""
        groups = super()._notify_get_recipients_groups(
            message, model_description, msg_vals=msg_vals
        )
        if self and self[0]._pan_hidden_from_customer():
            for name, _match, data in groups:
                if name in ("portal_customer", "portal", "customer", "follower"):
                    data["has_button_access"] = False
        return groups

    def _pan_message_reopens(self):
        """The customer writes on this closed ticket, and it is back."""
        ticket = self.sudo()
        team = ticket.team_id
        return (
            ticket.closed
            and team.autoupdate_ticket_stage
            and ticket.stage_id in team.autopupdate_src_stage_ids
        )

    @api.model
    def _pan_sent_before(self, vals):
        """The open ticket this user made a moment ago with the same subject and text:
        somebody went back in the browser and sent the form again."""

        def text(description):
            return " ".join(html2plaintext(description or "").split())

        recent = self.sudo().search(
            [
                ("create_uid", "=", self.env.uid),
                ("partner_id", "=", vals.get("partner_id")),
                ("name", "=", vals.get("name")),
                ("create_date", ">=", fields.Datetime.now() - SENT_AGAIN),
                ("closed", "=", False),
            ],
            order="id desc",
        )
        same = text(vals.get("description"))
        return recent.filtered(lambda t: text(t.description) == same)[:1]

    def _pan_portal_attachments(self):
        """The files a customer may see: not those of an internal note."""
        self.ensure_one()
        notes = self.message_ids.filtered(
            lambda m: m.is_internal or m.subtype_id.internal
        )
        return self.attachment_ids - notes.attachment_ids
