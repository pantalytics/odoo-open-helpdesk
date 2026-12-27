# Scenarios

What people do with this helpdesk, and what goes wrong while they do it. The last
column says how each was run:

- `unit`: an Odoo test in the `tests/` of the module, run by `tools/ci_test.sh`
- `http`: an Odoo test that opens the pages, same place
- `browser`: `tools/e2e/run.cjs`, with the number of the check
- `hand`: run once on a lab database (December 2026), not kept as a script
- `✗`: does not do what is expected, or nobody ran it, with the reason

The browser checks need Node with Playwright and a database you can throw away, with
demo data and `admin`/`admin`:
`BASE=http://127.0.0.1:8069 DB=mydb node tools/e2e/run.cjs`. Exit code 1 when one fails.

## Mail in

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| E01 | Customer | Mails the team's address | One ticket of that team, stage New, channel Email | unit `test_mail_to_the_team_address_is_a_ticket` |
| E02 | Customer | Answers the acknowledgement | Same ticket | unit same |
| E03 | Customer | Answers, and the mail program drops the headers | Goes to the team's address: a new ticket, not refused | unit `test_acknowledgement_is_answered_to_the_team` |
| E04 | Customer | Empty subject, or only spaces | Ticket "No Subject" | unit `test_odd_mails_are_tickets` |
| E05 | Customer | Subject of 5000 characters | Ticket | unit same |
| E06 | Customer | HTML, emoji or Hebrew in subject and name | Text, never HTML | unit same |
| E07 | Unknown sender | No From, or one that is no address | Ticket without a contact | unit same |
| E08 | Scanner | A mail that is only a PDF | Ticket | unit same |
| E09 | Customer | Empty body | Ticket | unit same |
| E10 | Customer | Broken UTF-8 or a NUL byte | Ticket | hand |
| E11 | Customer | A character set that does not exist | Ticket | ✗ Odoo's mail parser stops with an error, on every app |
| E12 | Customer | Attachments: empty, broken, `../` or HTML in the name | Kept, as files of the ticket | unit `test_strange_attachments` |
| E13 | Customer | 12 MB attachment | Kept | hand |
| E14 | Mail server | Delivers the same mail twice | One ticket | unit `test_the_same_mail_twice_is_one_ticket` |
| E15 | A robot | 25 mails in a row from one address | 20 tickets, then it stops | unit `test_flood_of_one_sender_stops` |
| E16 | Mail server | Bounce from MAILER-DAEMON | No ticket | hand |
| E17 | A program | `Auto-Submitted` or `Precedence: bulk` | Ticket, no acknowledgement: no mail loop | unit `test_no_acknowledgement_to_a_program` |
| E18 | Customer | Out-of-office on a waiting ticket | Stays where it is | unit `test_automatic_mail_reopens_nothing` |
| E19 | Customer | Team in Cc, a colleague of ours in it too | Ticket, the colleague follows | unit `test_team_in_cc` |
| E20 | Customer | One mail to two teams | A ticket for each | hand |
| E21 | Colleague | Forwards a customer's mail to the team | Ticket, with the colleague as contact | hand |
| E22 | Customer | Answers a mail of a ticket that was merged | On the ticket that is left | unit `test_answer_on_a_merged_ticket` |
| E23 | Customer of company B | Mails a team of every company | Ticket of company B when a member works there, else as any other; who gets it can open it | unit `test_customer_of_another_company` |
| E24 | Customer | Mails a team that is archived | Still a ticket | hand |
| E25 | Customer | Mails a team whose working hours have no hours | Ticket, SLA without a deadline | unit `test_working_hours_without_hours` |
| E26 | Stranger | Answers a closed ticket | Does not reopen, one activity | unit `test_somebody_else_answers_a_closed_ticket` |
| E27 | Customer | Answers an archived ticket | Out of the archive, with the answer; an out-of-office leaves it there | unit `test_answer_on_an_archived_ticket` |
| E28 | Mail gateway, customer, employee | Update a ticket over the API | Updating a ticket asks for edit rights; an answer by mail still works | unit `test_updating_a_ticket_asks_for_edit_rights` |
| E29 | Stranger | Mails for the first time, then again | A contact with the name from the mail, customer of both tickets, greeted by name | unit `test_stranger_becomes_a_customer`, hand |
| E30 | Agent | Opens the message box on a ticket without a customer | Looking for who to write to changes nothing | unit `test_looking_for_recipients_changes_no_customer` |
| E31 | Colleague of the customer, in Cc | Answers the first mail | Same ticket | hand |
| E32 | Agent | Answers from their own mail program | Same ticket, first response stamped, In Progress | hand |
| E33 | Mail server | Refuses our mail | The ticket is made, the message shows that it failed | hand |

