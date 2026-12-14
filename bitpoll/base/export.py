from django.db.models import Prefetch

from bitpoll.base.models import BitpollUser
from bitpoll.caldav.models import DavCalendar
from bitpoll.invitations.models import Invitation
from bitpoll.poll.models import Choice, ChoiceValue, Comment, Poll, PollWatch, Vote, VoteChoice

VOTE_RELATED_FIELDS = ('poll', 'user', 'assigned_by')
VOTE_CHOICE_QUERYSET = VoteChoice.objects.select_related('choice__poll', 'value')


def _with_vote_details(queryset):
    return queryset.select_related(*VOTE_RELATED_FIELDS).prefetch_related(
        Prefetch('votechoice_set', queryset=VOTE_CHOICE_QUERYSET),
    )


def serialize_vote(vote, reveal_anonymous_author=True):
    display_name = str(vote.display_name)
    if vote.anonymous and not reveal_anonymous_author:
        name = display_name
    else:
        name = vote.name

    if vote.user and (not vote.anonymous or reveal_anonymous_author):
        username = vote.user.username
    else:
        username = None

    vote_data = {
        'poll': vote.poll.title,
        'poll_url': vote.poll.url,
        'display_name': display_name,
        'name': name,
        'anonymous': vote.anonymous,
        'date_created': vote.date_created.isoformat() if vote.date_created else None,
        'comment': vote.comment,
        'choices': [],
        'user': username,
        'assigned_by': vote.assigned_by.username if vote.assigned_by else None,
    }
    for vc in vote.votechoice_set.all():
        vote_data['choices'].append({
            'choice': str(vc.choice),
            'value': vc.value.title if vc.value else None,
            'comment': vc.comment,
        })
    return vote_data


