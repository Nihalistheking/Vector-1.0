"""Plugs the modules together and runs the Mac side: windows, menus, permissions and timers."""
from __future__ import annotations

import faulthandler
import logging
import os
import re
import signal
import time
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from threading import Thread, Timer

import AppKit as A
import AVFoundation as AV
import Foundation as F
import objc
import Quartz as Q
from PyObjCTools import AppHelper

from . import plugins, selftest
from .brain.switchboard import Switchboard
from .core import commands, config, instant, permissions, when
from .core.alerts import Alerts, words
from .core.bus import Bus
from .core import host, startup
from .core.links import Links
from .core.choices import Choices, read_file, save_file
from .core.jobs import Jobs
from .core.night import Night
from .core.facts import ABOUT_SCHOOL, ABOUT_THE_BRIEFING, ABOUT_YOUR_DAY, HOW_TO_BRIEF, Facts
from .core.notebook import Notebook
from .core.mac import MacStats
from .core.registry import build
from .core.routines import Routines, in_words as routine_in_words, understand
from .core.session import LISTENING, SPEAKING, Session
from .core.shift import Shift
from .ears.mic import Microphone
from .ears.wake import Wake
from .hands.google import ADD as GOOGLE_SIGN_IN, GoogleAccounts
from .hands import control, files, keychain, mac, safety, school, texting
from .hands.approvals import Approvals
from .hands.browser import Browser
from .hands.day import Day, for_screen, in_words
from .hands.inbox import Inbox, Messages, Names, WhatsApp, for_screen as texts_for_screen
from .hands.timers import Timers, remaining
from .hands.toolbox import Hands
from .hud import cards, login
from .voice.speakers import set_volume, sound, speakers, talk_through
from .mind.mind import Mind
from .mind.reader import Reader
from .mind.recall import recall
from .mind.takeout import Takeout, fits as is_takeout
from .mind.sources import MacFiles, YourCalendar, YourTalks, YourTexts
from .phone import link
from .phone.link import GET_IT as GET_TAILSCALE
from .phone.setup import Phone
from .phone.talk import BYE, RULE as BY_TEXT, Chat
from .phone.texts import Texts
from .keys.hotkeys import Hotkeys
from .keys.logic import KeyLogic
from .voice.chimes import Chimes
from .voice.player import Player

log = logging.getLogger("vector")
SCREENS = ("Home", "Chat", "School", "Activity", "Workflow", "Alerts", "Controls")
PHONE_BUTTONS = ("set_up", "get", "open", "connect", "help", "code", "forget", "off")
KEY_SETTINGS = "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent"


def set_up_logs() -> None:
    folder = config.ROOT / "logs"
    folder.mkdir(exist_ok=True)
    file = RotatingFileHandler(folder / "vector.log", maxBytes=1_000_000, backupCount=2)
    logging.basicConfig(level=logging.INFO, handlers=[file, logging.StreamHandler()],
                        format="%(asctime)s %(name)s: %(message)s")


def every(seconds: float, do) -> F.NSTimer:
    def tick(timer) -> None:  # returns nothing, which is what macOS needs from a callback
        do(timer)
    return F.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(seconds, True, tick)


