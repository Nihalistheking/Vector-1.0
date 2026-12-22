"""Your calendar and reminders, read on this Mac. It can add things when you ask, and never deletes anything."""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from threading import Event

import EventKit as EK
import Foundation as F

log = logging.getLogger("vector.day")
FULL = 3


def _date(when: datetime) -> F.NSDate:
    return F.NSDate.dateWithTimeIntervalSince1970_(when.timestamp())


def _when(date) -> datetime:
    return datetime.fromtimestamp(date.timeIntervalSince1970())


class Day:
    def __init__(self, changed: Callable[[], None] = lambda: None) -> None:
        self.store = EK.EKEventStore.alloc().init()
        self.items: list[dict] | None = None  # the next week, or None if you haven't allowed it
        F.NSNotificationCenter.defaultCenter().addObserverForName_object_queue_usingBlock_(
            EK.EKEventStoreChangedNotification, self.store, None, lambda _: changed() and None)

    @staticmethod
    def allowed() -> tuple[bool, bool]:
        status = EK.EKEventStore.authorizationStatusForEntityType_
        return status(EK.EKEntityTypeEvent) == FULL, status(EK.EKEntityTypeReminder) == FULL

    def refresh(self, now: datetime | None = None, days: int = 8) -> list[dict] | None:
        """Reads the coming week. Takes a moment, so call it away from the main thread."""
        now = now or datetime.now()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        calendar, reminders = self.allowed()
        if not (calendar or reminders):
            self.items = None
            return None
        found = (self._events(start, start + timedelta(days=days)) if calendar else []) + (self._reminders(start, start + timedelta(days=days)) if reminders else [])
        self.items = sorted(found, key=lambda x: (x["start"], x["what"]))
        return self.items

    def between(self, start: datetime, end: datetime) -> list[dict]:
        """Events in any stretch of time, for the second brain."""
        return sorted(self._events(start, end), key=lambda x: x["start"]) if self.allowed()[0] else []

    def _events(self, start: datetime, end: datetime) -> list[dict]:
        wanted = self.store.predicateForEventsWithStartDate_endDate_calendars_(_date(start), _date(end), None)
        out = []
        for e in self.store.eventsMatchingPredicate_(wanted) or []:
            if e.status() == EK.EKEventStatusCanceled:
                continue
            out.append({"what": str(e.title() or "Busy"), "start": _when(e.startDate()), "end": _when(e.endDate()),
                        "all_day": bool(e.isAllDay()), "kind": "event", "where": str(e.location() or "")})
        return out

    def _reminders(self, start: datetime, end: datetime) -> list[dict]:
        wanted = self.store.predicateForIncompleteRemindersWithDueDateStarting_ending_calendars_(None, _date(end), None)
        done, got = Event(), []

        def finished(found) -> None:  # must return nothing: macOS stops the whole app if a callback hands something back
            got.extend(found or [])
            done.set()

        self.store.fetchRemindersMatchingPredicate_completion_(wanted, finished)
        done.wait(8)
        out = []
        for r in got:
            parts = r.dueDateComponents()
            date = parts and F.NSCalendar.currentCalendar().dateFromComponents_(parts)
            if not date:
                continue
            due = _when(date)
            if due < start - timedelta(days=30):
                continue  # long forgotten, so don't nag about it
            timed = parts.hour() != F.NSDateComponentUndefined
            out.append({"what": str(r.title() or "Reminder"), "start": due, "end": due, "all_day": not timed, "kind": "reminder",
                        "where": "", "late": due < start})
        return out

    # Only ever called because you asked for it.
    def add_reminder(self, what: str, when: datetime | None = None) -> bool:
        r = EK.EKReminder.reminderWithEventStore_(self.store)
        r.setTitle_(what)
        r.setCalendar_(self.store.defaultCalendarForNewReminders())
        if when:
            units = F.NSCalendarUnitYear | F.NSCalendarUnitMonth | F.NSCalendarUnitDay | F.NSCalendarUnitHour | F.NSCalendarUnitMinute
            r.setDueDateComponents_(F.NSCalendar.currentCalendar().components_fromDate_(units, _date(when)))
            r.addAlarm_(EK.EKAlarm.alarmWithAbsoluteDate_(_date(when)))
        ok, error = self.store.saveReminder_commit_error_(r, True, None)
        if not ok:
            log.error("The reminder wasn't saved: %s", error)
        return bool(ok)

    def add_event(self, what: str, start: datetime, end: datetime) -> bool:
        e = EK.EKEvent.eventWithEventStore_(self.store)
        e.setTitle_(what)
        e.setStartDate_(_date(start))
        e.setEndDate_(_date(end))
        e.setCalendar_(self.store.defaultCalendarForNewEvents())
        ok, error = self.store.saveEvent_span_commit_error_(e, EK.EKSpanThisEvent, True, None)
        if not ok:
            log.error("The event wasn't saved: %s", error)
        return bool(ok)


def for_screen(items: list[dict] | None, now: datetime) -> list[dict] | None:
    """Today and tomorrow, the way the screen wants it."""
    if items is None:
        return None
    today = now.date()
    return [{"at": f"{x['start']:%H:%M}", "to": f"{x['end']:%H:%M}" if x["end"] > x["start"] else "", "day": (x["start"].date() - today).days,
             "what": x["what"][:80], "kind": x["kind"], "all_day": x["all_day"], "late": x.get("late", False)}
            for x in items if x.get("late") or 0 <= (x["start"].date() - today).days <= 1]


def in_words(items: list[dict] | None, now: datetime) -> str:
    """The coming week as notes for a brain, one line a day."""
    if items is None:
        return ""
    days: dict = {}
    for x in items:
        if x["end"] < now and not x.get("late") and not x["all_day"]:
            continue
        name = "Overdue" if x.get("late") else "Today" if x["start"].date() == now.date() else \
            "Tomorrow" if x["start"].date() == now.date() + timedelta(days=1) else f"{x['start']:%A, %B %-d}"
        time = "" if x["all_day"] else f"{x['start']:%-I:%M %p}" + (f" to {x['end']:%-I:%M %p}" if x["end"] > x["start"] else "") + " "
        place = f" at {x['where'].splitlines()[0][:60]}" if x["where"] else ""
        days.setdefault(name, []).append(f"{time}{x['what'][:100]}{place}{' (reminder)' if x['kind'] == 'reminder' else ''}")
    if not days:
        return "Nothing on the calendar or in reminders for the next week."
    return "\n".join(f"{day}: {'; '.join(things)}" for day, things in days.items())
