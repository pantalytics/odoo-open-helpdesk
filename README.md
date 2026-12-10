# Helpdesk Pro for Odoo Community

A helpdesk a small team can move to from Freshdesk or Zendesk, on Odoo 19
Community. The module `pan_helpdesk` builds on the OCA helpdesk
(`OCA/helpdesk`, branch 19.0) and adds what a small company misses there.

![The queue](docs/screenshots/ticket-queue.png)

## What you get

From OCA, as is:

- Tickets, teams, stages, categories, tags and channels (`helpdesk_mgmt`)
- A ticket from every mail to a team's address, replies on the same ticket
- The customer portal: customers see and open their own tickets at `/my/tickets`
- SLA policies per team, category, tag or filter, counted on the team's
  working hours (`helpdesk_mgmt_sla`)
- Merging tickets (`helpdesk_mgmt_merge`)

Added here:

- **A working setup on install.** A Support team with the address
  `support@<your alias domain>`, SLAs switched on, the company's working
  hours, and a response and a resolution SLA for each priority (below).
- **Breach warnings.** Each SLA warns when 80% of its working hours are
  used (`Warn at (%)` on the SLA). A job every 10 minutes marks breaches
  even on tickets nobody touches (OCA only does that on a stage change),
  and both a warning and a breach leave a note on the ticket and an
  activity for the assignee, or the team leader when nobody is assigned.
  Once per SLA.
- **The queue.** Helpdesk opens on Queue: open tickets, the most overdue
  deadline first, a badge per ticket (On track, At risk, Breached, Met),
  red and amber rows. Filters: My tickets, SLA breached, SLA at risk, Due
  today. The ticket form says when the SLA is at risk or breached.
- **First response.** An agent's first reply to the customer (not an
  internal note) is stamped on the ticket and moves a New ticket to In
  Progress, which is what the response SLAs measure.
- **An acknowledgement** to the customer when a ticket comes in, with the
  ticket number and a link to the portal (the New stage's template).
- **Canned replies**: `::thanks`, `::moreinfo`, `::followup`, `::solved` in
  the chatter, shared with every helpdesk user (Odoo's own canned responses).
- A ticket that comes in by mail gets the Email channel.

![A breached ticket](docs/screenshots/ticket-form-breached.png)

### Defaults on install

All in `pan_helpdesk/data/pan_helpdesk_data.xml`, `noupdate`: change them to
fit, an upgrade does not put them back.

| Priority | First response | Resolution |
|---|---|---|
| Very high | 1 working hour | 4 working hours |
| High | 4 | 8 |
| Medium (the default) | 8 | 24 |
| Low | 8 | 40 |

Response means the ticket reached In Progress; resolution means it reached
Done (or a later stage). Time in Awaiting does not count against the
resolution SLA. Working hours are the company's (Odoo's standard 40 hours,
Monday to Friday). Warnings at 80%.

## Seams for Mail Pro and AI

Neither is a dependency; both plug in by inheriting.

- **Mail.** `helpdesk.ticket.team.pan_ticket_from_mail(msg_dict)` makes a
  ticket of a team from a parsed mail (the shape of
  `mail.thread.message_parse`), on the same road as a mail to the team's
  alias: `helpdesk.ticket.message_new`. A mail module that fetches mail
  itself, like Mail Pro, calls this instead of going through the alias
  gateway. Replies to the customer go out through Odoo's normal mail, so
  Mail Pro's outgoing routing applies as it does on any record.
- **AI.** The abstract model `pan.helpdesk.assistant` has `_triage(ticket)`
  (values to write on a ticket that just came in by mail: priority,
  category, tags, team, assignee; the SLAs follow) and
  `_suggest_reply(ticket)` (a draft answer). Both answer nothing here. An
  AI module inherits the model and overrides them.

## Layout

| Path | What it is |
|---|---|
| `pan_helpdesk/` | The Odoo module (technical name `pan_helpdesk`) |
| `tools/ci_test.sh` | Installs the module with OCA/helpdesk in a fresh database and runs its tests and OCA's. Docker by default; `ODOO_SRC=` for a local Odoo |
| `tools/ci_version_bump.sh` | Fails when the module changed and its version did not go up |
| `docs/screenshots/` | The queue and a breached ticket, from a seeded database |

## Dependencies

From [OCA/helpdesk](https://github.com/OCA/helpdesk), branch 19.0:
`helpdesk_mgmt`, `helpdesk_mgmt_sla`, `helpdesk_mgmt_merge` (tested against
`ac444a48`). They must be on the addons path. Odoo modules `mail`,
`portal` and `resource` come with Community.

## Branches

`main` is the source. `19.0` is the release branch for Odoo 19 and is
what servers install from. A release is a PR from `main` into `19.0`.

## License

The code in this repository is LGPL-3.0 (`LICENSE`). It contains no code
from OCA or from Odoo Enterprise. The OCA modules it depends on are
AGPL-3.0, so an installation that runs them together runs AGPL code; that
is the OCA's licence, not ours.
