# Helpdesk Pro for Odoo Community

A helpdesk a small team can move to from Freshdesk or Zendesk, on Odoo 19
Community. The module `pan_helpdesk` builds on the OCA helpdesk
(`OCA/helpdesk`, branch 19.0) and adds what a small company needs on top.

![The queue](docs/screenshots/ticket-queue.png)

## What you get

From OCA:

- Tickets, teams, stages, categories, tags and channels (`helpdesk_mgmt`)
- A ticket from every mail to a team's address, replies on the same ticket
- The customer portal: customers see their company's tickets and open new
  ones at `/my/tickets`
- SLA policies per team, category, tag or filter, counted on the team's
  working hours (`helpdesk_mgmt_sla`)
- Merging tickets (`helpdesk_mgmt_merge`)
- Customer ratings: a stage can mail the customer a rating request
  (`helpdesk_mgmt_rating`)
- Closing tickets nobody touched for a number of days, per team, off by
  default (`helpdesk_ticket_close_inactive`)
- A customer's answer moves the ticket to a stage you choose, per team
  (`helpdesk_ticket_partner_response`)

Added here:

- **Assignment.** Per team: by hand, each member in turn, the member
  with the fewest open tickets, or by the ticket's tags. A team can name who
  hears of a ticket nobody has, and what a colleague who leaves had open is
  handed out again. Who has time off when the team works next is
  skipped, and so is a part-timer with no working hours left that day, unless
  that is everybody. Only members who work for the ticket's company get it. A
  ticket that moves to such a team without an assignee gets one there.
- **A team on every ticket.** A new form opens in your own team. A ticket
  from the portal goes to the first team of that company with Show in portal
  form, or else to the first one customers see, so it has a stage, an SLA and
  somebody who sees it.
- **Teams customers do not see.** Without `Customers see its tickets` on the
  team, its tickets, messages and files are not in the portal, also not for
  the customer's colleagues or through a link in a mail. They still get the
  mails. A request from the portal that goes to such a team arrives as any
  other: its maker gets a page with the ticket number, and an answer by mail.
- **Private teams.** Only members see the tickets, in every list and report.
  And a colleague can follow all tickets of a team.
- **Reporting.** Tickets Analysis (hours to assign, respond and close), Customer
  Ratings, and SLA Status Analysis. Your own numbers and targets are above the
  queue.
- **SLA times in hours and minutes**, and a tab SLA on the ticket: each
  SLA with its deadline and when it was reached. On an open ticket another
  priority, team, category, tag or customer brings the SLAs that go with it.
  An answer that was in time or late stays that.
- The customer's phone number on the ticket.
- **A working setup on install**, when there is no team or ticket yet. A
  Support team with the address `support@<your alias domain>` (no address when
  that one is taken), SLAs switched on, the company's working hours, and a
  response and a resolution SLA for each priority (below). When a customer
  or a colleague of the same company answers a ticket in Awaiting or Done, it
  goes back to In Progress. An out-of-office reply or a rating does not do
  that.
- **Mail on a closed ticket is not lost.** A mail that a program sent
  (`Precedence: bulk`, `Auto-Submitted: auto-generated`) can be the customer
  behind a forwarder, and somebody from outside the customer's company, or an
  employee without helpdesk rights by mail, can have news too. Those do not reopen a ticket in Awaiting or Done: the
  assignee, the team leader or a member gets one activity to read it. A team
  with nobody in it gets the ticket back In Progress. Only on teams with Auto
  Update Ticket Stage.
- **Breach warnings.** Each SLA warns when 80% of its working hours are used
  (`Warn at (%)` on the SLA). A job every 10 minutes marks breaches, also on
  tickets nobody touches, and both a warning and a breach leave a note on the
  ticket and an activity for the assignee, or the team leader when nobody is
  assigned. Once per SLA. A closed ticket gets the note only. What was late
  before the module was installed gets neither.
- **The queue.** Helpdesk opens on Queue: open tickets, the most overdue
  deadline first, a badge per ticket (On track, At risk, Breached, On hold,
  Met), red and amber rows. Filters: SLA breached, SLA at risk, Due
  today. The ticket form says when the SLA is at risk or breached.