## Working on tickets

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| T01 | Agent | Opens Helpdesk | The queue | browser A01 |
| T02 | Agent | New ticket by phone, double click on save | One ticket, own team | browser A02 |
| T03 | Agent | Saves without a title | Says what is missing, nothing saved | browser A03 |
| T04 | Agent | Goes back with half a ticket | Nothing left behind | browser A04 |
| T05 | Agent | HTML, emoji, right-to-left in the title | Shown as text | browser A05 |
| T06 | Agent | First reply | New becomes In Progress, first response stamped | browser A06, unit `test_agent_reply_is_the_first_response` |
| T07 | Agent | Two tabs on one ticket, a change in each | Both kept | browser A10 |
| T08 | Agent | Network gone while saving | What was typed stays, saved when it is back | browser A11 |
| T09 | Agent | Saves a ticket somebody deleted | Said in words | browser A12 |
| T10 | Agent | On a phone, 390 pixels | Fits, title and stage shown | browser A13 |
| T11 | Agent | Moves a ticket to a team that assigns | Somebody of that team gets it, also when the form emptied the assignee | unit `test_ticket_that_moves_is_handed_out`, `test_team_changed_in_the_form` |
| T22 | Agent | Empties Assigned user, same team | Stays empty | unit `test_team_changed_in_the_form` |
| T23 | Agent | Takes the team off a ticket, or one without working hours | Saved, no deadline | unit `test_no_working_hours_at_all` |
| T12 | Agent | Moves a ticket that has an assignee | Assignee stays | unit `test_handing_over_a_ticket` |
| T13 | Agent | Reopens a closed ticket | No closed date, customer can close again | unit `test_open_again_is_not_closed`, browser P10 |
| T14 | Agent | Opens a ticket of another company by its address | Not shown | browser O02 |
| T15 | Agent | Another language | Works | browser O01, O03 |
| T16 | Agent | Dutch: our screens, mails and errors, and those of OCA we show | In Dutch; a mail in the language of who gets it | unit `test_dutch.py`, browser P15 |
| T20 | Agent | Another language than Dutch | English where OCA has none | ✗ Dutch only |
| T21 | Agent | Types only a title for a caller, double click on Save | One ticket, no description asked | browser A16 |
| T17 | Agent | Looks for Configuration | Not there | browser A14 |
| T18 | Agent | Queue with no ticket in it | Empty list, no error | browser O01 |
| T19 | Agent | Queue of 5000 tickets | Opens within a few seconds | hand, 3.5 s |
| T20 | Agent | Copies a ticket | New ticket, clocks start again | hand |
| T21 | Two agents | Change the same field at once | Last one wins | ✗ not run: Odoo's own behaviour |
| T24 | Agent | Chooses a company as customer | Contact person stays empty, a mail greets the company; tickets from before 19.0.1.6.2 keep the name they had | unit `test_company_is_no_contact_person` |
| T25 | Customer | Signs in to the portal as a company and sends a ticket | Contact person stays empty | unit `test_company_in_the_portal` |
| T26 | Agent who sees own or team tickets | Hands an unassigned ticket to another team or colleague in the form | Saved, no error, also when it goes out of sight | unit `test_handing_over_in_the_form`, hand in the browser |
| T27 | Agent without the right to make contacts | Answers somebody who is no contact yet | The mail goes out, a contact is made; an address typed by hand makes none | unit `test_answer_to_somebody_who_is_no_contact_yet`, hand in the browser |
| T28 | Two agents | Press Assign to me on the same ticket | The second one hears who has it | unit `test_two_agents_take_the_same_ticket`, hand in the browser |
| T29 | Agent | Picks another team on a phone, taps its name | The team is filled in, the ticket stays open | unit `test_picking_a_team_on_a_phone`, hand in the browser |
| T30 | Administrator | Opens a ticket with every app next to Helpdesk installed | Two buttons and the rest under ⋮, the stages stay in sight | hand in the browser |