class VectorApp(F.NSObject):
    def applicationDidFinishLaunching_(self, _):
        self.settings = s = config.load()
        if os.environ.get("VECTOR_QUIET"):
            s["voice"]["volume"] = 0.0
        self.choices = Choices(config.DATA / "choices.json", s)
        self.alerts = Alerts(config.DATA / "alerts.json")
        self.hud = build("screen", s["screen"])
        self.hud.tell = self.told
        self.hud.start()
        mac.watch_front()
        self.hud.hear("choices", self.choices.now)
        self.hud.hear("alerts", self.alerts.rules)
        self.hud.hear("memory", Notebook(config.DATA / "memory.md").facts())
        self.chimes, self.stats = Chimes(), MacStats()
        self.state, self.reading, self.checking, self.permitted, self.lastSaid = "loading", None, None, None, ""

        self.bus = Bus()
        talk_through(self.choices.now["speaker"])
        self.mic, self.player = Microphone(), Player()
        s["brain"]["active"] = self.choices.now["brain"]
        self.brains = Switchboard(s)
        self.brains.nap = self.choices.now["qwen"] == "away"  # Qwen4 only wakes for its own shift, or if nobody else can answer
        self.freeKey = str((keychain.load("openrouter") or {}).get("key", ""))
        if self.brains.free:
            self.brains.free.key, self.brains.free.changed = lambda: self.freeKey, lambda: AppHelper.callAfter(self.showFree)
        if self.brains.cloud:
            self.brains.cloud.on_limits = lambda _: AppHelper.callAfter(self.showClaude)
        ears = build("ears", s["ears"])
        s["voice"].update(voice=self.choices.now["voice"], speed=self.pace())
        self.session = Session(s, self.bus, ears, build("voice", s["voice"]), self.brains, self.mic, self.player)
        self.wake = Wake(ears, self.session.woke, self.session.heard_request, self.session.gave_up,
                         busy=lambda: self.session.state in (SPEAKING, "loading") or (self.session.state == LISTENING and not self.session.woken),
                         speaking=lambda: self.session.state == SPEAKING, stopped=self.stopEverything, player=self.player)
        self.session.before = self.answerAtOnce
        self.session.facts = Facts()
        self.session.facts.add(ABOUT_YOUR_DAY, "Calendar and reminders", lambda: in_words(self.day.items, datetime.now()))
        self.session.facts.add(ABOUT_THE_BRIEFING, "How to give the briefing", lambda: HOW_TO_BRIEF)
        self.day, self.dayBusy = Day(lambda: AppHelper.callAfter(self.readDay)), False
        self.courses, self.assignments, self.schoolBusy, self.schoolSays = None, None, False, {}
        self.session.facts.add(ABOUT_SCHOOL, "School", lambda: school.in_words(self.courses or [], self.assignments or [], datetime.now().date()))
        self.mindShown = self.mindWaiting = False
        self.mind = Mind(config.DATA / "brain", self.mindChanged)
        self.talks = YourTalks(config.DATA / "brain" / ".talks")
        self.session.learned_from = self.talks.keep
        self.session.facts.add(re.compile(""), "From your second brain about the user", lambda asked, cloud: recall(self.mind, asked, leave=self.heldBack() if cloud else ()))
        self.timers, self.timersUp, self.quietAt, self.spokeAt = Timers(self.timerRang, lambda: AppHelper.callAfter(self.timersChanged)), {}, None, None
        self.session.about_to_speak = self.checkSpeakers
        self.notebook = Notebook(config.DATA / "memory.md")
        self.dropped: tuple[float, list[str]] = (0, [])
        self.session.facts.add(re.compile(""), "Files the user just dropped on you (use read_file or look_at_picture, or work_on_code for a project)",
                               lambda: "\n".join(self.dropped[1]) if time.monotonic() - self.dropped[0] < 900 else "")
        self.approvals = Approvals(lambda q: AppHelper.callAfter(self.hud.hear, "ask", q), self.session.interject)
        self.hands = Hands(self.approvals, self.day, self.timers, self.notebook, report=lambda step: self.bus.send("step", step),
                           blocked=lambda: (*safety.BLOCKED_APPS, *self.choices.now["blocked"]), did=self.didSomething, point=lambda spot: AppHelper.callAfter(self.hud.hear, "target", spot))
        self.routines, self.reminded = Routines(config.DATA / "routines.json"), set()
        self.hud.hear("routines", self.routines.all)
        names = Names()
        self.inbox = Inbox([Messages(name_for=names), WhatsApp()], lambda x: AppHelper.callAfter(self.notify, x["who"], x["app"], x["text"]))
        self.hands.mind, self.hands.leave = self.mind, self.heldBack
        self.takeout = Takeout(config.DATA / "brain")
        self.reader = Reader(self.mind, config.DATA / "brain", [YourTalks(config.DATA / "brain" / ".talks"), YourCalendar(self.day), MacFiles(Path.home(), permissions.can_read_protected_files, (config.ROOT,)), YourTexts(self.inbox.sources[0]), self.takeout],
                             self.askLocal, lambda: self.shift.may(), lambda state: AppHelper.callAfter(self.showReading, state), self.session.reread)
        self.session.approvals, self.session.notebook = self.approvals, self.notebook
        if self.brains.cloud:
            self.brains.cloud.hands = self.hands
            self.hands.coder = self.brains.cloud.workshop
        self.hands.browser = Browser(config.DATA / "browser")
        self.night = Night()
        self.jobs = Jobs(lambda job: AppHelper.callAfter(self.jobChanged, job), lambda job: AppHelper.callAfter(self.jobDone, job))
        self.hands.jobs, self.hands.errand = self.jobs, self.brains.cloud and self.brains.cloud.job
        self.links = Links(self)
        self.parts, self.brokenParts = host.load(self)
        for name, part in self.parts.items():
            if part.about:
                self.session.facts.add(part.about, name.capitalize(), part.notes)
        if "grades" not in self.parts:
            self.hands.courses = lambda: self.courses  # the grades part has better tools for this
        self.hands.extra = [t for part in self.parts.values() for t in part.tools()]
        self.session.rules = tuple(part.rule for part in self.parts.values() if part.rule)
        if care := self.parts.get("care"):
            care.join(self)
        self.shift = Shift(self.brains.brain, self.youAreAway, self.askLocal, on=lambda: self.choices.now["big_read"] and self.session._ready, stays=lambda: not self.brains.nap or not self.brains.auto,
                           wake=self.session._prepare, told=lambda state: AppHelper.callAfter(self.showShift, state))
        self.shift.add("Reading", lambda: bool(self.reader.waiting()), self.readAwhile)
        if care:
            self.shift.add("Marking the day's answers", lambda: bool(care.night.state["waiting"]), care.mark)
            self.shift.add("Looking for ways to do better", lambda: care.night.due(datetime.now()), care.look_for_ideas)
        self.google = GoogleAccounts(self.hands.browser, config.DATA / "browser")
        self.partTools, self.partRules = [*self.hands.extra, *control.tools(self.hands)], (*self.session.rules, control.RULE, BY_TEXT)
        self.chat = Chat(self)
        self.chat.on_mac = lambda what, value: AppHelper.callAfter(self.hud.hear, "chat", [what, value])
        self.approvals.elsewhere = self.chat.where_to_ask
        self.phone = Phone(self.chat, config.DATA, lambda state: AppHelper.callAfter(self.hud.hear, "phone", state), lambda: self.choices.now["phone_awake"], self.session.announce)
        self.texts = Texts(self.chat, self.phone, config.DATA, lambda state: AppHelper.callAfter(self.hud.hear, "texts", state), self.session.announce)
        self.wake.hung_up = lambda: AppHelper.callAfter(self.setCall, False, "I hung up, because it went quiet.")
        self.showGoogle()
        self.loadPlugins()
        self.mailSeen: set[str] | None = None
        self.session.call_you = self.choices.call_you
        self.bus.on("state", lambda name: AppHelper.callAfter(self.changed, name))
        self.bus.on("caption", lambda text: setattr(self, "lastSaid", text or self.lastSaid))
        self.bus.on("brain", lambda _: AppHelper.callAfter(self.markBrain))
        for topic in ("caption", "heard", "said", "voice", "pick", "progress", "mode"):
            self.bus.on(topic, lambda value, topic=topic: AppHelper.callAfter(self.hud.hear, topic, value))
        self.bus.on("step", self.stepped)
        self.bus.on("heard", lambda text: AppHelper.callAfter(self.popFor, text))
        self.bus.on("heard", lambda _: "heard" in self.session.last_turn.marks and self.chat.spoke("voice"))
        self.bus.on("card", lambda text: (card := cards.clean(text)) and AppHelper.callAfter(self.hud.pop, card))
        self.keys = Hotkeys(self.keyLogic())
        self.makeMenuBar()
        self.makeStatusMenu()
        self.askPermissions()
        every(1 / 20, self.tick)
        every(2.5, self.readStats)
        every(.8, lambda _: sound.tick())
        every(6, lambda _: self.hud.showing and self.showPermissions())
        self.showPermissions()
        every(15, lambda _: self.keepTime())
        every(5, lambda _: self.texts.tick())
        Thread(target=self.watchTexts, name="texts", daemon=True).start()
        Thread(target=self.watchMail, name="mail", daemon=True).start()
        Thread(target=self.startMind, name="mind", daemon=True).start()
        if self.brains.free:
            self.showFree()
            Thread(target=self.brains.free.watch, name="free", daemon=True).start()
        Thread(target=self.watchMusic, name="music", daemon=True).start()
        every(1800, lambda _: self.readSchool())
        self.readSchool()
        every(60, lambda _: self.readDay())
        self.readDay()
        every(0.5, lambda _: None)  # lets Control-C work
        every(20, lambda _: self.session.retune())
        F.NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
            self, "screensChanged:", A.NSApplicationDidChangeScreenParametersNotification, None)
        self.byTheMac = startup.opened_by_the_mac()
        if not self.byTheMac:  # when the Mac starts, it's just the orb
            self.hud.open()
        self.session.load()
        if (config.DATA / "ask_permissions").exists():
            Thread(target=self.askForEverything, daemon=True).start()

    @objc.python_method
    def pace(self) -> float:
        return {"slower": .92, "normal": 1.05, "faster": 1.2}[self.choices.now["pace"]]

    @objc.python_method
    def keyLogic(self) -> KeyLogic:
        return KeyLogic(self.choices.now["talk"], self.settings["keys"]["stop"], self.session.talk_down, self.session.talk_up, self.session.talk_abort, self.stopEverything)

    # What happens to Vector.
    @objc.python_method
    def changed(self, state: str) -> None:
        before, self.state = self.state, state
        self.hud.hear("state", state)
        if self.wake.call and state in (LISTENING, "thinking"):
            pass  # on a call you talk back and forth, so there's no chime each time
        elif state == LISTENING or state == "stopped":
            self.chime("listen" if state == LISTENING else "stop")
        elif state == "thinking" and before == LISTENING:
            self.chime("heard")
        elif state == "idle" and before == "loading":
            self.chime("open")
            self.showClaude()
            self.setWake()
            Thread(target=self.startParts, name="parts", daemon=True).start()
            if self.choices.now["phone"]:
                Thread(target=self.phone.set_up, daemon=True).start()
            if self.choices.now["texts"]:
                Thread(target=self.texts.start, daemon=True).start()
            Thread(target=startup.first_time, args=(self.choices.now["at_login"],), daemon=True).start()  # on its own, so whatever macOS says, Vector still talks
            if not self.byTheMac:  # when the Mac opens it, it waits quietly for you
                hour, name = datetime.now().hour, f", {self.choices.call_you}" if self.choices.call_you else ""
                self.session.announce(f"Good {'morning' if 4 < hour < 12 else 'afternoon' if 11 < hour < 18 else 'evening'}{name}. I'm ready when you are.")
        elif state == "idle" and before == SPEAKING and not self.wake.call and self.lastSaid.rstrip().endswith("?") and "released" in self.session.last_turn.marks:
            self.wake.listen_now()  # it asked you something, rather than reading out someone's text

    @objc.python_method
    def showClaude(self) -> None:
        cloud = self.brains.cloud
        tight = cloud.tightest() if cloud else None
        self.hud.hear("claude", {"on": bool(cloud and cloud.signed_in), "left": tight and tight["left"], "until": tight and tight["until"],
                                 "window": tight and tight["window"], "resting": bool(cloud and cloud.signed_in and cloud.unavailable_reason())})

    @objc.python_method
    def setWake(self) -> None:
        """Listening for "Hey Vector" keeps the microphone on, so it only happens if you've switched it on."""
        try:
            (self.wake.start if (self.choices.now["wake"] or self.wake.call) and self.session._ready else self.wake.stop)()
        except Exception:
            log.exception("Couldn't listen for its name")

    @objc.python_method
    def showPermissions(self) -> None:
        now = permissions.state()
        for p in now:
            if p["id"] == "keys":
                p["on"] = p["on"] or bool(self.keys.start())  # Accessibility does the same job
        if now != self.permitted:
            if self.permitted and any(p["on"] and not q["on"] for p, q in zip(now, self.permitted)):
                self.readDay()
            self.permitted = now
            self.hud.hear("permissions", now)

    @objc.python_method
    def signInToClaude(self) -> None:
        """Claude's own page opens in your browser. Vector never sees your password."""
        def go() -> None:
            ok = self.brains.cloud.sign_in()
            AppHelper.callAfter(self.showClaude)
            AppHelper.callAfter(self.hud.hear, "caption", "Claude is ready." if ok else "The Claude sign-in didn't finish.")
        Thread(target=go, daemon=True).start()

    @objc.python_method
    def chime(self, name: str) -> None:
        if self.choices.now["sounds"] and not os.environ.get("VECTOR_QUIET"):
            self.chimes.play(name)

    @objc.python_method
    def tick(self, _) -> None:
        source = {LISTENING: self.wake if self.session.woken else self.mic, SPEAKING: self.player}.get(self.session.state)
        self.hud.hear("level", source.level if source else 0.0)
        self.hud.follow_mouse()

    @objc.python_method
    def readStats(self, _) -> None:
        if self.hud.showing and not (self.reading and self.reading.is_alive()):
            self.reading = Thread(target=lambda: AppHelper.callAfter(self.hud.hear, "mac", self.stats.read()), daemon=True)
            self.reading.start()

    @objc.python_method
    def readDay(self) -> None:
        if self.dayBusy:
            return
        self.dayBusy = True

        def go() -> None:
            try:
                first = self.day.items is None
                items = self.day.refresh()
                if first and items is not None:
                    log.info("Read your week: %d events, %d reminders", *(sum(x["kind"] == k for x in items) for k in ("event", "reminder")))
                AppHelper.callAfter(self.showDay)
            except Exception:
                log.exception("Couldn't read your calendar")
            finally:
                self.dayBusy = False
        Thread(target=go, name="day", daemon=True).start()

    @objc.python_method
    def connectSchool(self, which: str) -> None:
        """You type the login into a Mac box, and it goes straight to your Keychain."""
        if which == "studentvue":
            typed = login.ask("Connect StudentVUE", "Use the web address you open StudentVUE with. Your login is kept in your Mac's Keychain. No AI ever sees it, and Vector can only read.",
                              [("address", "Web address", False), ("user", "Username", False), ("password", "Password", True)])
        else:
            typed = login.ask("Connect Schoology", "In Schoology, open Calendar, press the iCal button at the bottom, turn on sharing and copy the private link. Vector uses it to read due dates, and nothing else.",
                              [("link", "Private calendar link", True)])
        if not typed:
            return
        try:
            if "address" in typed:
                typed["address"] = school.tidy_address(typed["address"])
            else:
                typed["link"] = school.tidy_link(typed["link"])
        except school.SchoolTrouble as e:
            self.schoolSays[which] = str(e)
            self.hud.hear("school_says", dict(self.schoolSays))
            self.hud.hear("caption", str(e))
            return
        if keychain.save(which, typed):
            self.readSchool()

    @objc.python_method
    def readSchool(self) -> None:
        if self.schoolBusy:
            return
        self.schoolBusy = True

        def go() -> None:
            today = datetime.now().date()
            for which in ("studentvue", "schoology"):
                saved = keychain.load(which)
                if not saved or saved.get("stopped"):
                    self.schoolSays[which] = "Off" if not saved else saved["stopped"]
                    continue
                try:
                    if which == "studentvue":
                        vue = school.StudentVue(saved["address"], saved["user"], saved["password"])
                        book = vue._ask("Gradebook")
                        self.courses = school.read_gradebook(book)
                        self.links.studentvue(vue, book)
                        log.info("Read your grades: %d classes", len(self.courses))
                    else:
                        self.assignments = school.fetch_calendar(saved["link"], today)
                        log.info("Read your due dates: %d things", len(self.assignments))
                    self.schoolSays[which] = "On"
                except school.WrongLogin as e:
                    keychain.save(which, {**saved, "stopped": str(e)})
                    self.schoolSays[which] = str(e)
                except school.SchoolTrouble as e:
                    log.info("%s didn't work: %s", which.capitalize(), e)
                    self.schoolSays[which] = str(e)
                except Exception:
                    log.exception("Couldn't read %s", which)
                    self.schoolSays[which] = "Something went wrong there. I'll try again later."
            self.schoolBusy = False
            found = school.for_screen(self.courses or [], self.assignments or [], today) if self.courses or self.assignments else None
            if found and (gpa := (self.parts["grades"].data() or {}).get("gpa") if "grades" in self.parts else None):
                found["gpa"] = str(gpa.get("weighted") or found["gpa"])
            AppHelper.callAfter(self.hud.hear, "school_says", dict(self.schoolSays))
            AppHelper.callAfter(self.hud.hear, "school", found)
        Thread(target=go, name="school", daemon=True).start()

    @objc.python_method
    def didSomething(self, entry: dict) -> None:
        AppHelper.callAfter(self.hud.hear, "did", entry)
        if entry["how"] == "done" and entry["what"] in ("add_reminder", "add_event"):
            AppHelper.callAfter(self.readDay)
        elif entry["how"] == "done" and entry["what"] in ("music", "play_music"):
            Thread(target=self.popMusic, args=(1.5,), daemon=True).start()
        elif entry["how"] == "done" and entry["what"] == "remember":
            self.memoryChanged()

    # Out loud
    @objc.python_method
    def speak(self, line: str, must: bool = False) -> None:
        """In the next gap, or in the morning if you're asleep. `must` is for what you set yourself, such as timers. If you're on your phone, it goes there."""
        if self.night.quiet and not must:
            self.night.hold(line)
        elif not self.chat.tell(line) or must:
            self.session.announce(line)

    # Your other Google accounts
    @objc.python_method
    def showGoogle(self, waiting: bool = False) -> list[str]:
        accounts = self.google.known()
        self.hands.extra = [*self.partTools, *(self.google.tools() if accounts else [])]
        self.session.rules = (*self.partRules, *filter(None, [self.google.rule()]))
        self.hud.hear("google", {"accounts": accounts, "waiting": waiting})
        return accounts

    @objc.python_method
    def addGoogleAccount(self) -> None:
        """Opens Vector's own Chrome at Google's sign-in, and waits for you to close it. What you type there is between you and Google."""
        before = set(self.google.known())
        self.hands.browser.show(GOOGLE_SIGN_IN)
        AppHelper.callAfter(self.showGoogle, True)
        time.sleep(6)
        ends = time.monotonic() + 1800
        while self.hands.browser.on_screen and time.monotonic() < ends:
            time.sleep(1)
        time.sleep(1)

        def done() -> None:
            now = self.showGoogle()
            self.loadPlugins()  # so Claude gets the new tools right away
            new = [a for a in now if a not in before]
            self.session.announce(f"Got it. I can read {'that account' if len(new) == 1 else f'those {len(new)} accounts'} now." if new else "I didn't see a new account. You can try again under Controls.")
        AppHelper.callAfter(done)

    # Your phone, and hands-free calls on this Mac
    @objc.python_method
    def pressPhone(self, what: str) -> None:
        """The buttons under Controls, in Your phone."""
        if what in ("set_up", "off"):
            self.choices.set("phone", what == "set_up")
            AppHelper.callAfter(self.hud.hear, "choices", self.choices.now)
        if what in ("get", "help"):
            url = GET_TAILSCALE if what == "get" else self.phone.help
            AppHelper.callAfter(lambda: A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.URLWithString_(url)) and None)
        elif what == "open" and link.app():
            mac.open_app("Tailscale")
        elif what in ("set_up", "connect", "code", "forget", "off"):
            {"set_up": self.phone.set_up, "connect": self.phone.connect, "code": self.phone.new_code, "forget": self.phone.forget, "off": self.phone.stop}[what]()

    @objc.python_method
    def pressTexts(self, what: str) -> None:
        """The buttons under Controls, in Texting."""
        if what in ("set_up", "off"):
            self.choices.set("texts", what == "set_up")
            AppHelper.callAfter(self.hud.hear, "choices", self.choices.now)
        go = lambda url: AppHelper.callAfter(lambda: A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.URLWithString_(url)) and None)
        if what == "users":
            go("x-apple.systempreferences:com.apple.Users-Groups-Settings.extension")
        elif what == "apple":
            go("https://account.apple.com/account")
        elif what == "access":
            go("x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles")
            there = F.NSURL.fileURLWithPath_(str(self.texts.install()))
            AppHelper.callAfter(lambda: A.NSWorkspace.sharedWorkspace().activateFileViewerSelectingURLs_([there]) and None)
        else:
            {"set_up": self.texts.set_up, "code": self.texts.new_hello, "forget": self.texts.forget, "off": self.texts.stop}[what]()

    @objc.python_method
    def phoneChanged(self) -> None:
        self.phone.tell()

    @objc.python_method
    def stepped(self, step: str) -> None:
        """What it's doing right now, shown wherever you asked."""
        if self.chat.turn and self.session.state in ("idle", "stopped"):
            self.chat.step(step)
        else:
            AppHelper.callAfter(self.hud.hear, "step", step)

    @objc.python_method
    def setCall(self, on: bool, why: str = "") -> None:
        """A hands-free call: you talk back and forth without saying its name, until you say goodbye."""
        if on == self.wake.call:
            return
        if on and not self.session._ready:
            self.hud.hear("caption", "Still waking up")
            return
        self.wake.call = self.session.hands_free = on
        self.setWake()
        self.hud.hear("call", on)
        self.callItem.setTitle_("End the call" if on else "Call Vector")
        if on:
            self.session.announce("I'm listening. Just say goodbye when you're done.", later=False)
        elif why:
            self.chime("stop")
            self.hud.hear("caption", why)

    def toggleCall_(self, _):
        self.setCall(not self.wake.call)

    # Work in the background
    @objc.python_method
    def jobCard(self, job, stay: float) -> dict:
        ended = {"done": "Done", "failed": "It ran into a problem", "stopped": "Stopped"}.get(job.how)
        return {"id": f"job:{job.id}", "kind": "job", "title": ended or "Working on it", "what": job.title, "steps": [] if ended else job.steps[-3:], "note": job.says, "done": job.how == "done", "warn": job.how == "failed",
                "stay": stay, "talk": False, "buttons": [] if ended else [{"text": "Stop it", "do": "stop_job", "value": job.id}]}

    @objc.python_method
    def jobChanged(self, job) -> None:
        self.hud.hear("jobs", [j.for_screen() for j in self.jobs.all[-12:]])
        if job.how == "going" and (not job.steps or self.hud.is_up(f"job:{job.id}")):  # it shows when it starts, and keeps up if you've kept it on screen
            self.hud.pop(self.jobCard(job, 8))
        if job.how == "going" and not job.steps:
            self.chat.tell("", self.jobCard(job, 8))

    @objc.python_method
    def jobDone(self, job) -> None:
        if job.how == "stopped":
            self.hud.drop(f"job:{job.id}")
            return
        self.hud.pop(self.jobCard(job, 20))
        self.chat.tell("", self.jobCard(job, 20))
        self.speak(job.says or f"{job.title} is done.")

    @objc.python_method
    def stopEverything(self) -> None:
        self.session.stop()
        self.chat.stop()
        self.jobs.stop()

    @objc.python_method
    def startParts(self) -> None:
        """Once Vector is ready, so nothing they do slows down opening."""
        for name, part in self.parts.items():
            try:
                part.start()
            except Exception:
                log.exception("The %s part couldn't start", name)
        time.sleep(180)  # then, once a day, how you write. It's measured here and nothing is sent anywhere
        while not os.environ.get("VECTOR_DATA"):
            try:
                self.links.learn_style()
            except Exception:
                log.exception("Couldn't learn how you write")
            time.sleep(86400)

    @objc.python_method
    def canReadEverything(self) -> bool:
        return permissions.can_read_protected_files()

    @objc.python_method
    def askParts(self, text: str) -> str | None:
        """Whatever you're in the middle of, such as a quiz, hears you first."""
        for name, part in self.parts.items():
            try:
                if part.wants(text):
                    return part.reply(text) or None
            except Exception:
                log.exception("The %s part couldn't reply", name)
        for name, part in self.parts.items():
            try:
                if said := part.answer(text):
                    return said
            except Exception:
                log.exception("The %s part couldn't answer", name)
        return None

    # Pop-ups
    @objc.python_method
    def popFor(self, said: str) -> None:
        """What you just asked about, on your screen before the answer even starts."""
        for card in self.cardsFor(said):
            self.hud.pop(card)

    @objc.python_method
    def popSoon(self, card: dict) -> None:
        AppHelper.callAfter(self.hud.pop, card)

    @objc.python_method
    def cardsFor(self, said: str) -> list[dict]:
        now, courses = datetime.now(), self.courses
        said_plainly = re.sub(r"[’']", " ", said)
        try:
            chosen = [cards.day(self.day.items, now) if cards.ABOUT_TODAY.search(said_plainly) else None,
                      cards.grades(courses, said) if cards.ABOUT_GRADES.search(said) and "grades" not in self.parts else None,
                      cards.due(courses, self.assignments, now.date()) if cards.ABOUT_DUE.search(said) else None, cards.note(self.mind, said)]
            chosen += [{**c, "part": name} for name, part in self.parts.items() for c in part.cards(said)]
        except Exception:
            log.exception("Couldn't make a pop-up")
            return []
        return [c for c in chosen if c][:3]

    @objc.python_method
    def showCard(self, which: str) -> bool:
        """The one you asked for by name. False if there's nothing to show."""
        now = datetime.now()
        to_phone = self.chat.from_phone
        if which == "music":
            Thread(target=self.popMusic, args=(0, to_phone), daemon=True).start()
            return True
        if which == "timers":
            found = [cards.timer(*t) for t in self.timers.going()]
        else:
            found = [cards.day(self.day.items, now) if which == "day" else cards.grades(self.courses, "") if which == "grades" else cards.due(self.courses, self.assignments, now.date())]
        for card in filter(None, found):
            (self.chat.show if to_phone else self.popSoon)(card)
        return any(found)

    @objc.python_method
    def popMusic(self, wait: float = 0, to_phone: bool = False) -> None:
        time.sleep(wait)
        try:
            now = mac.now_playing()
        except mac.Trouble:
            return
        if now:
            (self.chat.show if to_phone else self.popSoon)({"id": "music", "kind": "music", "title": "Playing", "corner": "Spotify", "track": now["title"], "artist": now["by"], "playing": True, "stay": 8, "talk": False})

    @objc.python_method
    def pressMusic(self, action: str) -> None:
        self.hands.now("music", action=action)
        self.popMusic(.8)

    @objc.python_method
    def timersChanged(self) -> None:
        self.showDay()
        going = {label: (length, ends) for label, length, ends in self.timers.going()}
        for label in [x for x in self.timersUp if x not in going]:
            self.hud.drop(f"timer:{label}")
        for label in [x for x in going if x not in self.timersUp]:
            self.hud.pop(cards.timer(label, *going[label]))
        self.timersUp = going

    @objc.python_method
    def checkSpeakers(self) -> None:
        """Just before Vector talks: could you even hear it? If not, it says so on screen, with a button. Once for each volume you choose."""
        now = speakers()
        if (now.name, now.volume, now.muted) != self.spokeAt:
            self.spokeAt = (now.name, now.volume, now.muted)
            log.info("Speaking through %s at %s%%%s", now.name, "?" if now.volume is None else round(100 * now.volume), ", muted" if now.muted else "")
        if not now.silent:
            self.quietAt = None
        elif self.quietAt != (now.name, now.volume, now.muted) and not os.environ.get("VECTOR_QUIET"):
            self.quietAt = (now.name, now.volume, now.muted)
            log.info("Speaking, but the volume is too low to hear")
            AppHelper.callAfter(self.hud.pop, cards.too_quiet(now))

    @objc.python_method
    def turnUp(self) -> None:
        set_volume(.4)
        self.session.announce("There we are. Can you hear me now?")

    @objc.python_method
    def showDay(self) -> None:
        items, timers = self.day.items, self.timers.for_day()
        if items is not None or timers:
            items = sorted([*(items or []), *timers], key=lambda x: x["start"])
        self.hud.hear("today", for_screen(items, datetime.now()))

    @objc.python_method
    def watchTexts(self) -> None:
        """New texts, on this Mac only. The log never holds who or what."""
        shown = before = None
        while True:
            self.inbox.look()
            self.links.messages()
            if self.inbox.allowed != before:
                before = dict(self.inbox.allowed)
                log.info("Texts I can read: %s", ", ".join(a for a, ok in before.items() if ok) or "none until Full Disk Access is on")
            texts = texts_for_screen(self.inbox.recent(), datetime.now())
            if texts != shown:
                shown = texts
                AppHelper.callAfter(self.hud.hear, "messages", texts)
            time.sleep(4 if any(before.values()) else 20)

    @objc.python_method
    def watchMail(self) -> None:
        """Looks for new mail every ten minutes while you're using the Mac. The first look only remembers what's there."""
        while True:
            time.sleep(90 if self.mailSeen is None else 600)
            cloud = self.brains.cloud
            tight = cloud.tightest() if cloud else None
            away = Q.CGEventSourceSecondsSinceLastEventType(Q.kCGEventSourceStateCombinedSessionState, 0xFFFFFFFF) > 900
            if not cloud or not self.choices.now["mail"] or not cloud.signed_in or away or (tight and tight["left"] < 20):
                continue
            mail = cloud.new_mail()
            if mail is None:
                continue
            new = [] if self.mailSeen is None else [m for m in mail if m["id"] not in self.mailSeen]
            self.mailSeen = (self.mailSeen or set()) | {m["id"] for m in mail}
            for m in new[:3]:
                AppHelper.callAfter(self.notify, m["from"][:60], "Gmail", m["subject"][:200])
                if self.alerts.decide(m["from"][:60], "Gmail") != "ignore":
                    self.links.mail(m)

    @objc.python_method
    def watchMusic(self) -> None:
        """What's playing in Spotify, only while a screen shows it, and only once you've allowed it."""
        shown = None
        while True:
            time.sleep(5)
            if not self.hud.showing:
                continue
            try:
                now = mac.now_playing() if mac.spotify_open() and permissions.may_control("com.spotify.client") else None
            except mac.Trouble:
                now = None
            if now != shown:
                shown = now
                AppHelper.callAfter(self.hud.hear, "music", now)

    @objc.python_method
    def keepTime(self) -> None:
        """Reminders that are due, and routines."""
        now = datetime.now()
        for x in self.day.items or []:
            mark = (x["what"], x["start"])
            if x["kind"] == "reminder" and not x["all_day"] and 0 <= (now - x["start"]).total_seconds() < 180 and mark not in self.reminded:
                self.reminded.add(mark)
                self.notify("Reminder", "Reminders", x["what"])
        if self.session.state not in ("idle", "stopped"):
            return  # never in the middle of a conversation; there are ten minutes to find a gap
        for r in self.routines.due(now):
            log.info("Running a routine")
            self.session.ask(r["what"])

    @objc.python_method
    def timerRang(self, name: str) -> None:
        self.chat.tell(f"Your {name} is done." if "timer" in name else f"Time for {name}.", keep=600)
        AppHelper.callAfter(self.notify, "Timer", "Reminders", f"Your {name} is done." if "timer" in name else f"Time for {name}.")

    @objc.python_method
    def notify(self, who: str, app: str, text: str) -> None:
        """Someone got in touch. Your alert list decides what happens."""
        how = self.alerts.decide(who, app)
        if how == "ignore":
            return
        if self.night.quiet and app != "Reminders":  # the timers and reminders you set yourself still ring
            self.night.someone(who, app)
            return
        self.hud.hear("alert", {"who": who, "app": app, "text": text, "how": how})
        if line := words(who, app, text, how):
            self.chime("alert")
            self.session.announce(line)

    # What you press or type on screen.
    @objc.python_method
    def told(self, what: str, value) -> None:
        if what == "talk":
            (self.session.talk_down if value else self.session.talk_up)()
        elif what == "chat" and str(value).strip():
            Thread(target=self.chat.say, args=(str(value), "mac"), daemon=True).start()
        elif what == "call":
            self.setCall(bool(value))
        elif what == "phone" and value in PHONE_BUTTONS:
            Thread(target=self.pressPhone, args=(value,), name="phone setup", daemon=True).start()
        elif what == "texts" and value in ("set_up", "users", "access", "apple", "code", "forget", "off"):
            Thread(target=self.pressTexts, args=(value,), name="texts setup", daemon=True).start()
        elif what == "ask" and str(value).strip():
            self.chat.spoke("voice")
            self.session.ask(str(value).strip()[:4000])
        elif what == "stop":
            self.stopEverything()
        elif what == "stop_job":
            for job in [j for j in self.jobs.going() if str(j.id) == str(value)]:
                job.cancel.set()
        elif what == "part":
            if part := self.parts.get(str(value.get("name"))):
                part.told(str(value.get("what")), value.get("value"))
                if value.get("what") in ("look", "show_waiting", "due"):  # these are asking to see the part's own page
                    self.hud.open("people" if value["name"] == "people" else "school")
                    self.hud.hear("tab", value["name"])
        elif what == "choice":
            self.choose(str(value["key"]), value["value"])
        elif what == "alerts":
            try:
                self.alerts.save(value)
            except (KeyError, TypeError, ValueError, AttributeError):
                log.warning("The alert list wasn't saved, because part of it didn't make sense")
                self.hud.hear("alerts", self.alerts.rules)
        elif what == "try":
            self.notify(str(value["who"])[:60], str(value["app"])[:30], str(value["text"])[:500])
        elif what == "answer":
            self.approvals.answer(bool(value))
        elif what == "forget" and str(value) in self.notebook.facts():
            self.notebook.forget(str(value))
            self.memoryChanged()
        elif what == "routine":
            r = understand(str(value)[:300])
            if r and self.routines.add(r):
                self.hud.hear("routines", self.routines.all)
            else:
                self.hud.hear("caption", "Try it like this: every weekday at 7, give me my briefing.")
        elif what == "drop_routine":
            self.routines.remove(str(value))
            self.hud.hear("routines", self.routines.all)
        elif what == "connect" and value in ("studentvue", "schoology"):
            AppHelper.callAfter(self.connectSchool, value)
        elif what == "disconnect" and value in ("studentvue", "schoology"):
            keychain.forget(value)
            if value == "studentvue" and "grades" in self.parts:
                self.parts["grades"].forget()
            self.courses, self.assignments = (None, self.assignments) if value == "studentvue" else (self.courses, None)
            self.readSchool()
        elif what == "dropped" and isinstance(value, list):
            if exports := [p for p in value[:8] if is_takeout(p) and safety.file("read", p)]:
                Thread(target=self.addGoogle, args=(exports,), daemon=True).start()
                return
            good = [p for p in value[:8] if safety.file("read", p)]
            if good:
                self.dropped = (time.monotonic(), good)
                self.hud.hear("dropped", {"name": Path(good[0]).name if len(good) == 1 else f"those {len(good)} files"})
            else:
                self.hud.hear("caption", "I can't open that one.")
        elif what == "check" and not (self.checking and self.checking.is_alive()):
            self.checking = Thread(target=self.checkEverything, name="check", daemon=True)
            self.checking.start()
        elif what == "load_plugins":
            self.loadPlugins()
        elif what == "open_plugins":
            A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.fileURLWithPath_(str(config.ROOT / "plugins")))
        elif what == "google_add":
            Thread(target=self.addGoogleAccount, daemon=True).start()
        elif what == "show_browser":
            Thread(target=self.hands.browser.show, daemon=True).start()
        elif what == "showing":
            self.mindShown = value == "mind"
            if value == "chat":
                self.hud.hear("chat", ["before", self.chat.everything()])
            if value in ("school", "people", "care"):
                for name, part in self.parts.items():
                    self.hud.hear("part", {"name": name, "data": part.data()})
            if self.mindShown:
                Thread(target=lambda: AppHelper.callAfter(self.showMind), daemon=True).start()
        elif what == "mind_note" and (found := self.mind.details(str(value))):
            self.hud.hear("mind_note", found)
        elif what == "mind_search":
            self.hud.hear("mind_hits", {"q": str(value)[:200], "ids": [n.name for n, s in self.mind.search(str(value)[:200], 30) if s > 1.5]})
        elif what == "mind_open" and (note := self.mind.get(str(value))):
            if note.file.startswith("https://drive.google.com/"):
                A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.URLWithString_(note.file))
            else:
                target = note.file if note.file and Path(note.file).expanduser().exists() else str(self.mind.shelf.path(note))
                Thread(target=lambda: self.bus.send("caption", self.hands.now("open_file", path=target)), daemon=True).start()
        elif what == "mind_prune":
            self.mind.prune([str(v) for v in (value if isinstance(value, list) else [value])][:500])
            self.showMind()
        elif what == "mind_restore":
            self.mind.restore([str(v) for v in (value if isinstance(value, list) else [value])][:20_000])
            self.showMind()
        elif what == "open_brain":
            A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.fileURLWithPath_(str(config.DATA / "brain")))
        elif what == "pop_up":
            if value not in ("say", "ask"):
                self.chime("pop")
        elif what == "pop_open":
            if str(value).startswith("https://"):
                A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.URLWithString_(str(value)))
            else:
                Thread(target=lambda: self.bus.send("caption", self.hands.now("open_file", path=str(value))), daemon=True).start()
        elif what == "turn_up":
            Thread(target=self.turnUp, daemon=True).start()
        elif what == "stop_timer":
            self.timers.cancel(str(value))
        elif what == "music" and value in ("play", "pause", "next", "back"):
            Thread(target=self.pressMusic, args=(value,), daemon=True).start()
        elif what == "try_voice":
            self.session.announce("Good day. This is how I sound.")
        elif what == "undo":
            Thread(target=lambda: self.bus.send("caption", self.hands.now("undo_last")), daemon=True).start()
        elif what == "open_memory":
            self.notebook.make()
            A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.fileURLWithPath_(str(config.DATA / "memory.md")))
        elif what == "open_keys":
            self.openKeySettings_(None)
        elif what == "permit" and value in {p.id for p in permissions.ALL}:
            Thread(target=permissions.ask_one, args=(value,), daemon=True).start()
        elif what == "free" and self.brains.free:
            if value == "add":
                AppHelper.callAfter(self.connectFree)
            elif value == "site":
                A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.URLWithString_("https://openrouter.ai/settings/keys"))
            elif value == "remove":
                self.forgetFree()
        elif what == "sign_in" and self.brains.cloud:
            self.signInToClaude()

    @objc.python_method
    def choose(self, key: str, value) -> None:
        if self.choices.set(key, value):
            if key in ("name", "use_name"):
                self.session.call(self.choices.call_you)
            elif key == "brain":
                self.session.use_brain(value)
            elif key == "wake":
                self.setWake()
            elif key == "qwen":
                self.session.nap(value == "away")
            elif key in ("voice", "pace"):
                self.session.sound_like(self.choices.now["voice"], self.pace(), "This is how I'll sound from now on.")
            elif key == "talk":
                self.keys.use(self.keyLogic())
            elif key == "speaker":
                talk_through(value)
                Thread(target=sound.start_over, daemon=True).start()
            elif key == "phone_awake":
                self.phone.keep_awake()
            elif key == "at_login":
                Thread(target=startup.set_open_at_login, args=(bool(value),), daemon=True).start()
        self.hud.hear("choices", self.choices.now)
        self.panelItem.setState_(self.choices.now["panels"])

    @objc.python_method
    def checkEverything(self) -> None:
        """Because you pressed the button under Controls. It opens Calculator and TextEdit behind everything for a moment."""
        cloud, local = self.brains.cloud, self.brains.brain
        found = [("Talk key", bool(self.keys.start()), "Hold Right Option in any app"), ("Claude", bool(cloud and cloud.check_sign_in()), "Signed in with your plan" if cloud and cloud.signed_in else "Sign in under Connections"),
                 ("Qwen4", local.ready or not local.unavailable_reason(), "Ready" if local.ready else local.unavailable_reason() or "Asleep until you're away" if self.brains.nap else "Still waking up")]
        if self.freeKey:
            wrong = self.brains.free.check()
            found.append(("Free models", not wrong, wrong or f"{self.brains.free.named('easy')} and {self.brains.free.named('strong')}"))
        show = lambda done: AppHelper.callAfter(self.hud.hear, "checks", {"done": done, "list": [{"what": w, "works": ok, "words": s} for w, ok, s in found]})
        show(False)
        for result in selftest.checks():
            found.append(result)
            show(False)
        show(True)

    # Your second brain
    @objc.python_method
    def startMind(self) -> None:
        """First what it already knows: what you asked it to remember. Then the big read, whenever you're away."""
        try:
            if remembered := [f for f in self.notebook.facts() if f not in {x.text for x in self.mind.get("You").facts}]:
                self.mind.learn([{"name": "You", "facts": remembered}])
            self.mind.sweep(files.trash)
        except Exception:
            log.exception("The second brain couldn't tidy up")  # and carries on with the rest
        log.info("Your second brain has %d notes", len(self.mind))
        Thread(target=self.watchNotes, name="notes", daemon=True).start()
        if not os.environ.get("VECTOR_DATA"):  # a test with throwaway settings must never go through your real files
            if self.choices.now["big_read"]:
                self.reader.waiting()  # puts everything on the map by name, and counts what's left
                AppHelper.callAfter(self.showReading, self.reader.state())
            self.shift.run()

    @objc.python_method
    def addGoogle(self, exports: list[str]) -> None:
        """A Google Takeout you dropped on the window. The mail and calendars are sorted now, and Qwen4 reads it all while you're away."""
        self.bus.send("caption", "Sorting through your Google files. This can take a few minutes.")
        total = {"documents": 0, "emails": 0, "events": 0}
        for path in exports:
            try:
                for k, n in self.takeout.add(path).items():
                    total[k] += n
            except Exception:
                log.exception("Couldn't read a Google export")
                self.bus.send("caption", "I couldn't open that Google export. Try downloading it again.")
                return
        self.session.announce(f"Got it. That's {total['documents']} documents, {total['emails']} emails you sent and {total['events']} calendar events. I'll read them while you're away.")

    @objc.python_method
    def heldBack(self) -> tuple[str, ...]:
        """What Claude isn't shown from the second brain. The local brain always sees all of it."""
        return () if self.choices.now["brain_texts"] else ("texts",)

    @objc.python_method
    def suggestPruning(self) -> None:
        """Once a week, on Sunday from 5 PM, while you're here. You decide what goes."""
        now, asked = datetime.now(), config.DATA / "brain" / ".suggested.json"
        if now.weekday() != 6 or now.hour < 17 or read_file(asked, "") == now.date().isoformat() or self.youAreAway():
            return
        save_file(asked, now.date().isoformat())
        if (n := len(self.mind.worth_pruning())) >= 3:
            self.speak(f"Your second brain has {n} notes that look worth pruning. They're under Brain, in Timelines, whenever you like.")

    @objc.python_method
    def watchNotes(self) -> None:
        """Picks up notes you change in the folder yourself, and empties the pruned pile after 30 days."""
        day = datetime.now().date()
        while True:
            time.sleep(60)
            try:
                if self.mind.reload():
                    self.mindChanged()
                self.suggestPruning()
                if datetime.now().date() != day:
                    day = datetime.now().date()
                    self.mind.sweep(files.trash)
            except Exception:
                log.exception("Looking after the second brain hit a problem")

    @objc.python_method
    def youAreAway(self) -> bool:
        """Five minutes without touching the Mac, plugged in, and nobody talking to Vector. If a video could be playing, three hours."""
        if self.session.state not in ("idle", "stopped") or self.brains.brain.cloud or self.chat.turn:
            return False
        alone = Q.CGEventSourceSecondsSinceLastEventType(Q.kCGEventSourceStateCombinedSessionState, 0xFFFFFFFF)
        return alone > 300 and mac.plugged_in() and (alone > 3 * 3600 or not mac.screen_held_on())

    @objc.python_method
    def askLocal(self, messages: list[dict], shape: dict, stop) -> dict | None:
        """Qwen4 answers in a fixed shape. The Mac stays awake while it reads, but the screen can sleep."""
        info = F.NSProcessInfo.processInfo()
        awake = info.beginActivityWithOptions_reason_(F.NSActivityIdleSystemSleepDisabled, "Reading for your second brain")
        try:
            return self.brains.brain.fill_in(messages, shape, stop)
        finally:
            info.endActivity_(awake)

    @objc.python_method
    def readAwhile(self, ask, may) -> int:
        read = self.reader.read_for_a_while()
        if care := self.parts.get("care"):
            care.read(read)
        return read

    @objc.python_method
    def showShift(self, state: dict) -> None:
        if care := self.parts.get("care"):
            care.shift = state
            care._refresh()

    # The free models online
    @objc.python_method
    def showFree(self) -> None:
        free = self.brains.free
        if free:
            self.hud.hear("free", {"on": bool(self.freeKey), "quick": free.named("easy"), "strong": free.named("strong"), "left": free.left, "limit": free.limit, "says": free.unavailable_reason() if self.freeKey else ""})

    @objc.python_method
    def connectFree(self) -> None:
        """You paste your own key into a Mac box, and it goes straight to your Keychain."""
        typed = login.ask("Connect the free models", "Paste your key from openrouter.ai. It's kept in your Mac's Keychain, and only sent to OpenRouter. Free models may keep what you ask them, so Vector never tells them anything about you.",
                          [("key", "OpenRouter key", True)])
        if not typed:
            return
        if not re.fullmatch(r"sk-or-[\w-]{20,200}", typed["key"]):
            self.hud.hear("caption", "That doesn't look like an OpenRouter key. They start with sk-or.")
            return
        self.freeKey = typed["key"]

        def go() -> None:
            self.brains.free.trouble = ""
            self.brains.free.refresh()
            wrong = self.brains.free.check()
            if wrong and "accept" in wrong:
                self.freeKey = ""
            else:
                keychain.save("openrouter", {"key": self.freeKey})
            AppHelper.callAfter(self.showFree)
            self.bus.send("caption", wrong or f"Connected. {self.brains.free.named('easy')} takes easy questions, and {self.brains.free.named('strong')} fills in when Claude runs out.")
        Thread(target=go, name="free", daemon=True).start()

    @objc.python_method
    def forgetFree(self) -> None:
        keychain.forget("openrouter")
        self.freeKey, self.brains.free.trouble, self.brains.free.left = "", "", None
        self.showFree()

    @objc.python_method
    def showReading(self, state: dict) -> None:
        left = state["left"]
        self.hud.hear("mind_reading", f"Read {state['done']:,} things so far" + (f", {left:,} to go. It carries on when you're away and plugged in." if left else ". It's all caught up.") if state["done"] or left else "")

    @objc.python_method
    def mindChanged(self) -> None:
        if self.mindShown and not self.mindWaiting:  # many can change at once, so they're told together
            self.mindWaiting = True
            soon = Timer(1.5, lambda: AppHelper.callAfter(self.tellMind))
            soon.daemon = True  # so closing Vector never waits for it
            soon.start()

    @objc.python_method
    def tellMind(self) -> None:
        self.mindWaiting = False
        self.hud.hear("mind_new", len(self.mind))

    @objc.python_method
    def showMind(self) -> None:
        self.hud.hear("mind", self.mind.graph() if len(self.mind) else None)
        self.hud.hear("mind_pile", {"pile": self.mind.pile()[:60], "suggest": self.mind.worth_pruning()})

    @objc.python_method
    def loadPlugins(self) -> None:
        """Everything in the plugins folder. A broken one is listed under Controls, and stops nothing else."""
        found, servers, problems = plugins.load(config.ROOT / "plugins")
        self.hands.plugins = found
        self.hands.tools = {t.name: t for t in self.hands._tools()}
        if self.brains.cloud:
            self.brains.cloud.use_plugins(servers)
        self.hud.hear("plugins", {"list": [{"name": t.name.replace("_", " "), "about": t.about, "asks": t.judge().what != "go"} for t in found] + [{"name": n, "about": "A server of its own", "asks": True} for n in servers], "problems": problems})

    @objc.python_method
    def memoryChanged(self) -> None:
        self.session.reread()
        AppHelper.callAfter(self.hud.hear, "memory", self.notebook.facts())

    @objc.python_method
    def answerAtOnce(self, text: str) -> str | None:
        """Runs on the conversation's thread, so anything on screen is passed to the main one."""
        if self.wake.call and not self.chat.turn and BYE.match(text):
            AppHelper.callAfter(self.setCall, False)
            return "Goodbye."
        who = texting.wants_reading(text)
        if who is not None:
            self.session.keep_private()
            texts = self.inbox.recent(30 if who else 4)
            return texting.aloud(texts, who) if texts is not None else "I can't read your texts until Full Disk Access is on. You can turn it on under Controls."
        if said := self.askParts(text):
            return said
        if sending := texting.wants_sending(text):
            self.session.keep_private()
            return self.sendText(*sending)
        command = commands.spot(text)
        if command and command.do == "sleep":
            if command.value:
                self.night.sleep()
                AppHelper.callAfter(self.hud.clear)
                return command.reply
            if self.night.quiet:
                hello = f"{'Good morning' if datetime.now().hour < 12 else 'Hello again'}{f', {self.choices.call_you}' if self.choices.call_you else ''}."
                return f"{hello} {self.night.wake() or 'Nothing came in while you slept.'}"
            command = None  # just a hello, so a brain can answer it
        if self.night.over() and (missed := self.night.wake()):
            if not self.chat.tell(missed):
                self.session.announce(missed)  # you're clearly up, so here's what you slept through
        if command is None:
            return instant.answer(text)
        if command.do == "call":
            if self.chat.from_phone:
                if command.value and self.chat.by_message:
                    return "I can't take regular calls. Open my page on your home screen and tap Call, and I'll pick up."
                return "Tap Call at the top of this page, and I'll pick up." if command.value else "Goodbye."
            AppHelper.callAfter(self.setCall, command.value)
        elif command.do == "open" and self.chat.from_phone:
            return command.reply if command.reply != "Here you are." else None  # there's no point opening it on a screen you can't see
        elif command.do == "stop":
            self.stopEverything() if re.search(r"\b(?:everything|all)\b", text, re.I) else self.session.stop()
        elif command.do == "panels":
            if care := self.parts.get("care"):
                AppHelper.callAfter(care.change_setting, "panels", command.value, self.choose)
            else:
                AppHelper.callAfter(self.choose, "panels", command.value)
        elif command.do == "open":
            AppHelper.callAfter(self.hud.open, command.value)
        elif command.do == "pop":
            if command.value in ("clear", "keep"):
                AppHelper.callAfter(getattr(self.hud, command.value))
                return "Done." if command.value == "clear" else "I'll leave it there."
            if not self.showCard(command.value):
                return None  # there's nothing to show yet, so a brain can say why
        else:
            return self.doNow(command, text)
        return command.reply

    @objc.python_method
    def sendText(self, app: str, who: str, what: str) -> str:
        """Always asks first, and shows exactly who and what."""
        try:
            name, number = texting.People().find(who)
            if not self.approvals.ask(f"Shall I send this to {name}?", f"“{what}”"):
                return "All right, I won't send it."
            if app == "WhatsApp":
                return texting.fill_whatsapp(number, what)
            said = texting.send(number, what)
            if care := self.parts.get("care"):
                care.sent(f"a message to {name}")
            return said
        except mac.Trouble as e:
            return str(e)

    @objc.python_method
    def doNow(self, command, text: str) -> str | None:
        """Everyday things, done on the spot. None means it isn't one after all, so a brain should answer."""
        do, value, hands = command.do, command.value, self.hands
        if do == "launch":
            if site := mac.SITES.get(value):
                return hands.now("open_website", url=site, account=command.reply)
            if command.reply:
                return None
            return hands.now("open_app", name=value) if mac.find_app(value) else None
        if do == "quit_app":
            return hands.now("quit_app", name=value) if mac.find_app(value) else None
        if do == "music":
            said = hands.now("music", **value)
            if value.get("action") != "what":
                Thread(target=self.popMusic, args=(1.2, self.chat.from_phone), daemon=True).start()
            return said
        if do == "volume":
            return hands.now("set_volume", level=value)
        if do == "dark_mode":
            return hands.now("dark_mode", on=value)
        if do == "undo_last":
            return hands.now("undo_last")
        if do == "timer":
            if not (found := when.length(value)):
                return None
            label = self.timers.start(found[0].total_seconds(), command.reply)
            if self.chat.from_phone and not self.chat.by_message:
                for going in [t for t in self.timers.going() if t[0] == label]:
                    self.chat.show(cards.timer(*going))
            return f"{label[:1].upper()}{label[1:]}, starting now."
        if do == "timer_off":
            return "Timer's off." if self.timers.cancel() else "There's no timer running."
        if do == "timer_left":
            going = self.timers.left()
            return f"{remaining(going[0][1])[:1].upper()}{remaining(going[0][1])[1:]} left." if going else "There's no timer running."
        if do == "remember":
            said = hands.now("remember", fact=value)
            if said.startswith("Remembered"):
                self.mind.learn([{"name": "You", "facts": [value]}])
            self.memoryChanged()
            return "I'll remember that." if said.startswith("Remembered") else said
        if do == "forget":
            gone = self.notebook.forget(value)
            self.memoryChanged()
            return "Forgotten." if gone else None
        if do == "prune":
            found = self.mind.get(value) or next((n for n, s in self.mind.search(value, 1) if s > 7), None)
            if not found:
                return None
            gone = self.mind.prune([found.name])
            AppHelper.callAfter(self.showMind)
            return f"Pruned {found.name}{f' and the {len(gone) - 1} notes on it' if len(gone) > 1 else ''}. It's in the pile for 30 days."
        if do == "unprune":
            back = self.mind.restore(next((g["files"] for g in self.mind.pile() if g["name"].lower() == value.lower()), []))
            AppHelper.callAfter(self.showMind)
            return f"{back[0] if len(back) == 1 else f'{len(back)} notes'} back where {'it was' if len(back) == 1 else 'they were'}." if back else None
        if do == "routine":
            r = understand(value)
            if not r or not self.routines.add(r):
                return None
            AppHelper.callAfter(self.hud.hear, "routines", self.routines.all)
            return f"Done. {routine_in_words(r)[:1].upper()}{routine_in_words(r)[1:]}."
        if do == "remind":
            now = datetime.now()
            found = when.find(value, now)
            if not found or not found[1]:
                return None  # no clear time, so Claude can work it out
            at, what = found
            said = hands.now("add_reminder", what=what[:1].upper() + what[1:], when=at.isoformat())
            return f"I'll remind you {when.say(at, now)}." if said.startswith("Reminder saved") else said
        return None

    # Permissions and menus.
    @objc.python_method
    def askForEverything(self) -> None:
        def say(text: str) -> None:
            AppHelper.callAfter(self.hud.hear, "caption", text)

        missing = permissions.ask_all(say, lambda: None)
        (config.DATA / "ask_permissions").unlink(missing_ok=True)
        log.info("Permissions still missing: %s", missing or "none")
        say(f"Still off: {', '.join(missing)}." if missing else "Everything is on. Thank you.")

    @objc.python_method
    def askPermissions(self) -> None:
        AV.AVCaptureDevice.requestAccessForMediaType_completionHandler_(
            AV.AVMediaTypeAudio, lambda ok: log.info("Microphone allowed: %s", bool(ok)))
        allowed = self.keys.start()
        self.hud.hear("keys", bool(allowed))
        self.keyItem.setHidden_(bool(allowed))
        if not allowed:
            self.keys.ask_permission()
            log.info("Waiting for Input Monitoring permission")

            def retry(timer):
                if self.keys.start():
                    timer.invalidate()
                    self.keyItem.setHidden_(True)
                    self.hud.hear("keys", True)

            every(2, retry)

    @objc.python_method
    def makeMenuBar(self) -> None:
        bar = A.NSMenu.alloc().init()

        def menu(title: str, *entries) -> None:
            inside = A.NSMenu.alloc().initWithTitle_(title)
            for entry in entries:
                if entry is None:
                    inside.addItem_(A.NSMenuItem.separatorItem())
                else:
                    inside.addItemWithTitle_action_keyEquivalent_(*entry)
            bar.addItemWithTitle_action_keyEquivalent_(title, None, "").setSubmenu_(inside)

        menu("Vector", ("About Vector", "orderFrontStandardAboutPanel:", ""), None, ("Hide Vector", "hide:", "h"),
             ("Quit Vector", "terminate:", "q"))
        menu("Edit", ("Undo", "undo:", "z"), ("Redo", "redo:", "Z"), None, ("Cut", "cut:", "x"), ("Copy", "copy:", "c"),
             ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a"))
        menu("View", *((title, "showScreen:", str(i + 1)) for i, title in enumerate(SCREENS)))
        menu("Window", ("Open Vector", "openVector:", "0"), ("Minimize", "performMiniaturize:", "m"),
             ("Close", "performClose:", "w"))
        A.NSApp.setMainMenu_(bar)

    @objc.python_method
    def makeStatusMenu(self) -> None:
        self.item = A.NSStatusBar.systemStatusBar().statusItemWithLength_(A.NSVariableStatusItemLength)
        self.item.button().setImage_(
            A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("circle.circle.fill", "Vector"))
        menu = A.NSMenu.alloc().init()

        def add(title, action, key=""):
            entry = menu.addItemWithTitle_action_keyEquivalent_(title, action, key)
            entry.setTarget_(self)
            return entry

        self.keyItem = add("Allow the talk key…", "openKeySettings:")
        self.keyItem.setHidden_(True)
        add("Open Vector", "openVector:")
        self.talkItem = add("Start talking", "toggleTalk:")
        self.callItem = add("Call Vector", "toggleCall:")
        add("Stop everything", "stopAll:")
        menu.addItem_(A.NSMenuItem.separatorItem())
        self.panelItem = add("Pop-ups on your screen", "togglePanels:")
        self.panelItem.setState_(self.choices.now["panels"])
        menu.addItem_(A.NSMenuItem.separatorItem())
        self.brainItems = {}
        for name, title in {"auto": "Pick the best brain each time", **{n: f"Only {b.label}" for n, b in self.brains.brains.items()}}.items():
            entry = add(title, "pickBrain:")
            entry.setRepresentedObject_(name)
            self.brainItems[name] = entry
        menu.addItem_(A.NSMenuItem.separatorItem())
        add("Open settings file", "openSettings:")
        add("Quit Vector", "quit:", "q")
        menu.setDelegate_(self)
        self.item.setMenu_(menu)
        self.markBrain()

    @objc.python_method
    def markBrain(self) -> None:
        for name, entry in self.brainItems.items():
            entry.setState_(A.NSControlStateValueOn if name == self.brains.mode else A.NSControlStateValueOff)
        self.hud.hear("brain", self.brains.brain.label)

    def menuWillOpen_(self, _):
        self.talkItem.setTitle_("Finish talking" if self.session.state == LISTENING else "Start talking")

    def showScreen_(self, sender):
        self.hud.open(str(sender.title()).lower())

    def openVector_(self, _):
        self.hud.open()

    def applicationShouldHandleReopen_hasVisibleWindows_(self, _, visible):
        self.hud.open()
        return True

    def toggleTalk_(self, _):
        (self.session.talk_up if self.session.state == LISTENING else self.session.talk_down)()

    def togglePanels_(self, _):
        self.choose("panels", not self.choices.now["panels"])

    def stopAll_(self, _):
        self.stopEverything()

    def pickBrain_(self, sender):
        self.choose("brain", str(sender.representedObject()))

    def openSettings_(self, _):
        A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.fileURLWithPath_(str(config.ROOT / "settings.toml")))

    def openKeySettings_(self, _):
        A.NSWorkspace.sharedWorkspace().openURL_(F.NSURL.URLWithString_(KEY_SETTINGS))

    def screensChanged_(self, _):
        self.hud.hear("choices", self.choices.now)  # puts the orb back in its corner

    def quit_(self, _):
        A.NSApp.terminate_(None)

    def applicationWillTerminate_(self, _):
        for part in self.parts.values():
            part.host.closing = True  # so work in progress is picked up again next time, rather than counted as paused by you
        self.jobs.stop()
        self.phone.close()
        self.wake.stop()
        self.hands.browser.close()
        self.session.shutdown()


def main() -> None:
    set_up_logs()
    faulthandler.enable(open(config.ROOT / "logs" / "crash.log", "a"))  # if Vector ever stops dead, this says where
    app = A.NSApplication.sharedApplication()
    app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular)
    delegate = VectorApp.alloc().init()
    app.setDelegate_(delegate)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: A.NSApp.terminate_(None))
    AppHelper.runEventLoop(installInterrupt=False)
