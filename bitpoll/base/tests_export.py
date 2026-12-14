import json

from django.contrib.auth.models import Group
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from bitpoll.base.models import BitpollUser
from bitpoll.caldav.models import DavCalendar
from bitpoll.groups.models import GroupInvitation
from bitpoll.invitations.models import Invitation
from bitpoll.poll.models import Choice, ChoiceValue, Comment, Poll, PollWatch, Vote, VoteChoice


class ExportTest(TestCase):
    def setUp(self):
        self.user = BitpollUser.objects.create_user(username='testuser', password='password')
        self.client = Client()
        self.client.login(username='testuser', password='password')

        # Add user to a group
        self.group = Group.objects.create(name='Test Group')
        self.user.groups.add(self.group)

        # Create some data
        self.poll = Poll.objects.create(
            title='Test Poll',
            url='test-poll',
            type='universal',
            user=self.user,
        )
        self.choice = Choice.objects.create(text='Choice 1', poll=self.poll, sort_key=1)
        self.cv = ChoiceValue.objects.create(
            title='Yes', icon='check', color='90db46', weight=1, poll=self.poll
        )

        # User's own vote
        self.vote = Vote.objects.create(
            user=self.user,
            poll=self.poll,
            date_created=timezone.now(),
            name='Test Vote',
        )
        self.vc = VoteChoice.objects.create(vote=self.vote, choice=self.choice, value=self.cv)

        # Another user's vote on this poll
        self.other_user = BitpollUser.objects.create_user(username='otheruser', password='password')
        self.other_vote = Vote.objects.create(
            user=self.other_user,
            assigned_by=self.user,
            poll=self.poll,
            date_created=timezone.now(),
            name='Other Vote',
        )
        self.other_vc = VoteChoice.objects.create(vote=self.other_vote, choice=self.choice, value=self.cv)

        self.calendar = DavCalendar.objects.create(user=self.user, url='https://cal.example.com', name='My Cal')

        self.invitation = Invitation.objects.create(
            user=self.user,
            creator=self.other_user,
            poll=self.poll,
            date_created=timezone.now(),
        )

        self.comment = Comment.objects.create(
            user=self.user,
            poll=self.poll,
            text='Nice poll!',
            date_created=timezone.now(),
            name=self.user.username,
        )

        self.watch = PollWatch.objects.create(
            user=self.user,
            poll=self.poll,
        )

    def test_export_view(self):
        url = reverse('settings_export')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/json')

        data = json.loads(response.content)
        self.assertEqual(data['user']['username'], 'testuser')
        self.assertIn('Test Group', data['user']['groups'])

        # Polls check
        self.assertEqual(len(data['polls']), 1)
        self.assertEqual(data['polls'][0]['title'], 'Test Poll')
        self.assertEqual(len(data['polls'][0]['choices']), 1)
        self.assertEqual(data['polls'][0]['choices'][0]['text'], 'Choice 1')
        self.assertEqual(len(data['polls'][0]['choice_values']), 1)
        self.assertEqual(data['polls'][0]['choice_values'][0]['title'], 'Yes')

        # Votes contain the same details as visible in the web view / CSV.
        self.assertEqual(len(data['polls'][0]['votes']), 2)
        own_poll_vote = next(
            vote for vote in data['polls'][0]['votes'] if vote['name'] == 'Test Vote'
        )
        self.assertEqual(own_poll_vote['user'], 'testuser')
        self.assertEqual(own_poll_vote['choices'][0]['value'], 'Yes')
        foreign_poll_vote = next(
            vote for vote in data['polls'][0]['votes'] if vote['user'] == 'otheruser'
        )
        self.assertIn('otheruser', foreign_poll_vote['display_name'])
        self.assertEqual(foreign_poll_vote['name'], 'Other Vote')
        self.assertFalse(foreign_poll_vote['anonymous'])
        self.assertEqual(foreign_poll_vote['assigned_by'], 'testuser')
        self.assertIn('comment', foreign_poll_vote)
        self.assertEqual(foreign_poll_vote['choices'][0]['value'], 'Yes')
        self.assertIn('comment', foreign_poll_vote['choices'][0])

        # Comments on the poll (self.comment belongs to the poll).
        self.assertEqual(len(data['polls'][0]['comments']), 1)
        self.assertEqual(data['polls'][0]['comments'][0]['text'], 'Nice poll!')

        # Votes cast check
        self.assertEqual(len(data['votes_cast']), 1)
        self.assertEqual(data['votes_cast'][0]['poll'], 'Test Poll')
        self.assertEqual(data['votes_cast'][0]['name'], 'Test Vote')

        # Caldav check
        self.assertEqual(len(data['caldav']), 1)
        self.assertEqual(data['caldav'][0]['name'], 'My Cal')

        # Invitations check
        self.assertEqual(len(data['invitations']), 1)
        self.assertEqual(data['invitations'][0]['type'], 'poll')
        self.assertEqual(data['invitations'][0]['invited_by'], 'otheruser')

        # Comments check
        self.assertEqual(len(data['comments']), 1)
        self.assertEqual(data['comments'][0]['text'], 'Nice poll!')

        # Watched polls check
        self.assertEqual(len(data['watched_polls']), 1)

    def test_export_hides_anonymous_author_but_keeps_results(self):
        anonymous_vote = Vote.objects.create(
            user=self.other_user,
            poll=self.poll,
            date_created=timezone.now(),
            name='Anonymous',
            anonymous=True,
        )
        VoteChoice.objects.create(vote=anonymous_vote, choice=self.choice, value=self.cv)
        response = self.client.get(reverse('settings_export'))
        data = json.loads(response.content)
        anonymous_data = next(
            vote for vote in data['polls'][0]['votes']
            if vote['anonymous']
        )
        self.assertIsNone(anonymous_data['user'])
        self.assertEqual(anonymous_data['display_name'], 'Anonymous')
        self.assertEqual(anonymous_data['choices'][0]['value'], 'Yes')

        # The exporting user owns the poll, so hide_participants does not hide
        # participants or results from them (same as web/CSV export).
        self.poll.hide_participants = True
        self.poll.save()
        response = self.client.get(reverse('settings_export'))
        data = json.loads(response.content)
        foreign_votes = [
            vote for vote in data['polls'][0]['votes']
            if vote['user'] == 'otheruser'
        ]
        self.assertEqual(len(foreign_votes), 1)
        self.assertEqual(foreign_votes[0]['choices'][0]['value'], 'Yes')
        self.assertTrue(all(
            vote['user'] is None
            for vote in data['polls'][0]['votes']
            if vote['anonymous']
        ))

    def test_export_includes_comments_from_other_users_on_own_polls(self):
        other_comment = Comment.objects.create(
            user=self.other_user,
            poll=self.poll,
            text='Comment from another user',
            date_created=timezone.now(),
            name=self.other_user.username,
        )
        response = self.client.get(reverse('settings_export'))
        data = json.loads(response.content)

        poll_comments = data['polls'][0]['comments']
        self.assertEqual(len(poll_comments), 2)
        foreign_comment = next(
            comment for comment in poll_comments
            if comment['text'] == 'Comment from another user'
        )
        self.assertEqual(foreign_comment['user'], 'otheruser')
        self.assertEqual(foreign_comment['name'], self.other_user.username)
        self.assertIn('otheruser', foreign_comment['display_name'])
        self.assertTrue(Comment.objects.filter(pk=other_comment.pk).exists())

        # The top-level list still only contains comments written by the user.
        self.assertEqual(len(data['comments']), 1)

    def test_export_group_admin(self):
        # Already have self.group and self.user is in it.
        # Make self.user an admin of self.group and make members public.
        self.group.properties.admins.add(self.user)
        self.group.properties.public_members = True
        self.group.properties.save()

        # Add another member to the group
        other_member = BitpollUser.objects.create_user(username='member2', password='password')
        self.group.user_set.add(other_member)

        # Create a group invitation
        GroupInvitation.objects.create(
            group=self.group,
            invitee=self.user,
            invited_by=self.other_user,
            date_invited=timezone.now(),
        )

        # Create a sent poll invitation
        Invitation.objects.create(
            user=self.other_user,
            creator=self.user,
            poll=self.poll,
            date_created=timezone.now(),
        )

        # Create a sent group invitation
        GroupInvitation.objects.create(
            group=self.group,
            invitee=self.other_user,
            invited_by=self.user,
            date_invited=timezone.now(),
        )

        url = reverse('settings_export')
        response = self.client.get(url)
        data = json.loads(response.content)

        self.assertIn('admin_groups', data)
        self.assertEqual(len(data['admin_groups']), 1)
        self.assertEqual(data['admin_groups'][0]['name'], 'Test Group')
        self.assertIn('testuser', data['admin_groups'][0]['members'])
        self.assertIn('member2', data['admin_groups'][0]['members'])
        self.assertIn('testuser', data['admin_groups'][0]['admins'])

        # Check invitations received (poll + group)
        self.assertEqual(len(data['invitations']), 2)
        types = [i['type'] for i in data['invitations']]
        self.assertIn('poll', types)
        self.assertIn('group', types)

        # Check invitations sent
        self.assertEqual(len(data['invitations_sent']['polls']), 1)
        self.assertEqual(len(data['invitations_sent']['groups']), 1)
        self.assertEqual(data['invitations_sent']['polls'][0]['invitee'], 'otheruser')
        self.assertEqual(data['invitations_sent']['groups'][0]['invitee'], 'otheruser')

    def test_export_group_admin_private_members_hidden(self):
        self.group.properties.admins.add(self.user)
        other_member = BitpollUser.objects.create_user(username='member2', password='password')
        self.group.user_set.add(other_member)

        response = self.client.get(reverse('settings_export'))
        data = json.loads(response.content)

        self.assertEqual(len(data['admin_groups']), 1)
        self.assertTrue(data['admin_groups'][0]['public_members'] is False)
        self.assertEqual(data['admin_groups'][0]['members'], [])
        self.assertEqual(data['admin_groups'][0]['admins'], [])

    def test_export_query_count_does_not_grow_with_votes(self):
        url = reverse('settings_export')
        with CaptureQueriesContext(connection) as before:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

        for index in range(5):
            voter = BitpollUser.objects.create_user(
                username=f'voter{index}', password='password'
            )
            vote = Vote.objects.create(
                user=voter,
                poll=self.poll,
                date_created=timezone.now(),
                name=f'Vote {index}',
            )
            VoteChoice.objects.create(vote=vote, choice=self.choice, value=self.cv)
            Comment.objects.create(
                user=voter,
                poll=self.poll,
                text='Other comment',
                date_created=timezone.now(),
                name=voter.username,
            )

        with CaptureQueriesContext(connection) as after:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(before), len(after))

    def test_export_unauthenticated(self):
        self.client.logout()
        url = reverse('settings_export')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)  # Redirect to login