## Merging

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| G01 | Agent | Merges two tickets, double click | One left, one note, the other archived | browser A09 |
| G02 | Agent | Esc in the dialog | Nothing merged | browser A09 |
| G03 | Agent | Selects one ticket | Refused in words, no mail | browser A08, unit `test_merge_needs_two` |
| G04 | Agent | Tickets of two customers | Refused in words | unit `test_merge_is_of_one_customer` |
| G05 | Agent | Into a new ticket | Keeps the customer | unit `test_merge_into_a_new_ticket_keeps_the_customer` |
| G06 | Customer | Gets mail about it | One | unit `test_merge_mails_the_customer_once` |
| G07 | Customer | Opens the link to the merged ticket | The ticket that is left | http `test_link_to_a_merged_ticket`, browser P11 |
| G08 | Another customer | Opens that link | Sees nothing | http same |
| G09 | Agent | Takes the merged ticket out of the archive | Answers go to it again | unit `test_answer_on_a_merged_ticket` |
| G10 | Agent | Opens the merged ticket in the archive | Merged into, with the ticket that is left | unit same |
| G11 | Agent | Merges a ticket with activities on it | They go along | hand |
| G12 | Two agents | Merge the same two tickets, each the other way | The second one hears it was done | unit `test_merged_crosswise` |
| G12 | Agent | Merges a late ticket into a new one, or into one that is there | Stays late, the time it waited goes along | unit `test_late_ticket_merged_into_a_new_one`, `test_waiting_time_goes_along` |

## SLA clocks

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| S01 | Agent | Ticket outside working hours | Counts from the next opening | unit `test_deadlines_follow_working_hours` |
| S02 | Agent | Over Easter Monday and the change to summer time | The right hour | unit `test_summer_time_and_a_holiday` |
| S03 | Agent | Over the change to winter time | The right hour | hand |
| S04 | Agent | Ticket waits for the customer | Clock stands still | unit `test_time_on_hold_stays_off_the_clock` |
| S05 | Agent | Another priority, team or category | The SLAs that go with it | unit `test_sla_follows_the_priority` |
| S06 | Agent | To a team without SLAs | No SLAs | unit `test_sla_goes_with_a_team_that_has_none` |
| S07 | Job | Warns, then marks the breach, runs twice | One activity each | unit `test_warning_then_breach` |
| S08 | Job | Assignee left the company | Leader or a member gets it | unit `test_breach_of_somebody_who_left` |
| S09 | Job | Nobody assigned, no leader | A member gets it | unit `test_breach_with_nobody_but_a_member` |
| S10 | Agent | Answers late, then reopens | Late stays late | unit `test_late_answer_stays_late` |
| S11 | Agent | Late ticket in queue and form | Red, and says so | browser A07 |
| S12 | Manager | New SLA with only name and stage | 8 hours, not zero | browser M01, unit `test_new_sla_has_time` |
| S13 | Manager | Filter on a field that is gone later | Ticket comes in without that SLA, the manager hears of it once | unit `test_filter_that_no_longer_works` |
| S14 | Job | 5000 open tickets | Done in seconds | hand, 1 s |
| S15 | Agent | Moves a ticket to a team with other working hours, same SLA | Deadline on the hours of the new team; an SLA that was met or missed stays as it was | unit `test_deadline_goes_with_the_hours_of_the_team` |
| S16 | Manager | Changes the hours of an SLA | Open tickets follow; what was met or missed stays | unit `test_open_tickets_follow_the_hours`, `test_missed_before_the_job_saw_it` |

