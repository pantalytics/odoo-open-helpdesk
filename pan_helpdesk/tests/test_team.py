# Copyright 2026 Pantalytics
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime, timedelta

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import Form, new_test_user, tagged

from .common import HelpdeskCase

HELPDESK = "helpdesk_mgmt.group_helpdesk_"
COMMENT = {"message_type": "comment", "subtype_xmlid": "mail.mt_comment"}
MONDAY_9 = datetime(2026, 12, 7, 9, 0)


class TeamCase(HelpdeskCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        def user(login, group="user", **values):
            return new_test_user(
                cls.env,
                login,
                groups=HELPDESK + group,
                email=f"{login}@ours.example.com",
                **values,
            )

        cls.bo, cls.cem = user("bo-member"), user("cem-member")
        cls.lea, cls.sam = user("lea-leader"), user("sam-sales")
        cls.mona = user("mona-manager", "manager")
        cls.team.write(
            {"user_ids": [Command.set((cls.bo | cls.cem).ids)], "user_id": cls.lea.id}
        )
        Tag = cls.env["helpdesk.ticket.tag"]
        cls.price, cls.network, cls.other = Tag.create(
            [{"name": name} for name in ("Price", "Network", "Other")]
        )

    def new(self, **values):
        vals = {"name": "No signal", "team_id": self.team.id}
        vals["partner_id"] = self.customer.id
        return self.env["helpdesk.ticket"].create({**vals, **values})

    def elsewhere(self, **values):
        return self.team.copy({"name": "Elsewhere", "alias_name": False, **values})


@tagged("post_install", "-at_install")
class TestAssignByTag(TeamCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team.write(
            {
                "pan_assign_method": "tags",
                "pan_tag_line_ids": [
                    Command.create(
                        {
                            "tag_ids": [Command.set(tags.ids)],
                            "user_ids": [Command.set(users.ids)],
                        }
                    )
                    for tags, users in (
                        (cls.price, cls.bo),
                        (cls.network, cls.bo | cls.cem),
                    )
                ],
            }
        )

    def tagged(self, *tags, **values):
        ids = [tag.id for tag in tags]
        return self.new(tag_ids=[Command.set(ids)], **values)

    def test_tag_of_a_new_ticket(self):
        self.assertFalse(self.new().user_id)
        self.assertFalse(self.tagged(self.other).user_id)
        self.assertEqual(self.tagged(self.other, self.price).user_id, self.bo)
        self.assertEqual(self.tagged(self.network).user_id, self.cem, "has fewest")

    def test_tag_that_comes_later(self):
        ticket = self.new()
        ticket.with_user(self.sam).tag_ids = self.other
        self.assertFalse(ticket.user_id)
        ticket.with_user(self.sam).tag_ids |= self.price
        self.assertEqual(ticket.user_id, self.bo)

    def test_tag_takes_no_ticket_away(self):
        ticket = self.new(user_id=self.cem.id)
        ticket.tag_ids = self.price
        self.assertEqual(ticket.user_id, self.cem)
        ticket.write({"tag_ids": [Command.link(self.network.id)], "user_id": False})
        self.assertFalse(ticket.user_id, "emptied by hand in the same save")
        ticket.tag_ids -= self.price
        self.assertFalse(ticket.user_id, "nothing was added")

    def test_tag_of_what_is_closed_or_archived(self):
        closed, gone = self.new(), self.new()
        closed.stage_id = self.stage_done
        gone.active = False
        (closed | gone).tag_ids = self.price
        self.assertFalse((closed | gone).user_id)

    def test_tag_of_who_left_the_team(self):
        self.team.user_ids -= self.bo
        self.assertFalse(self.tagged(self.price).user_id)
        self.assertEqual(self.tagged(self.network).user_id, self.cem)

    def test_ticket_that_moves_to_a_team_with_tags(self):
        by_hand = self.elsewhere(pan_assign_method="manual")
        ticket = self.tagged(self.price, team_id=by_hand.id)
        self.assertFalse(ticket.user_id)
        ticket.team_id = self.team
        self.assertEqual(ticket.user_id, self.bo)

    def test_tag_in_the_form_of_who_loses_sight(self):
        """It goes to a colleague, and the form of who may see own tickets saves."""
        olly = new_test_user(self.env, "olly-own", groups=HELPDESK + "user_own")
        self.team.user_ids |= olly
        ticket = self.new()
        ticket.message_unsubscribe(ticket.message_partner_ids.ids)
        [row] = ticket.with_user(olly).web_save(
            {"tag_ids": [Command.link(self.price.id)]}, {"name": {}, "user_id": {}}
        )
        self.assertEqual(row["user_id"]["id"], self.bo.id)

    def test_team_form_and_copy(self):
        with Form(self.team) as form, form.pan_tag_line_ids.new() as line:
            line.tag_ids.add(self.other)
            line.user_ids.add(self.cem)
        self.assertEqual(self.tagged(self.other).user_id, self.cem)
        copied = self.elsewhere()
        self.assertEqual(
            copied.pan_tag_line_ids.tag_ids, self.team.pan_tag_line_ids.tag_ids
        )
        self.assertFalse(copied.pan_tag_line_ids & self.team.pan_tag_line_ids)


@tagged("post_install", "-at_install")
class TestPrivateTeam(TeamCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team.pan_private = True
        cls.emma = new_test_user(cls.env, "emma-employee", groups="base.group_user")
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "Salary",
                "team_id": cls.team.id,
                "partner_id": cls.customer.id,
                "priority": "3",
            }
        )
        token = cls.ticket._rating_get_access_token()
        cls.ticket.rating_apply(1, token=token, feedback="Bad")
        cls.ticket.message_unsubscribe(cls.ticket.message_partner_ids.ids)

    def assertSees(self, user, sees):
        self.env.flush_all()
        self.env.invalidate_all()
        mine = [("id", "in", self.ticket.ids)]
        Ticket = self.env["helpdesk.ticket"].with_user(user)
        self.assertEqual(Ticket.search_count(mine), int(sees), user.login)
        self.assertEqual(len(Ticket.search_read(mine, ["name"])), int(sees))
        groups = Ticket.formatted_read_group(mine, ["team_id"], ["__count"])
        self.assertEqual(sum(g["__count"] for g in groups), int(sees))
        self.assertEqual(self.ticket.with_user(user).has_access("read"), sees)

    def test_who_sees_it(self):
        for user in self.bo | self.cem | self.lea | self.mona:
            self.assertSees(user, True)
        for user in self.sam | self.emma:
            self.assertSees(user, False)
        self.team.pan_private = False
        self.assertSees(self.sam, True)

    def test_everything_that_goes_with_it(self):
        """Counters, SLA lines, ratings, messages and the customer's number."""
        ratings = [
            ("res_model", "=", "helpdesk.ticket"),
            ("res_id", "=", self.ticket.id),
        ]
        for user, sees in ((self.bo, True), (self.sam, False)):
            self.env.flush_all()
            self.env.invalidate_all()
            env = self.env(user=user)
            Line = env["helpdesk.ticket.sla"]
            lines = Line.search([("ticket_id", "=", self.ticket.id)])
            self.assertEqual(bool(lines), sees)
            self.assertEqual(env["rating.rating"].search_count(ratings), int(sees))
            messages = [
                ("model", "=", "helpdesk.ticket"),
                ("res_id", "=", self.ticket.id),
            ]
            self.assertEqual(bool(env["mail.message"].search(messages)), sees)
            self.assertEqual(self.team.with_env(env).todo_ticket_count, int(sees))
            customer = self.customer.with_env(env)
            self.assertEqual(customer.helpdesk_ticket_count, int(sees))
            opened = {
                n["name"]: n["value"] for n in env[self.team._name].retrieve_dashboard()
            }
            total = self.env["helpdesk.ticket"].search_count([("closed", "=", False)])
            self.assertEqual(opened["Open tickets"], total - (not sees))

    def test_name_on_a_link_to_it(self):
        """Odoo shows the name of what a record links to without asking for rights."""
        full = f"{self.ticket.number} - Salary"
        for user, name in (
            (self.bo, full),
            (self.mona, full),
            (self.sam, self.ticket.number),
            (self.emma, self.ticket.number),
        ):
            self.assertEqual(self.ticket.with_user(user).sudo().display_name, name)
        self.ticket.message_subscribe(self.emma.partner_id.ids)
        self.env.invalidate_all()
        self.assertEqual(self.ticket.with_user(self.emma).sudo().display_name, full)
        self.team.pan_private = False
        self.assertEqual(self.ticket.with_user(self.sam).sudo().display_name, full)

    def test_merge_and_write_are_refused(self):
        other = self.new(team_id=self.elsewhere(pan_private=False).id)
        Wizard = self.env["helpdesk.ticket.merge"].with_user(self.sam)
        both = [Command.set((other | self.ticket).ids)]
        with self.assertRaises(AccessError):
            Wizard.with_context(active_ids=other.ids).create(
                {"ticket_ids": both, "dst_ticket_id": other.id}
            ).merge_tickets()
        with self.assertRaises(AccessError):
            self.ticket.with_user(self.sam).name = "Mine"
        with self.assertRaises(AccessError):
            self.ticket.with_user(self.sam).message_post(body="x", **COMMENT)

    def test_followers_see_it(self):
        self.ticket.message_subscribe((self.sam | self.emma).partner_id.ids)
        self.assertSees(self.sam, True)
        self.assertSees(self.emma, True)

    def test_follower_of_all_tickets_sees_the_old_ones(self):
        self.team.pan_follower_ids = self.sam.partner_id
        self.assertSees(self.sam, True)

    def test_nobody_lets_himself_in(self):
        """Everybody may follow a team in its chatter. That opens no private ticket."""
        self.team.with_user(self.sam).message_subscribe(self.sam.partner_id.ids)
        self.team.message_subscribe(self.cem.partner_id.ids)
        self.assertFalse(
            self.ticket.with_user(self.sam).message_subscribe(self.sam.partner_id.ids)
        )
        self.ticket = self.new()
        self.assertSees(self.sam, False)
        self.assertIn(self.cem.partner_id, self.ticket.message_partner_ids)
        moved = self.new(team_id=self.elsewhere(pan_private=False).id)
        moved.message_unsubscribe(moved.message_partner_ids.ids)
        moved.team_id = self.team
        self.ticket = moved
        self.assertSees(self.sam, False)

    def test_member_who_goes_and_who_comes(self):
        self.assertSees(self.bo, True)
        self.team.user_ids = self.sam
        self.assertSees(self.bo, False)
        self.assertSees(self.sam, True)

    def test_ticket_for_a_private_team(self):
        """Who makes one, or hands one over, is no member and is not refused."""
        Ticket = self.env["helpdesk.ticket"].with_user(self.sam)
        made = Ticket.create({"name": "For you", "team_id": self.team.id})
        self.assertTrue(made.has_access("read"), "the maker follows it")
        moved = Ticket.create(
            {"name": "X", "team_id": self.elsewhere(pan_private=False).id}
        )
        moved.sudo().message_unsubscribe(moved.sudo().message_partner_ids.ids)
        [row] = moved.web_save({"team_id": self.team.id}, {"name": {}, "team_id": {}})
        self.assertEqual(row["team_id"]["id"], self.team.id)
        self.assertFalse(moved.has_access("read"))

    def test_own_question_of_a_colleague(self):
        self.ticket = self.new(partner_id=self.emma.partner_id.id)
        self.assertSees(self.emma, True)


@tagged("post_install", "-at_install")
class TestFollowAllTickets(TeamCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.outside = cls.env["res.partner"].create(
            {"name": "Ina Outside", "email": "ina@outside.example.com"}
        )
        cls.gone = cls.outside.copy({"name": "Gone", "active": False})
        cls.sam.notification_type = "inbox"
        cls.team.pan_follower_ids = cls.outside | cls.gone | cls.sam.partner_id

    def test_new_and_moved_tickets(self):
        expected = self.outside | self.sam.partner_id
        for ticket in (
            self.new(),
            self.new(team_id=self.elsewhere(pan_follower_ids=False).id),
        ):
            ticket.team_id = self.team
            self.assertEqual(
                ticket.message_partner_ids & (expected | self.gone), expected
            )
        without = self.elsewhere(pan_follower_ids=False)
        self.assertFalse(self.new(team_id=without.id).message_partner_ids & expected)

    def test_they_hear_of_it(self):
        ticket = self.new()
        self.env.cr.precommit.run()
        made = ticket.message_ids.notified_partner_ids
        self.assertIn(self.outside, made)
        self.assertIn(self.sam.partner_id, made)
        answer = ticket.with_user(self.bo).message_post(body="On it.", **COMMENT)
        self.assertIn(self.outside, answer.notified_partner_ids)
        note = ticket.with_user(self.bo).message_post(
            body="Pays late.", subtype_xmlid="mail.mt_note"
        )
        self.assertNotIn(self.outside, note.notified_partner_ids)

    def test_who_stopped_following_stays_away(self):
        ticket = self.new()
        ticket.message_unsubscribe(self.outside.ids)
        ticket.priority = "3"
        self.assertNotIn(self.outside, ticket.message_partner_ids)

    def test_hidden_team_stays_out_of_the_portal(self):
        pat = new_test_user(self.env, "pat-portal", groups="base.group_portal")
        self.team.pan_follower_ids |= pat.partner_id
        ticket = self.new()
        self.assertTrue(ticket.with_user(pat).has_access("read"))
        self.team.pan_portal_visible = False
        self.env.invalidate_all()
        self.assertFalse(ticket.with_user(pat).has_access("read"))
        self.assertFalse(self.env["helpdesk.ticket"].with_user(pat).search([]))
        message = ticket.message_post(body="Hello", **COMMENT)
        self.assertIn(pat.partner_id, message.notified_partner_ids)
        groups = ticket._notify_get_recipients_groups(message, "Ticket")
        buttons = {name: data.get("has_button_access") for name, _m, data in groups}
        self.assertFalse(buttons["portal"])


@tagged("post_install", "-at_install")
class TestWhoIsTold(TeamCase):
    def told(self, ticket):
        return (
            self.env["mail.message"]
            .search(
                [
                    ("model", "=", ticket._name),
                    ("res_id", "=", ticket.id),
                    ("message_type", "=", "user_notification"),
                    ("subject", "ilike", "New ticket"),
                ]
            )
            .notified_partner_ids
        )

    def test_new_ticket_nobody_has(self):
        self.assertFalse(self.told(self.new()), "off until somebody is named")
        self.team.pan_unassigned_user_ids = self.lea | self.sam
        self.assertEqual(self.told(self.new()), (self.lea | self.sam).partner_id)
        self.assertFalse(self.told(self.new(user_id=self.bo.id)))
        mine = self.env["helpdesk.ticket"].with_user(self.lea)
        ticket = mine.create({"name": "Phone", "team_id": self.team.id})
        self.assertEqual(self.told(ticket.sudo()), self.sam.partner_id)
        self.team.pan_private = True
        self.assertEqual(self.told(self.new()), self.lea.partner_id)

    def test_no_match_and_moved(self):
        elsewhere = self.elsewhere()
        self.team.pan_unassigned_user_ids = self.lea
        self.team.pan_assign_method = "tags"
        self.assertEqual(self.told(self.new()), self.lea.partner_id)
        ticket = self.new(team_id=elsewhere.id)
        self.assertFalse(self.told(ticket))
        ticket.team_id = self.team
        self.assertEqual(self.told(ticket), self.lea.partner_id)
        self.team.pan_assign_method = "balanced"
        self.assertFalse(self.told(self.new()))

    def test_it_is_no_answer(self):
        self.team.pan_unassigned_user_ids = self.lea
        ticket = self.new()
        self.assertFalse(ticket.pan_first_response_date)
        self.assertEqual(ticket.stage_id, self.stage_new)

    def test_colleague_who_leaves_a_team_by_hand(self):
        open_ticket, closed = self.new(user_id=self.bo.id), self.new(user_id=self.bo.id)
        closed.stage_id = self.stage_done
        self.bo.active = False
        self.assertFalse(open_ticket.user_id)
        self.assertEqual(closed.user_id, self.bo)
        activity = open_ticket.activity_ids
        self.assertEqual(activity.user_id, self.lea)
        self.assertIn("left", activity.summary)
        self.assertFalse(closed.activity_ids)

    def test_colleague_who_leaves_a_team_that_assigns(self):
        ticket = self.new(user_id=self.bo.id)
        self.team.pan_assign_method = "balanced"
        self.bo.active = False
        self.assertEqual(ticket.user_id, self.cem)
        self.assertFalse(ticket.activity_ids)

    def test_colleague_who_leaves_nobody_behind(self):
        ticket = self.new(user_id=self.bo.id)
        self.team.write({"user_ids": [Command.set(self.bo.ids)], "user_id": self.bo.id})
        self.bo.active = False
        self.assertFalse(ticket.user_id)
        manager = ticket.activity_ids.user_id
        self.assertTrue(manager.has_group(HELPDESK + "manager"))

    def test_same_ticket_is_the_one_sent_before(self):
        kim = new_test_user(self.env, "kim-portal", groups="base.group_portal")
        vals = {
            "name": "Oven",
            "description": "<p>It is  cold.</p>",
            "partner_id": kim.partner_id.id,
        }
        Ticket = self.env["helpdesk.ticket"].with_user(kim)
        first = Ticket.sudo().create(vals)
        self.assertEqual(Ticket._pan_sent_before(vals), first)
        for other in ({"name": "Stove"}, {"description": "<p>It is hot.</p>"}):
            self.assertFalse(Ticket._pan_sent_before({**vals, **other}))
        self.assertFalse(Ticket.with_user(self.sam)._pan_sent_before(vals))
        with self.at(datetime.now() + timedelta(minutes=30)):
            self.assertFalse(Ticket._pan_sent_before(vals))
        first.stage_id = self.stage_done
        self.assertFalse(Ticket._pan_sent_before(vals))
