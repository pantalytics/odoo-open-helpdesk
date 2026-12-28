# pan_helpdesk

Helpdesk for Odoo 19 Community, the module `pan_helpdesk`, on top of OCA's
`helpdesk_mgmt`, `helpdesk_mgmt_sla`, `helpdesk_mgmt_merge`,
`helpdesk_mgmt_rating` and `helpdesk_ticket_close_inactive`. One of the
gap apps (odoo-mcp-pro-admin `docs/plans/gap-apps.md`): depend on the OCA,
never copy it.

## Checks

```bash
tools/ci_test.sh                                  # Docker: official odoo:19.0 image
OCA_HELPDESK=/path/to/oca/helpdesk ODOO_SRC=/path/to/odoo ODOO_PYTHON=/path/to/python tools/ci_test.sh   # no Docker
BASE_REF=origin/main tools/ci_version_bump.sh
ruff check . && ruff format --check .
```

## Rules

- Fields we add to OCA or Odoo models carry the `pan_` prefix.
- Mail Pro and AI are seams, never dependencies: `pan_ticket_from_mail` on
  the team, `pan.helpdesk.assistant` for AI.
- Bump `version` in `pan_helpdesk/__manifest__.py` on every change to the
  module. A new stored field with a default on a table the SLA cron writes
  (`helpdesk_ticket_sla`, `helpdesk_ticket`): create the column in a
  pre-migrate first.
- Tests that depend on time set both clocks (`HelpdeskCase.at`): freezegun
  for Python, `cr._now` for `create_date`.
- English for code, commits and docs. No em-dashes in user-facing text.
  Public repository: no customer names.

## Odoo Enterprise's code

Odoo Enterprise's code is confidential: never open, search, copy, quote or
summarize it, even if you can reach it. That covers `odoo/enterprise`, `+e`
source archives, the files of an Enterprise database or container, and pieces
of it in a chat, issue or search result. The same goes for another vendor's
app for the same job.

Work from Odoo's public documentation (note the page and the date in
`docs/PARITY.md`), Community's code, OCA code within its licence and with
credit, and what users say they need. Names and types of fields in a database
that is migrated are for the migration only.

If you did see some of it: stop, change nothing in this repository, and report
what you saw. Never remove a `Claude-Session` line from a commit.