## Assignment

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| D01 | Team | In turn | Each member in turn | unit `test_in_turn` |
| D02 | Team | Fewest open | That one | unit `test_fewest_open` |
| D03 | Member | Is on leave | Skipped until back, also in the weekend before it and early on its first morning | unit `test_member_on_leave_is_skipped`, `test_leave_that_starts_when_the_team_opens` |
| D08 | Member | Works part-time | Skipped on a day without hours left | unit `test_part_time_member` |
| D04 | All members | Are on leave | Somebody gets it all the same | unit same |
| D05 | Member | Archived | Gets nothing | unit `test_member_who_left_gets_nothing` |
| D06 | Team | No members left | Ticket stays unassigned | unit same |
| D07 | Archived colleague | Still has open tickets | Handed out by the team's method, else unassigned and somebody is told | unit `test_colleague_who_leaves_a_team_that_assigns`, `test_colleague_who_leaves_a_team_by_hand` |
| D09 | Team | 6 tickets made at once | Shared out as one by one | hand |
| D10 | Team that assigns by hand | A new ticket comes in | Who the team names hears of it | unit `test_new_ticket_nobody_has`, `test_no_match_and_moved` |
| D11 | Team | By tag | Who goes with the tag; nobody for it: unassigned | unit `test_tag_of_a_new_ticket`, `test_tag_that_comes_later`, `test_tag_of_who_left_the_team` |

## Customer portal

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| P01 | Customer | Double click on Submit | One ticket | browser P01 |
| P02 | Customer | Refreshes after it | No second one | browser P02 |
| P03 | Customer | On a phone | Fits, shows the number | browser P03 |
| P04 | Customer | Empty form | Not sent | browser P04 |
| P05 | Customer | Subject of spaces | "No Subject" | browser P05, http `test_subject_of_spaces_gets_a_name` |
| P06 | Customer | HTML in subject and text | Text | browser P06 |
| P07 | Customer | Empty file, odd name, two files | Kept | browser P07 |
| P08 | Customer | 20 MB file | Kept | hand |
| P09 | Customer | Other customer's ticket by its number | Not shown, not closed | browser P08, http `test_customer_sees_own_tickets_only` |
| P10 | Customer | Guesses a token, posts on it, reads over the API | Refused | hand |
| P11 | Customer | Types a close link by hand | A page, no error | browser P09, http `test_close_link_somebody_typed` |
| P12 | Customer | Types nonsense after `/my/tickets?sortby=` | A page | http `test_list_with_nonsense_in_the_address` |
| P13 | Customer | Closes the ticket | "My question is solved" closes it at once, button gone | browser P10 |
| P17 | Customer | Withdraws the question | Asked first; Go back changes nothing | browser P14 |
| P18 | Customer | Opens a closed ticket | Says that a message brings it back, when it does | http `test_closed_ticket_says_how_to_go_on` |
| P14 | Customer | Message, double click on Send | One message | browser P12 |
| P15 | Customer | Ticket of a team customers do not see | Not in the portal, not by link | http `test_team_customers_do_not_see` |
| P19 | Customer without an account | Closes the ticket on the page from the mail | Closed; refused without the token | http `test_customer_without_an_account_closes`, hand in the browser |
| P20 | Customer | Is signed out while writing, presses Submit | Back at the form after signing in; what was typed is gone | http `test_signed_out_while_writing`, hand in the browser |
| P21 | Customer | Searches, groups, sorts and pages through the tickets | A page each time | hand in the browser |
| P22 | Customer | Goes back after Submit and sends again within 10 minutes | One ticket, new files added | http `test_sent_again_after_going_back` |
| P16 | Visitor | Any of these pages | Sign in | hand |

