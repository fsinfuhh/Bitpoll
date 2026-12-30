import logging
from typing import List

from caldav import Calendar as DavCalendar
from caldav.lib.error import AuthorizationError, DAVError
from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.utils.translation import gettext_lazy
from icalendar import Calendar

from bitpoll.base.models import BitpollUser
from bitpoll.caldav.safe_http import make_dav_client
from bitpoll.poll.models import Choice, Poll

logger = logging.getLogger(__name__)


def get_caldav(choices: List[Choice], current_poll: Poll, user: BitpollUser, request):
    # calendar stuff
    events2 = []
    if not settings.CALENDAR_ENABLED or not (user.is_authenticated and current_poll.type == 'datetime' and choices):
        for choice in choices:
            events2.append([])
        return events2
    start = choices[0].date
    end = choices[-1].date

    # experimental: fetch calendar(s)
    events = []
    for calendar_obj in user.davcalendar_set.all():
        cache_key = f"calendar_{calendar_obj.id}_events_{start}-{end}".replace(' ', '_')
        events_calendar = cache.get(cache_key)
        if events_calendar is None:
            events_calendar = []
            try:
                calendar = DavCalendar(client=make_dav_client(calendar_obj.url), url=calendar_obj.url)
                appointments = calendar.date_search(start, end)
                for appointment in appointments:
                    ical = Calendar.from_ical(appointment.data)
                    for event in ical.walk():
                        if event.name == "VEVENT":
                            try:
                                if "DTEND" in event:
                                    end = event.decoded('DTEND')
                                else:
                                    duration = event.decoded("DURATION")
                                    if isinstance(duration, list):
                                        duration = duration[0]
                                        # todo: use all elements?? what does it mean if there are more than one element?
                                    end = event.decoded('DTSTART') + duration
                                events_calendar.append(
                                    {
                                        "DTSTART": event.decoded('DTSTART'),
                                        "DTEND": end,
                                        "NAME": event.get('summary').title(),
                                    }
                                )
                            except (AttributeError, ValueError, TypeError) as e:
                                # we ignore the event we can not parse, but send it to sentry
                                try:
                                    from sentry_sdk import capture_exception

                                    capture_exception(e)
                                except Exception:  # noqa: BLE001, S110
                                    # if the sending of the error does fail we ignore it
                                    pass
            except AuthorizationError:
                messages.warning(
                    request,
                    gettext_lazy(
                        'Authorization failed for calendar "{name}". Scheduling conflicts are unknown for this calendar.'
                    ).format(name=calendar_obj.name),
                )
            # ValueError includes UnsafeURL and malformed iCalendar responses.
            except (DAVError, OSError, ValueError) as e:
                logger.warning("Calendar fetch failed: %s", type(e).__name__)
                messages.warning(
                    request,
                    gettext_lazy(
                        'Could not access calendar "{name}". Scheduling conflicts are unknown for this calendar.'
                    ).format(name=calendar_obj.name),
                )
            else:
                cache.set(cache_key, events_calendar)
        events += events_calendar
    for choice in choices:
        ev_tmp = []
        for event in events:
            if isinstance(event['DTSTART'], type(choice.date)):
                # datetime
                if event['DTSTART'] <= choice.date and event['DTEND'] >= choice.date:
                    ev_tmp.append(event)
            else:
                # dates
                if event['DTSTART'] <= choice.date.date() <= event['DTEND']:
                    ev_tmp.append(event)
        events2.append(ev_tmp)
    return events2
