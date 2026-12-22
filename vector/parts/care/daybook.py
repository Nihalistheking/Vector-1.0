"""Taking back a reminder or an event Vector added itself. Only one that still looks exactly as it was added is touched,
and everything about it is in the record first, so redo puts it back."""
from __future__ import annotations

from datetime import datetime, timedelta
from threading import Event


def remove(day, kind: str, what: str, start: str, end: str) -> bool:
    """False if there's nothing that still matches, such as when you've changed or finished it."""
    import EventKit as EK
    import Foundation as F

    date = lambda when: F.NSDate.dateWithTimeIntervalSince1970_(when.timestamp())
    at = datetime.fromisoformat(start) if start else None
    if kind == "event":
        until = datetime.fromisoformat(end) if end else at + timedelta(hours=1)
        wanted = day.store.predicateForEventsWithStartDate_endDate_calendars_(date(at - timedelta(minutes=1)), date(until + timedelta(minutes=1)), None)
        for e in reversed(list(day.store.eventsMatchingPredicate_(wanted) or [])):
            if str(e.title()) == what and abs(e.startDate().timeIntervalSince1970() - at.timestamp()) < 60:
                ok, _ = day.store.removeEvent_span_commit_error_(e, EK.EKSpanThisEvent, True, None)
                return bool(ok)
        return False
    done, got = Event(), []

    def finished(found) -> None:  # must return nothing
        got.extend(found or [])
        done.set()

    day.store.fetchRemindersMatchingPredicate_completion_(day.store.predicateForRemindersInCalendars_(None), finished)
    done.wait(8)
    for r in reversed(got):
        due = r.dueDateComponents() and F.NSCalendar.currentCalendar().dateFromComponents_(r.dueDateComponents())
        same = abs(due.timeIntervalSince1970() - at.timestamp()) < 60 if at and due else not at and not due
        if str(r.title()) == what and same and not r.isCompleted():
            ok, _ = day.store.removeReminder_commit_error_(r, True, None)
            return bool(ok)
    return False