## Ratings

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| R01 | Customer | Rates by the link, no account | Kept | browser O04 |
| R02 | Customer | Uses the link again | Second one counts, one rating | browser O05, http `test_rating_by_link` |
| R03 | Another customer, signed in | Opens the link | No form | http same |
| R04 | Customer | Rates a waiting ticket | Does not reopen it | unit `test_rating_reopens_nothing` |

## Closing inactive tickets

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| C01 | Job | Runs daily, skips the day of the warning | One warning, a day later | unit `test_warned_once_then_closed_with_one_mail` |
| C02 | Job | Runs twice on a day | One warning | unit same |
| C03 | Job | Closes | One mail, not two | unit same |
| C04 | Customer | Wrote yesterday | Not closed, counts from then | unit `test_customer_wrote_yesterday` |
| C05 | Job | One ticket fails | The others are closed | unit `test_one_that_fails_does_not_stop_the_others` |
| C06 | Job | Dies halfway | What it did stays, the next run does the rest, no double mails | unit `test_job_that_dies_does_it_again`, `test_large_backlog_takes_more_runs`, hand: killed in a run of 5000 |
| C07 | Manager | Deletes the warning's template | No warning, no error | unit `test_warning_without_a_template` |
| C08 | Job | 5000 due tickets, 50 per commit | Done over several runs, one mail per ticket | hand, with a cron worker |
| C09 | Manager | Switches it on with years of old tickets | They get a warning first | unit `test_switched_on_with_old_tickets` |
| C10 | Customer | Out-of-office on the warning, also one that only says a program sent it | Closes all the same | unit `test_out_of_office_on_the_warning`, `test_answer_at_once_on_the_warning` |
| C11 | Manager | No stage to close in | No mail, ticket stays | unit `test_no_stage_to_close_in` |
| C12 | Job | Warned the day before the upgrade | No second warning | unit `test_warned_before_the_upgrade` |
| C13 | Customer behind a forwarder | Answers the warning an hour later or more | Stays open | unit `test_forwarder_on_the_warning` |
| C14 | Customer | Writes while a long run is going | Stays open | unit `test_customer_writes_while_the_job_runs` |

## Private teams and followers

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| A01 | Agent, manager outside the team | Looks for tickets of a private team, in lists, reports and names on links | Nothing | unit `test_who_sees_it`, `test_everything_that_goes_with_it`, `test_name_on_a_link_to_it`, `test_private_team` |
| A02 | Agent | Follows all tickets of a team | Hears of new and moved ones, until they stop following one | unit `test_new_and_moved_tickets`, `test_who_stopped_following_stays_away` |
| A04 | Agent | Writes the merged-into, lead or coupon of a record over RPC to open somebody else's | Refused | unit `test_merged_into_is_written_by_a_merge_only`, `test_lead_is_written_by_the_conversion_only`, `test_code_of_another_coupon` |
| A03 | Customer, agent without sales rights | Reads fields of other OCA apps over RPC | Refused; the ticket itself opens | unit `test_fields_of_other_oca_modules` |

## Reports

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| R05 | Agent | Opens Tickets Analysis | Only tickets they may read, hours are working hours | unit `test_a_line_is_for_who_may_read_the_ticket`, `test_hours_of_a_ticket` |
| R06 | Manager | Opens SLA Status Analysis | Failed, in progress and reached per SLA | unit `test_failed_in_progress_and_reached` |
| R07 | Customer | Rates a team that shows ratings internally only | Not on the portal | unit `test_visible_internally_only` |
| R08 | Agent | Looks at own numbers and sets a target | Own tickets, today in own time zone | unit `test_today_and_the_last_seven_days`, `test_targets_are_your_own` |
| R09 | Manager | Upgrades 10,000 tickets | Hours are filled in, seconds | hand, 4.7 s |

