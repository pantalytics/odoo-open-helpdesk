# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import hashlib
import ipaddress
import json

from markupsafe import Markup

from odoo.addons.base.models.ir_qweb_fields import nl2br
from odoo.addons.website.controllers.form import WebsiteForm
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import email_normalize
from odoo.tools.misc import hmac

MAX_FILES = 10
MAX_FILES_MB = 25  # together, what a mail server takes as well
MAX_TEXT = 100_000  # characters
SAME_FORM_MINUTES = 10


def is_file(value):
    return hasattr(value, "filename")


class HelpdeskForm(WebsiteForm):
    """The website's form, for tickets. What it may fill in: models/ir_model.py."""

    def _handle_website_form(self, model_name, **kwargs):
        if model_name != "helpdesk.ticket":
            return super()._handle_website_form(model_name, **kwargs)
        kwargs = {
            name.replace("\0", ""): value
            if is_file(value)
            else str(value).replace("\0", "")
            for name, value in kwargs.items()
        }
        teams = request.env["helpdesk.ticket.team"].sudo()
        team = teams._pan_published_team(kwargs.get("team_id"))
        if not team:
            raise UserError(request.env._("This form is closed."))
        email = email_normalize(kwargs.get("partner_email") or "")
        if not email:
            return json.dumps({"error_fields": ["partner_email"]})
        kwargs["partner_email"] = email
        self._pan_check_size(kwargs)

        key = self._pan_form_key(kwargs)
        ticket_id = self._pan_same_form(key)
        if not ticket_id:
            sender = self._pan_sender()
            self._pan_check_flood(email, sender)
            answer = super()._handle_website_form(model_name, **kwargs)
            ticket_id = (json.loads(answer) or {}).get("id")
            if not ticket_id:
                return answer
            ticket = request.env["helpdesk.ticket"].sudo().browse(ticket_id)
            ticket.write({"pan_web_key": key, "pan_web_sender": sender})
        request.session["form_builder_model_model"] = model_name
        request.session["form_builder_id"] = ticket_id
        return json.dumps({"id": ticket_id})

    def _pan_check_size(self, values):
        text = sum(len(name) + len(v) for name, v in values.items() if not is_file(v))
        if text > MAX_TEXT:
            raise UserError(request.env._("This text is too long."))
        files = [value for value in values.values() if is_file(value)]
        size = 0
        for file in files:
            size += file.stream.seek(0, 2)
            file.stream.seek(0)
        if len(files) > MAX_FILES or size > MAX_FILES_MB * 1_000_000:
            raise UserError(
                request.env._(
                    "Send at most %(files)s files, together no more than %(size)s MB.",
                    files=MAX_FILES,
                    size=MAX_FILES_MB,
                )
            )

    def _pan_sender(self):
        """Who sends this form: a user, or the address a visitor comes from. None when
        a proxy hides that, or every visitor would be the same one."""
        user = request.env.user
        if not user._is_public():
            return f"user-{user.id}"
        try:
            address = ipaddress.ip_address(request.httprequest.remote_addr or "")
        except ValueError:
            return None
        if not address.is_global:
            return None
        if address.version == 6:  # one connection has a whole /64
            address = ipaddress.ip_network((address, 64), strict=False).network_address
        return hmac(request.env(su=True), "pan_helpdesk_web_sender", str(address))

    def _pan_check_flood(self, email, sender):
        """As many as Odoo takes by mail from one address before it stops: from one
        sender, and for visitors from one typed address. A customer who is signed in
        does not wait for who typed theirs."""
        get_param = request.env["ir.config_parameter"].sudo().get_param
        minutes = int(get_param("mail.gateway.loop.minutes", 120))
        most = int(get_param("mail.gateway.loop.threshold", 20))
        request.env.cr.execute(
            """SELECT count(*) FILTER (WHERE pan_web_sender = %s),
                      count(*) FILTER (WHERE lower(partner_email) = %s)
                 FROM helpdesk_ticket
                WHERE pan_web_key IS NOT NULL
                  AND create_date > (now() AT TIME ZONE 'UTC') - %s * interval '1 minute'
            """,
            [sender, email, minutes],
        )
        by_sender, by_email = request.env.cr.fetchone()
        if request.env.user._is_public():
            # An office, or everybody behind one CDN, can have the same address.
            of_one = int(get_param("pan_helpdesk_website.forms_per_address", 100))
            stop = by_sender >= of_one or by_email >= most
        else:
            stop = by_sender >= most
        if stop:
            raise UserError(request.env._("Too many requests. Please try again later."))

    def _pan_form_key(self, values):
        """The same for the same form with the same files."""
        digest = hashlib.sha256()
        for name, value in sorted(values.items()):
            if is_file(value):
                content = hashlib.sha256(value.read()).hexdigest()
                value.stream.seek(0)
                value = f"{value.filename}:{content}"
            digest.update(json.dumps([name, value]).encode())
        return digest.hexdigest()

    def _pan_same_form(self, key):
        """The ticket this form made already: pressed twice, or sent again.

        The second of two at once waits here for the first. What that one made is not
        in this transaction yet, so another one looks.
        """
        lock = int(key[:15], 16)
        request.env.flush_all()
        request.env.cr.execute("SELECT pg_advisory_xact_lock(%s)", [lock])
        with request.env.registry.cursor() as cr:
            cr.execute(
                """SELECT id FROM helpdesk_ticket
                    WHERE pan_web_key = %s
                      AND create_date > (now() AT TIME ZONE 'UTC') - %s * interval '1 minute'
                 ORDER BY id LIMIT 1""",
                [key, SAME_FORM_MINUTES],
            )
            row = cr.fetchone()
        return row and row[0]

    def extract_data(self, model_sudo, values):
        data = super().extract_data(model_sudo, values)
        category_id = data["record"].get("category_id")
        if model_sudo.model == "helpdesk.ticket" and category_id:
            team = request.env["helpdesk.ticket.team"].sudo()
            team = team._pan_published_team(values.get("team_id"))
            company = team.company_id or request.website.company_id
            if (
                not request.env["helpdesk.ticket.category"]
                .sudo()
                .search_count(
                    [
                        ("id", "=", category_id),
                        ("show_in_portal", "=", True),
                        ("company_id", "in", [False, company.id]),
                    ]
                )
            ):
                del data["record"]["category_id"]
        return data

    def insert_record(self, request, model_sudo, values, custom, meta=None):
        if model_sudo.model != "helpdesk.ticket":
            return super().insert_record(request, model_sudo, values, custom, meta=meta)
        teams = request.env["helpdesk.ticket.team"].sudo()
        team = teams._pan_published_team(values.pop("team_id", None))
        values = dict(values)
        for name in ("name", "partner_name"):
            values[name] = " ".join((values.get(name) or "").split())
        values["partner_name"] = values["partner_name"] or values["partner_email"]
        description = values.get("description") or Markup("")
        for label, text in (
            (request.env._("Other information"), custom),
            (self._meta_label, meta),
        ):
            if text:
                description += Markup("<p><strong>%s</strong><br>%s</p>") % (
                    label,
                    nl2br(text.strip()),
                )
        values["description"] = description
        user = request.env.user
        own = not user._is_public() and user.partner_id.email_normalized
        customer = user.partner_id if own == values["partner_email"] else None
        team = team.with_company(request.website.company_id)
        return team._pan_ticket_from_website(values, customer).id

    def insert_attachment(self, model_sudo, id_record, files):
        """On the ticket itself, as with a mail. Odoo's form puts them in a note, which
        a customer does not see in the portal."""
        if model_sudo.model != "helpdesk.ticket":
            return super().insert_attachment(model_sudo, id_record, files)
        request.env["ir.attachment"].sudo().create(
            [
                {
                    "name": file.filename or request.env._("File"),
                    "raw": file.read(),
                    "res_model": "helpdesk.ticket",
                    "res_id": id_record,
                }
                for file in files
            ]
        )
