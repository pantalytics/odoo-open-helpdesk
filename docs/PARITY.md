# Helpdesk against Odoo Enterprise 19

Every feature the public Odoo 19 documentation describes for the Enterprise app
Helpdesk (odoo.com/documentation/19.0, Services, Helpdesk; read December 2026),
against what this repository does. We build from that documentation, never from
Enterprise's code.

- **there**: does what the documentation describes
- **partly**: does the main thing, the last column says what is missing
- **not doing**: a choice, with the reason

"Core" is `pan_helpdesk` with the OCA modules it depends on. Any other name is a
module `pan_helpdesk_<name>` in this repository.

## Teams and tickets

| Enterprise | Status | Here | Remark |
|---|---|---|---|
| Teams, stages, kanban, list, activities | there | core | |
| Visibility: private, company, portal | there | core | Two switches: `Private` and `Customers see its tickets` |
| Follow every ticket of a team | there | core | Followers of the team |
| Assignment: as many tickets each, as many open tickets each, by tag | there | core | Who has time off is skipped; "as many each" goes in turn |
| Priority, tags, types | there | core | Types are the OCA categories |
| Merge tickets | there | core | |
| Convert to a lead or opportunity | there | crm | Customer choice, sales team, salesperson; the customer's later answers go to the lead |
| Create a task from a ticket | there | project | And a ticket from a task |
| Properties on tickets | there | core | |
| Description of the team on its page | there | website | |

## Where tickets come from

| Enterprise | Status | Here | Remark |
|---|---|---|---|
| Email alias per team | there | core | |
| Customer portal | there | core | |
| Website form per team | there | website | Extra fields through the website editor |
| Live chat: `/ticket`, chatbot step | there | livechat | |
| Search tickets from live chat | not doing | | An agent finds them in Helpdesk, in the same screen |
| WhatsApp `/ticket` | not doing | | Odoo's WhatsApp app is Enterprise only; there is nothing in Community to hang it on |
| AI drafts and suggestions | not doing | core | The seam `pan.helpdesk.assistant` is there for an AI module |

## Help center

| Enterprise | Status | Here | Remark |
|---|---|---|---|
| Forum beside the form, search, share a ticket on it, ticket from a question | there | forum | |
| Courses beside the form | there | slides | |
| Knowledge articles | not doing | | Knowledge is Enterprise only. A forum post or a website page does this job |

## SLA

| Enterprise | Status | Here | Remark |
|---|---|---|---|
| Policy by team, priority, tags, customers, stage to reach | there | core | Customers through the filter |
| Policy by service on the sales order | partly | timesheet | Through the filter on the order line, not a field of its own |
| Stages that do not count, working hours | there | core | |
| Deadline on the ticket, colour, warning | there | core | Also warns before the deadline |
| SLA Status Analysis | there | core | Pivot and graph; no cohort, that view is Enterprise only |

## Reporting

| Enterprise | Status | Here | Remark |
|---|---|---|---|
| Tickets Analysis | there | core | Hours to assign, to first response, to close, average to respond, until the deadline |
| Customer Ratings, by stage, internal only or on the portal | there | core | |
| Own numbers and targets on the overview | there | core | |

## After sales

| Enterprise | Status | Here | Remark |
|---|---|---|---|
| Refund | there | account | |
| Return, exchange | there | stock | |
| Repair | there | repair | |
| Coupon | there | loyalty | Only for who may make coupons in Odoo |
| Field service intervention | there | fieldservice | On OCA's Field Service; a template is chosen on the order |
| Switch each off per team | there | same | |

## Closing

| Enterprise | Status | Here | Remark |
|---|---|---|---|
| Close by the customer | there | core | |
| Close after days without activity, from chosen stages | there | core | With a warning first |
| Email per stage | there | core | |
| SMS per stage | there | sms | Text messages cost Odoo credits |

## Time

| Enterprise | Status | Here | Remark |
|---|---|---|---|
| Timesheets on tickets, timer, project of the team | there | timesheet | |
| Bill the time, prepaid and afterwards, remaining hours | there | timesheet | |
| Hours on the portal | there | timesheet | A switch per team |
| Service product that makes a ticket's order line by itself | partly | timesheet | The last line with hours left is filled in; the agent can choose another |

## What we do that the documentation does not mention

Response and resolution SLAs out of the box, first response as a measure and a
stage change, warnings before a breach, mail on a closed ticket that is never lost,
loops and floods of mail stopped, Dutch for all of it.

Written by Rutger's AI agent (Pantalytics), not reviewed by a human.