def export_user_data(user):
    data = {
        'user': {
            'username': user.username,
            'email': user.email,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'language': user.language,
            'email_invitation': user.email_invitation,
            'timezone': user.timezone,
            'auto_watch': user.auto_watch,
            'displayname': user.displayname,
            'groups': [group.name for group in user.groups.all()],
        },
        'polls': [],
        'votes_cast': [],
        'caldav': [],
        'invitations': [],
        'invitations_sent': {
            'polls': [],
            'groups': [],
        },
        'comments': [],
        'watched_polls': [],
        'admin_groups': [],
    }

    # Polls created by user
    polls = Poll.objects.filter(user=user).prefetch_related(
        Prefetch(
            'choice_set',
            queryset=Choice.objects.filter(deleted=False).order_by('sort_key'),
            to_attr='export_choices',
        ),
        Prefetch(
            'choicevalue_set',
            queryset=ChoiceValue.objects.filter(deleted=False),
            to_attr='export_choice_values',
        ),
        Prefetch(
            'vote_set',
            queryset=_with_vote_details(Vote.objects.all()),
            to_attr='export_votes',
        ),
        Prefetch(
            'comment_set',
            queryset=Comment.objects.select_related('user').order_by('date_created'),
            to_attr='export_comments',
        ),
    )
    for poll in polls:
        poll_info = {
            'title': poll.title,
            'description': poll.description,
            'url': poll.url,
            'type': poll.type,
            'created': poll.created.isoformat() if poll.created else None,
            'due_date': poll.due_date.isoformat() if poll.due_date else None,
            'anonymous_allowed': poll.anonymous_allowed,
            'public_listening': poll.public_listening,
            'require_login': poll.require_login,
            'require_invitation': poll.require_invitation,
            'show_results': poll.show_results,
            'one_vote_per_user': poll.one_vote_per_user,
            'allow_unauthenticated_vote_changes': poll.allow_unauthenticated_vote_changes,
            'allow_comments': poll.allow_comments,
            'show_invitations': poll.show_invitations,
            'timezone_name': poll.timezone_name,
            'use_user_timezone': poll.use_user_timezone,
            'vote_all': poll.vote_all,
            'sorting': poll.sorting,
            'hide_participants': poll.hide_participants,
            'show_score_in_summary': poll.show_score_in_summary,
            'votes': [],
            'comments': [],
            'choices': [],
            'choice_values': [],
        }

        # Choices for this poll
        for choice in poll.export_choices:
            poll_info['choices'].append({
                'text': choice.text,
                'date': choice.date.isoformat() if choice.date else None,
                'sort_key': choice.sort_key,
            })

        # ChoiceValues for this poll
        for cv in poll.export_choice_values:
            poll_info['choice_values'].append({
                'title': cv.title,
                'icon': cv.icon,
                'color': cv.color,
                'weight': str(cv.weight),
            })

        # Votes for this poll. The exporting user owns the poll and can see
        # votes/results in the web view and CSV export, even with
        # hide_participants enabled. Anonymous authors stay hidden.
        for vote in poll.export_votes:
            if vote.user_id == user.pk:
                poll_info['votes'].append(serialize_vote(vote))
            else:
                poll_info['votes'].append(serialize_vote(vote, reveal_anonymous_author=False))

        # Comments for this poll (including comments by other users, as shown
        # in the web view)
        for comment in poll.export_comments:
            poll_info['comments'].append({
                'display_name': comment.user.get_displayname() if comment.user else comment.name,
                'name': comment.name,
                'user': comment.user.username if comment.user else None,
                'text': comment.text,
                'date_created': comment.date_created.isoformat() if comment.date_created else None,
            })

        data['polls'].append(poll_info)

    # Votes cast by user (across all polls)
    for vote in _with_vote_details(Vote.objects.filter(user=user)):
        data['votes_cast'].append(serialize_vote(vote))

    # Caldav
    for cal in DavCalendar.objects.filter(user=user):
        data['caldav'].append({
            'name': cal.name,
            'url': cal.url,
        })

    # Invitations received
    for invitation in Invitation.objects.filter(user=user).select_related('poll', 'creator'):
        data['invitations'].append({
            'type': 'poll',
            'poll': invitation.poll.title,
            'poll_url': invitation.poll.url,
            'invited_by': invitation.creator.username,
            'date_created': invitation.date_created.isoformat() if invitation.date_created else None,
        })

    for invitation in user.invitations.select_related('group', 'invited_by'):
        data['invitations'].append({
            'type': 'group',
            'group': invitation.group.name,
            'invited_by': invitation.invited_by.username,
            'date_created': invitation.date_invited.isoformat() if invitation.date_invited else None,
        })

    # Invitations sent
    for invitation in user.creator.select_related('poll', 'user'):
        data['invitations_sent']['polls'].append({
            'poll': invitation.poll.title,
            'poll_url': invitation.poll.url,
            'invitee': invitation.user.username,
            'date_created': invitation.date_created.isoformat() if invitation.date_created else None,
        })

    for invitation in user.given_invitations.select_related('group', 'invitee'):
        data['invitations_sent']['groups'].append({
            'group': invitation.group.name,
            'invitee': invitation.invitee.username,
            'date_created': invitation.date_invited.isoformat() if invitation.date_invited else None,
        })

    # Comments by user
    for comment in Comment.objects.filter(user=user).select_related('poll'):
        data['comments'].append({
            'poll': comment.poll.title,
            'poll_url': comment.poll.url,
            'text': comment.text,
            'date_created': comment.date_created.isoformat() if comment.date_created else None,
        })

    # Poll Watches
    for watch in PollWatch.objects.filter(user=user).select_related('poll'):
        data['watched_polls'].append({
            'poll': watch.poll.title,
            'poll_url': watch.poll.url,
        })

    # Groups where user is admin
    admin_groups = user.admin_of.select_related('group').prefetch_related(
        Prefetch(
            'admins',
            queryset=BitpollUser.objects.order_by('username'),
            to_attr='export_admins',
        ),
        Prefetch(
            'group__user_set',
            queryset=BitpollUser.objects.order_by('username'),
            to_attr='export_members',
        ),
    )
    for prop in admin_groups:
        group = prop.group
        if prop.public_members:
            members = [u.username for u in group.export_members]
            admins = [u.username for u in prop.export_admins]
        else:
            # Member lists of non-public groups are not publicly visible.
            members = []
            admins = []
        data['admin_groups'].append({
            'name': group.name,
            'public_members': prop.public_members,
            'members': members,
            'admins': admins,
        })

    return data
