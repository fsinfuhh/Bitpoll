from bitpoll.poll.models import Poll, Vote, VoteChoice, Comment, PollWatch
from bitpoll.caldav.models import DavCalendar
from bitpoll.invitations.models import Invitation
from bitpoll.groups.models import GroupInvitation

def serialize_vote(vote):
    vote_data = {
        'poll': vote.poll.title,
        'poll_url': vote.poll.url,
        'name': vote.name,
        'anonymous': vote.anonymous,
        'date_created': vote.date_created.isoformat() if vote.date_created else None,
        'comment': vote.comment,
        'choices': [],
        'user': vote.user.username if vote.user else None,
        'assigned_by': vote.assigned_by.username if vote.assigned_by else None,
    }
    for vc in VoteChoice.objects.filter(vote=vote):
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
    for poll in Poll.objects.filter(user=user):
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
            'choices': [],
            'choice_values': [],
        }
        # Choices for this poll
        for choice in poll.choice_set.filter(deleted=False).order_by('sort_key'):
            poll_info['choices'].append({
                'text': choice.text,
                'date': choice.date.isoformat() if choice.date else None,
                'sort_key': choice.sort_key,
            })

        # ChoiceValues for this poll
        for cv in poll.choicevalue_set.filter(deleted=False):
            poll_info['choice_values'].append({
                'title': cv.title,
                'icon': cv.icon,
                'color': cv.color,
                'weight': str(cv.weight),
            })

        # Votes for this poll
        for vote in Vote.objects.filter(poll=poll):
            poll_info['votes'].append(serialize_vote(vote))
        
        data['polls'].append(poll_info)

    # Votes cast by user (across all polls)
    for vote in Vote.objects.filter(user=user):
        data['votes_cast'].append(serialize_vote(vote))

    # Caldav
    for cal in DavCalendar.objects.filter(user=user):
        data['caldav'].append({
            'name': cal.name,
            'url': cal.url,
        })

    # Invitations received
    for invitation in Invitation.objects.filter(user=user):
        data['invitations'].append({
            'type': 'poll',
            'poll': invitation.poll.title,
            'poll_url': invitation.poll.url,
            'invited_by': invitation.creator.username,
            'date_created': invitation.date_created.isoformat() if invitation.date_created else None,
        })
    
    for invitation in user.invitations.all():
        data['invitations'].append({
            'type': 'group',
            'group': invitation.group.name,
            'invited_by': invitation.invited_by.username,
            'date_created': invitation.date_invited.isoformat() if invitation.date_invited else None,
        })

    # Invitations sent
    for invitation in user.creator.all():
        data['invitations_sent']['polls'].append({
            'poll': invitation.poll.title,
            'poll_url': invitation.poll.url,
            'invitee': invitation.user.username,
            'date_created': invitation.date_created.isoformat() if invitation.date_created else None,
        })
    
    for invitation in user.given_invitations.all():
        data['invitations_sent']['groups'].append({
            'group': invitation.group.name,
            'invitee': invitation.invitee.username,
            'date_created': invitation.date_invited.isoformat() if invitation.date_invited else None,
        })
    
    # Comments by user
    for comment in Comment.objects.filter(user=user):
        data['comments'].append({
            'poll': comment.poll.title,
            'poll_url': comment.poll.url,
            'text': comment.text,
            'date_created': comment.date_created.isoformat() if comment.date_created else None,
        })

    # Poll Watches
    for watch in PollWatch.objects.filter(user=user):
        data['watched_polls'].append({
            'poll': watch.poll.title,
            'poll_url': watch.poll.url,
        })

    # Groups where user is admin
    for prop in user.admin_of.all():
        group = prop.group
        data['admin_groups'].append({
            'name': group.name,
            'public_members': prop.public_members,
            'members': [u.username for u in group.user_set.all()],
            'admins': [u.username for u in prop.admins.all()],
        })

    return data
