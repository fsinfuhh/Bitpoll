import pytest

from django.contrib.auth.models import Group
from django.contrib.sessions.models import Session
from django.test import Client
from django.urls import reverse
from django.utils.timezone import now

from bitpoll.base.models import BitpollUser
from bitpoll.caldav.models import DavCalendar
from bitpoll.groups.models import GroupInvitation
from bitpoll.invitations.models import Invitation
from bitpoll.poll.models import (Choice, ChoiceValue, Comment, Poll, PollWatch,
                                 Vote, VoteChoice)


pytestmark = pytest.mark.django_db


def create_poll(url, user=None, group=None):
    return Poll.objects.create(
        title=url,
        url=url,
        type='universal',
        user=user,
        group=group,
    )


def create_vote(poll, user=None, assigned_by=None):
    return Vote.objects.create(
        poll=poll,
        user=user,
        assigned_by=assigned_by,
        date_created=now(),
        name='Test vote',
    )


def session_has_user(session, user_id):
    return str(session.get_decoded().get('_auth_user_id')) == str(user_id)


def test_delete_account_removes_user_data_and_keeps_other_users_data(client):
    user = BitpollUser.objects.create_user(username='delete-me', password='password')
    other_user = BitpollUser.objects.create_user(username='keep-me', password='password')
    user_id = user.pk

    owned_poll = create_poll('owned-poll', user=user)
    choice = Choice.objects.create(text='Choice', poll=owned_poll, sort_key=0)
    choice_value = ChoiceValue.objects.create(
        title='Yes', icon='check', color='90db46', poll=owned_poll
    )
    own_vote = create_vote(owned_poll, user=user)
    VoteChoice.objects.create(vote=own_vote, choice=choice, value=choice_value)
    other_vote_on_owned_poll = create_vote(owned_poll, user=other_user)

    other_poll = create_poll('other-poll', user=other_user)
    vote_on_other_poll = create_vote(other_poll, user=user)
    assigned_vote = create_vote(other_poll, user=other_user, assigned_by=user)
    Comment.objects.create(
        poll=other_poll,
        user=user,
        text='User comment',
        date_created=now(),
        name=user.username,
    )
    PollWatch.objects.create(poll=other_poll, user=user)
    DavCalendar.objects.create(user=user, url='https://calendar.example/', name='Calendar')

    Invitation.objects.create(poll=other_poll, creator=other_user, user=user)
    Invitation.objects.create(poll=other_poll, creator=user, user=other_user)

    group = Group.objects.create(name='shared-group')
    group.user_set.add(user, other_user)
    group.properties.admins.add(user)
    GroupInvitation.objects.create(group=group, invitee=user, invited_by=other_user)
    GroupInvitation.objects.create(group=group, invitee=other_user, invited_by=user)

    client.force_login(user)
    current_session_key = client.session.session_key
    other_client = Client()
    other_client.force_login(user)
    other_session_key = other_client.session.session_key

    response = client.post(
        reverse('registration_delete_account'),
        {'password': 'password'},
    )

    assert response.status_code == 302
    assert not BitpollUser.objects.filter(pk=user_id).exists()
    assert not Poll.objects.filter(pk=owned_poll.pk).exists()
    assert Poll.objects.filter(pk=other_poll.pk).exists()
    assert not Vote.objects.filter(pk=own_vote.pk).exists()
    assert not Vote.objects.filter(pk=other_vote_on_owned_poll.pk).exists()
    assert not Vote.objects.filter(pk=vote_on_other_poll.pk).exists()

    assigned_vote.refresh_from_db()
    assert assigned_vote.user_id == other_user.pk
    assert assigned_vote.assigned_by_id is None
    assert not Comment.objects.filter(user_id=user_id).exists()
    assert not PollWatch.objects.filter(user_id=user_id).exists()
    assert not DavCalendar.objects.filter(user_id=user_id).exists()
    assert not Invitation.objects.filter(creator_id=user_id).exists()
    assert not Invitation.objects.filter(user_id=user_id).exists()
    assert not GroupInvitation.objects.filter(invitee_id=user_id).exists()
    assert not GroupInvitation.objects.filter(invited_by_id=user_id).exists()

    group.refresh_from_db()
    assert not group.user_set.filter(pk=user.pk).exists()
    assert group.user_set.filter(pk=other_user.pk).exists()
    assert group.properties.admins.filter(pk=other_user.pk).exists()

    assert not Session.objects.filter(session_key=current_session_key).exists()
    assert not Session.objects.filter(session_key=other_session_key).exists()
    assert not any(session_has_user(session, user_id) for session in Session.objects.all())


def test_delete_account_removes_empty_group_and_group_owned_polls(client):
    user = BitpollUser.objects.create_user(username='last-member', password='password')
    group = Group.objects.create(name='empty-after-deletion')
    group.user_set.add(user)
    group.properties.admins.add(user)
    group_poll = create_poll('group-poll', group=group)

    client.force_login(user)
    response = client.post(
        reverse('registration_delete_account'),
        {'password': 'password'},
    )

    assert response.status_code == 302
    assert not Group.objects.filter(pk=group.pk).exists()
    assert not Poll.objects.filter(pk=group_poll.pk).exists()
