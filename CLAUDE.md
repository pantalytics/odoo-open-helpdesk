# pan_helpdesk

Helpdesk for Odoo 19 Community, the module `pan_helpdesk`, on top of OCA's
`helpdesk_mgmt`, `helpdesk_mgmt_sla`, `helpdesk_mgmt_merge`,
`helpdesk_mgmt_rating` and `helpdesk_ticket_close_inactive`. One of the
gap apps (odoo-mcp-pro-admin `docs/plans/gap-apps.md`): depend on the OCA,
never copy it; read Odoo Enterprise if useful, never copy it (OEEL-1).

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
