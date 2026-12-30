# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Our Dutch must not go out over a text somebody rewrote."""

from hashlib import sha256

import polib

from odoo.tools import file_path, html2plaintext

LANG = "nl_NL"
FILES = ("pan_helpdesk/i18n/nl.po", "pan_helpdesk/i18n_extra/nl.po")
# The mails of the OCA modules as they come: the digest of their words. i18n_extra
# holds our Dutch and not their English.
SHIPPED = {
    "helpdesk_mgmt.assignment_email_template": "e3d0bb0d7d23f06c",
    "helpdesk_mgmt.closed_ticket_template": "de5814d7823657be",
    "helpdesk_mgmt.changed_stage_template": "b01056b91d46acd5",
    "helpdesk_mgmt_rating.rating_ticket_email_template": "2affc4415f598475",
    "helpdesk_ticket_close_inactive.warning_inactive_ticket_template": (
        "709fa172a52c1d2d"
    ),
}


def words(text):
    return " ".join(html2plaintext(text or "", include_references=False).split())


def keep(env):
    """Give a mail or a name its own English text as Dutch when it is not the one that
    was shipped and has no Dutch yet. What has none after this gets ours."""
    if not env["res.lang"]._get_code(LANG):
        return
    env.flush_all()
    for path in FILES:
        for entry in polib.pofile(file_path(path)):
            for place, _line in entry.occurrences:
                if place.startswith("model:") and not place.startswith("model:ir."):
                    _keep(env, entry.msgid, *place.split(":", 2)[1:])
    env.invalidate_all()


def _keep(env, shipped, where, xml_id):
    record = env.ref(xml_id, raise_if_not_found=False)
    name = where.split(",")[1]
    if not record or name not in record._fields:
        return
    text = record.with_context(lang="en_US")[name] or ""
    digest = SHIPPED.get(xml_id) if name == "body_html" else None
    if digest == sha256(words(text).encode()).hexdigest()[:16]:
        return
    if not digest and words(text) == words(shipped):
        return
    # Written past the ORM: with the same text it sees nothing to write.
    env.cr.execute(
        f'UPDATE "{record._table}" SET "{name}" = '
        f"""jsonb_build_object('{LANG}', "{name}"->'en_US') || "{name}" """
        f'WHERE id = %s AND "{name}" IS NOT NULL',
        [record.id],
    )