- **First response.** An agent's first reply to the customer, in Odoo or by
  mail (not an internal note), is stamped on the ticket and moves a New ticket
  to In Progress, which is what the response SLAs measure.
- **Dutch.** All words of this app, and those of the OCA modules it shows, which
  have little or no Dutch of their own. A mail is in the language of
  who gets it, a portal page in the one chosen there. A mail text you changed yourself stays when the
  Dutch comes in.
- **A ticket without a description.** On the phone a title is enough.
- **Closing by the customer.** The portal says "My question is solved" and
  "Withdraw my question"; the second asks first.
- **An acknowledgement** to the customer when a ticket comes in, with the
  ticket number and a link to the portal (the New stage's template). Not in
  answer to a mail marked as automatic or from a list (`Auto-Submitted`,
  `Precedence: bulk`, `junk` or `list`): that one only makes the ticket.
- **Canned replies**: `::thanks`, `::moreinfo`, `::followup`, `::solved` in
  the chatter, shared with every helpdesk user (Odoo's own canned responses).
- A ticket that comes in by mail gets the Email channel.
- **Merging by an agent.** Every agent who may edit the tickets can merge
  them, when they are all from one customer: the same contact or company, the
  same address, or without an address the same name. Otherwise it says so, and
  setting the Contact on the second ticket is the way to merge after all. A new
  ticket made of others gets the customer of the first one. The customer gets
  one mail about it. An answer to an older mail, or its portal link, goes on to
  the ticket that is left.
- **Closing inactive tickets** counts messages as well as stages: a ticket the
  customer wrote on yesterday is not inactive. An out-of-office
  reply does not count. One warning, one closing mail. A large backlog takes more than one run.
- **An answer on an archived ticket** takes it out of the archive.
- **On the portal**, the ticket number the customer knows from the mails,
  and no files of internal notes. Beside the ticket: a button per stage with
  Close from portal, and who works on it.
- **Who sees what**, below.

![A breached ticket](docs/screenshots/ticket-form-breached.png)

### Who sees what

The same on the screen and over the API. `tests/test_access.py` holds it.

| | Visitor | Customer (portal) | Employee without helpdesk rights | Helpdesk user | Manager |
|---|---|---|---|---|---|
| Tickets | no | own company's, of teams customers see | those they follow | own and unassigned, of their teams, or all: by their right | all |
| Internal notes, SLAs and first response on a ticket | no | no | notes, due date and first response, on a ticket they follow | as the ticket | as the ticket |
| SLA policies | no | no | no | read | change |
| Tickets Analysis | no | no | no | as the ticket | as the ticket |
| SLA report | no | no | no | no | own companies |
| Ratings of tickets | no | no | no | as the ticket | as the ticket |
| Teams | no | teams customers see | read | read | change |
| Stages, categories | read | read | read | read | change |
| Channels, tags | no | no | read | read | change |

Tickets, teams, categories, channels and tags of another company are for that
company only.

### Defaults on install

The team and its SLAs come from `pan_helpdesk/hooks.py`, the mail and the
canned replies from `pan_helpdesk/data/pan_helpdesk_data.xml`. Change or
delete them: an upgrade does not put them back. In a helpdesk that already
had a team or a ticket, only the mail template and the canned replies are
added; choose the template on a stage to use it. Settings, Helpdesk says so
too. A team that was there before
19.0.1.2.0 does not reopen tickets by itself: switch on Auto Update Ticket
Stage on the team.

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

### Upgrading from before 19.0.1.3.0

Until then customers saw their tickets of every team in the portal. A team
without Show in portal form can be one for colleagues only, so after the
upgrade its tickets are **not** in the portal, and a note on the team says so.
Switch on `Customers see its tickets` on the team if customers may follow them
there. Teams with Show in portal form stay as they were. From 19.0.1.3.0 on,
an upgrade leaves the choice alone.

### Uninstalling

Tickets, their messages, the teams with their address and the SLAs stay, also
the Support team it made. With the module go:

- the acknowledgement mail and the four
  canned replies;
- its fields: assignment method, minutes and warnings of SLAs, reached and
  first response dates, the phone number on the ticket;
- `Customers see its tickets`: **customers then see their tickets of every
  team in the portal;**
- the limits under "Who sees what".

## With your other apps

Each is a module of its own in this repository. Most install themselves when both
apps are there.

| Module | With | What it does |
|---|---|---|
| `pan_helpdesk_website` | Website | A page per team with a ticket form for visitors without a login |
| `pan_helpdesk_forum` | Forum | Forums on that page, a ticket shared on the forum, a ticket from a question |
| `pan_helpdesk_slides` | eLearning | Courses on that page |
| `pan_helpdesk_livechat` | Live Chat | `/ticket` in a chat, and a chatbot step that makes a ticket |
| `pan_helpdesk_crm` | CRM | Convert a ticket to a lead or opportunity |
| `pan_helpdesk_project` | Project | A task from a ticket, a ticket from a task |
| `pan_helpdesk_account` | Invoicing | A credit note from a ticket |
| `pan_helpdesk_stock` | Inventory | A return or an exchange from a ticket |
| `pan_helpdesk_repair` | Repairs | A repair order from a ticket |
| `pan_helpdesk_loyalty` | Discount & Loyalty | A coupon for the customer |
| `pan_helpdesk_sms` | SMS | A text message when a ticket reaches a stage |
| `pan_helpdesk_fieldservice` | OCA Field Service | A visit planned from a ticket. Needs [OCA/field-service](https://github.com/OCA/field-service) on the addons path |
| `pan_helpdesk_timesheet` | Timesheets and Sales | Hours on tickets, prepaid hours, billing. Needs [OCA/timesheet](https://github.com/OCA/timesheet) and never installs itself |

**A database that is in use** does not get them by an update: Odoo looks at
modules that install themselves only when an app is installed. Install them there
by hand, or with `-i`.

A lead made from a ticket of a private team carries its conversation, and Sales can
read that: the agent who converts it decides.

## Against Odoo Enterprise

[`docs/PARITY.md`](docs/PARITY.md) has every feature of the Enterprise app next to
ours. Not there: Knowledge articles and WhatsApp, whose apps are Enterprise only,
and the cohort view.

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
| `pan_helpdesk_*/` | What it does with other apps, one module each |
| `docs/PARITY.md` | Every feature of the Enterprise app next to ours |
| `tools/ci_test.sh` | Installs the module with OCA/helpdesk in a fresh database and runs its tests and OCA's. Docker by default; `ODOO_SRC=` for a local Odoo |
| `tools/e2e/run.cjs` | Uses the helpdesk in a browser as an agent, a manager and a customer, on a database you can throw away |
| `docs/SCENARIOS.md` | What people do with it and what goes wrong, and how each was run |
| `tools/ci_version_bump.sh` | Fails when a module changed and its version did not go up |
| `docs/screenshots/` | The queue and a breached ticket, from a seeded database |

## Dependencies

From [OCA/helpdesk](https://github.com/OCA/helpdesk), branch 19.0:
`helpdesk_mgmt`, `helpdesk_mgmt_sla`, `helpdesk_mgmt_merge`,
`helpdesk_mgmt_rating`, `helpdesk_ticket_close_inactive`,
`helpdesk_ticket_partner_response` (tested against `8f86e2e`). They must be on the addons path. Odoo modules `mail`,
`portal` and `resource` come with Community.

## Branches

`main` is the source. `19.0` is the release branch for Odoo 19 and is
what servers install from. A release is a PR from `main` into `19.0`.

## License

The code in this repository is LGPL-3.0 (`LICENSE`). It contains no code
from OCA or from Odoo Enterprise. The OCA modules it depends on are
AGPL-3.0, so an installation that runs them together runs AGPL code; that
is the OCA's licence, not ours.

Written by Rutger's AI agent (Pantalytics), not reviewed by a human.