## Website, live chat, forum and courses

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| W1 | Visitor | Sends the form of a team | One ticket, channel Web, acknowledgement by mail | http `test_visitor_sends_a_ticket`, `test_visitor_gets_the_acknowledgement` |
| W2 | Robot | Posts fields that are not on the form | Ignored | http `test_only_these_fields` |
| W3 | Visitor | Page of a team that is unpublished, private or hidden | Not found | http `test_page_of_a_team_that_is_not_published`, `test_team_that_is_hidden_or_archived_leaves_the_website` |
| W4 | Visitor | Types the address of a known customer | Ticket for that customer, the page gives nothing away | http `test_address_of_a_contact` |
| W5 | Visitor | Sends twice | One ticket | http `test_sent_twice_is_one_ticket` |
| W6 | Visitor | More than 10 files or 25 MB | Refused in words | http `test_too_many_or_too_large` |
| W7 | Robot | Floods, also with the address of a customer | Stops; that customer can still send, signed in and by mail | http `test_flood_of_one_address_stops`, `test_flood_with_the_address_of_a_customer`, `test_flood_of_one_visitor_with_many_addresses` |
| W10 | Visitors | An office or a CDN: all from one address | 100 forms in two hours, `pan_helpdesk_website.forms_per_address`; with a proxy, let it pass on the real address | http `test_flood_of_one_visitor_with_many_addresses` |
| W8 | Manager | Adds a field in the website editor | On the ticket | http `test_field_the_user_added` |
| L1 | Agent | `/ticket` in a live chat | Ticket with the conversation | unit `test_command_makes_a_ticket` |
| L2 | Visitor | Chatbot asks and makes a ticket | Ticket, contact by address | unit `test_ticket_from_the_chatbot` |
| L3 | Colleague without rights | `/ticket` | Refused | unit `test_command_of_who_may_not` |
| F1 | Visitor | Searches on the team's page | Only what they may see | http `test_a_visitor_finds_what_the_forum_shows_them` |
| F2 | Agent | Shares a ticket on the forum | A question, linked | unit `test_share_a_ticket` |
| F3 | Agent | Makes a ticket from a question | Ticket, linked | unit `test_ticket_from_a_question` |

## After sales, leads, tasks, visits, hours and texts

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| V01 | Agent | Refund, return, repair, coupon | Made from the ticket, on it, and the customer's only | unit `test_reverse`, `test_return`, `test_repair`, `test_coupon` |
| V02 | Agent without rights in that app | Same | No button, no error | unit `test_agent_without_invoicing`, `test_agent_without_stock`, `test_rights_and_switch` |
| V03 | Manager | Switches one off for a team | Gone there | unit `test_switch` |
| V04 | Colleague in Invoicing | Opens a credit note of a private ticket | The number, not the subject | unit `test_private_team` |
| V05 | Agent without sales rights | Converts a ticket; the customer answers by mail | The answer is on the lead | unit `test_agent_without_sales_rights_opens_the_form`, `test_answer_by_mail_goes_to_the_lead` |
| V06 | Agent | Task from a ticket, ticket from a task | Linked both ways | unit `test_task_from_a_ticket`, `test_ticket_from_a_task` |
| V07 | Agent, worker | Plans a visit; the worker completes it | Ticket stays open until then, the worker needs no helpdesk rights | unit `test_a_planned_visit_keeps_the_ticket_open`, `test_worker_completes_without_seeing_the_ticket` |
| V08 | Agent | Logs 5 hours on 3 prepaid | -2:00 in red; on the portal only if the team allows it | unit `test_remaining_hours_while_typing`, `test_customer_reads_no_hours_or_orders` |
| V09 | Agent | Moves a ticket twice to a stage with a text message | One text | unit `test_once_to_the_phone_on_the_ticket` |
| V11 | Visitor | Types a phone number in the website form or the chatbot | No text message to it; the mail goes out | unit `test_stranger_makes_us_text_nobody` |
| V12 | Manager | Switches on Time Billing after years of tickets | Closed tickets and those with hours stay off the customer's prepaid hours | unit `test_time_billing_starts_today` |
| V13 | Agent | Merges tickets with hours on an order | The hours stay on their order | unit `test_merge_keeps_the_hours_on_their_order`, `test_merge_of_two_orders` |
| V14 | Agent | Corrects the customer of a ticket with hours | The first customer has the prepaid hours back | unit `test_customer_later_or_another_one` |
| V15 | Manager | Deletes a ticket with hours | Refused, archive instead | unit `test_ticket_with_hours_is_not_deleted` |
| V16 | Agent | Refunds a paid invoice twice, also from another ticket | Refused | unit `test_credited_in_full` |
| V17 | Agent | Merges tickets with a sales order, product or task | On the ticket that stays | unit `test_merge_takes_the_task_along`, `test_order_goes_along_in_a_merge` |
| V18 | Agent | Throws the mail with a coupon away and starts again | The same coupon | unit `test_mail_thrown_away` |
| V19 | Agent | Double click on Create Ticket in a live chat | One ticket | hand in the browser |
| V20 | Agent | Makes a task of a ticket with hours on an order | Only in a project that takes those hours; they stay on their order | unit `test_task_leaves_the_hours_on_their_order` |
| V23 | Agent | Puts one hour line, or the whole ticket, in a project that is not billed | The one line comes off the order; hours of a whole ticket stay on it, with a note | unit `test_hours_made_internal_are_not_billed` |
| V21 | Agent without sales rights | Duplicates a ticket with a sales order | A copy, without the order | unit `test_agent_without_sales_rights_copies_a_ticket` |
| V22 | Agent | Names the coupon of another customer over RPC | No code | unit `test_code_of_another_coupon` |
| V10 | Everybody | A real text message through a provider | Arrives | ✗ nobody ran it: costs credits |

