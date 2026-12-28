# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import textwrap

from lxml import etree
from lxml import html as lxml_html

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tools import html2plaintext
from odoo.tools.translate import html_translate


class HelpdeskTicketTeam(models.Model):
    _name = "helpdesk.ticket.team"
    _inherit = [
        "helpdesk.ticket.team",
        "website.seo.metadata",
        "website.published.multi.mixin",
    ]

    is_published = fields.Boolean(
        string="Website Form",
        help="A page on the website with a form: visitors send in a ticket without "
        "a login.",
    )
    pan_website_description = fields.Html(
        string="Description on the website",
        translate=html_translate,
        prefetch=False,
        sanitize_overridable=True,
        sanitize_attributes=False,
    )
    # Empty: the form of views/website_templates.xml, in the visitor's language.
    pan_website_form = fields.Html(
        string="Form on the website",
        translate=html_translate,
        prefetch=False,
        sanitize_overridable=True,
        sanitize_attributes=False,
        sanitize_form=False,
    )

    def _compute_website_url(self):
        super()._compute_website_url()
        for team in self.filtered("id"):
            team.website_url = f"/helpdesk/{self.env['ir.http']._slug(team)}"

    @api.onchange("pan_portal_visible", "pan_private")
    def _onchange_pan_hidden_website(self):
        if not self._pan_can_be_published():
            self.is_published = False

    @api.constrains("is_published", "pan_portal_visible", "pan_private")
    def _check_pan_published(self):
        for team in self:
            if team.is_published and not team._pan_can_be_published():
                raise ValidationError(
                    self.env._(
                        "%s is not for customers: it cannot have a form on the "
                        "website.",
                        team.display_name,
                    )
                )

    def _pan_can_be_published(self):
        """Whether customers may know of this team."""
        self.ensure_one()
        return self.pan_portal_visible and not self.pan_private

    @api.model
    def _pan_website_domain(self):
        """The teams whose page and form are open to visitors of this website."""
        website = self.env["website"].get_current_website()
        return Domain(
            [
                ("active", "=", True),
                ("is_published", "=", True),
                ("pan_portal_visible", "=", True),
                ("pan_private", "=", False),
            ]
        ) & Domain(website.website_domain())

    @api.model
    def _pan_published_team(self, team_id):
        """The team with this id, as a form sends it, when its form is open."""
        if not str(team_id or "").isdecimal() or len(str(team_id)) > 9:
            return self.browse()
        domain = Domain("id", "=", int(team_id)) & self._pan_website_domain()
        return self.search(domain, limit=1)

    @api.model_create_multi
    def create(self, vals_list):
        teams = super().create(vals_list)
        teams.filtered("is_published")._pan_add_to_menu()
        return teams

    def write(self, vals):
        hidden = vals.get("pan_private") or not vals.get("pan_portal_visible", True)
        archived = "active" in vals and not vals["active"]
        if (hidden or archived) and any(self.mapped("is_published")):
            vals = {**vals, "is_published": False}
        result = super().write(vals)
        if vals.get("is_published") or vals.get("website_published"):
            self._pan_add_to_menu()
        return result

    def _pan_add_to_menu(self):
        for team in self:
            websites = team.website_id or self.env["website"].sudo().search([])
            websites._pan_make_helpdesk_menu()

    def _pan_website_teaser(self):
        """The first words of the description, on the list of teams."""
        text = html2plaintext(
            self.pan_website_description or "", include_references=False
        )
        return textwrap.shorten(text, 160, placeholder="…")

    def _pan_form_field_names(self):
        """The names of the fields this team put on its form."""
        names = set()
        for team in self.sudo():
            forms = (
                team.with_context(lang=code).pan_website_form
                for code, _name in self.env["res.lang"].get_installed()
            )
            for form in filter(None, forms):
                try:
                    root = lxml_html.fromstring(form)
                except (etree.ParserError, etree.XMLSyntaxError):
                    continue
                names.update(root.xpath("//form//@name"))
        return names

    def _pan_ticket_from_website(self, values, customer=None):
        """Make a ticket of what a visitor filled in, on the road a mail to the team
        takes: the same customer by their address, company, triage and followers.

        :param values: whitelisted fields of the ticket, with partner_email
        :param customer: the contact of who is signed in with that address
        """
        self.ensure_one()
        team = self.with_user(SUPERUSER_ID).with_context(pan_by_visitor=True)
        email = values["partner_email"]
        customer = (customer or team.env["res.partner"]).with_env(team.env)
        if not customer:
            customer = team._partner_find_from_emails_single([email], no_create=True)
        if customer.company_id and team.company_id not in (
            customer.company_id,
            team.env["res.company"],
        ):
            customer = customer.browse()
        channel = team.env.ref(
            "helpdesk_mgmt.helpdesk_ticket_channel_web", raise_if_not_found=False
        )
        message = {
            "subject": values.get("name"),
            "body": values.get("description"),
            "email_from": email,
            "author_id": customer[:1].id,
        }
        skip = ("name", "description", "partner_email", "team_id")
        custom = {name: value for name, value in values.items() if name not in skip}
        custom["channel_id"] = channel.id if channel else False
        custom.setdefault("partner_name", email)
        return team.pan_ticket_from_mail(message, custom)