## Set-up, install and removal

| Id | Who | What | Expected | How |
|---|---|---|---|---|
| I01 | Manager | Deletes working hours in use | Refused in words | browser M02, unit `test_what_the_clock_needs_cannot_go` |
| I02 | Manager | Deletes a stage with tickets | Refused in words | browser M03 |
| I03 | Manager | Deletes the stage of an SLA | Refused | unit `test_what_the_clock_needs_cannot_go` |
| I04 | Manager | SLAs without working hours | Refused in words | browser M04, unit `test_sla_needs_working_hours` |
| I05 | Manager | Hides a team from customers | Its place in the form goes too | browser M05 |
| I06 | Manager | Opens dashboard, settings, teams, SLAs, report | No error | browser M06 to M10 |
| I07 | Manager | Installs on an empty database | Team, address, SLAs | unit `test_install_gives_a_working_helpdesk` |
| I08 | Manager | Installs where teams and tickets are | Theirs stay as they are | unit `test_install_over_a_helpdesk_in_use` |
| I09 | Manager | `support@` is taken | Team without address | unit `test_address_that_is_taken` |
| I10 | Manager | Upgrades from 19.0.1.4.1 with tickets | Same tickets, no warnings in the log | hand |
| I14 | Manager | Upgrades from 19.0.1.5.0 with Dutch on and texts of their own | New Dutch, their own texts stay | hand, unit `test_dutch.py` |
| I11 | Manager | Uninstalls | Tickets, team, address and SLAs stay | hand, unit `test_uninstall_leaves_the_team` |
| I12 | Manager | Installs again | Works, no second team | hand |
| I13 | Manager | Ticket value in another currency | | ✗ tickets have no amounts |
| I15 | Manager | Installs or upgrades, looks at the home screen | Helpdesk has our icon of now, also where an older one of ours was; one they chose or uploaded stays | unit `test_menu_icon.py` |
| I16 | Manager | Turns Dutch on after the install | SLAs and canned replies in Dutch once most colleagues use it | unit `test_dutch_that_comes_after_the_install` |
| I17 | Manager | Uninstalls and installs again with 74 tickets | Tickets, SLAs and deadlines stay | hand |
| I18 | Manager | Upgrades from 19.0.1.6.3 with tickets | Same tickets, stages and deadlines | hand |
| I19 | Host | Installs the modules for other apps on a database in use | Tickets as they were | hand |
