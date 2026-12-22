"""Work in the background, and the parts that plug in to Vector."""
import re
import time
from threading import Event

from vector.brain import errand
from vector.core.jobs import Jobs
from vector.core.session import PERSONA


def wait(until, seconds=3):
    end = time.time() + seconds
    while not until() and time.time() < end: time.sleep(.01)
    return until()


def test_jobs_run_side_by_side_and_say_when_theyre_done():
    seen, over, go = [], [], Event(); jobs = Jobs(lambda j: seen.append((j.title, len(j.steps), j.how)), over.append)
    def research(report, cancel): report("Reading one"); report("Reading one"); report("Reading two"); go.wait(3); return "I found four."
    a, b = jobs.start("Research", research), jobs.start("Notes", lambda report, cancel: go.wait(3) and None); assert wait(lambda: len(a.steps) == 2) and [j.title for j in jobs.going()] == ["Research", "Notes"], "the same step isn't shown twice"
    go.set(); assert wait(lambda: len(over) == 2) and (a.how, a.says) == ("done", "I found four.") and (b.how, b.says) == ("done", "") and jobs.going() == [] and a.for_screen()["steps"] == ["Reading one", "Reading two"] and seen[-1][2] == "done"


def test_one_job_can_be_stopped_and_a_broken_one_says_so():
    over = []; jobs = Jobs(finished=over.append)
    def slow(report, cancel): cancel.wait(5); report("too late"); return "never said"
    jobs.start("Summer programs", slow); jobs.start("Chem notes", slow); assert jobs.stop("the summer one") == ["Summer programs"] and wait(lambda: len(over) == 1) and over[0].how == "stopped" and over[0].says == "" and over[0].steps == []
    assert [j.title for j in jobs.going()] == ["Chem notes"] and jobs.stop() == ["Chem notes"] and wait(lambda: len(over) == 2)
    def broken(report, cancel): raise ValueError("x")
    jobs.start("Making slides", broken); assert wait(lambda: len(over) == 3) and over[2].how == "failed" and over[2].says == "I ran into a problem with making slides."


def test_a_job_can_never_send_share_or_delete():
    names = ("Gmail__send_message", "Gmail__reply", "Gmail__forward", "Google_Drive__share_file", "Google_Drive__trash_file", "Gmail__delete_draft", "Google_Drive__request_access", "Gmail__trash_thread")
    assert all(errand.NEVER_HERE.search(n) for n in names) and not any(errand.NEVER_HERE.search(n) for n in ("Google_Docs__create_document", "Gmail__create_draft", "Gmail__search_threads", "Google_Drive__copy_file"))
    can = lambda group, name: bool(re.match(errand.GROUPS[group], name)); assert can("gmail_draft", "Gmail__create_draft") and not can("gmail_read", "Gmail__create_draft") and can("docs", "Google_Docs__update_doc") and not can("docs", "Gmail__search_threads") and can("drive", "Google_Drive__copy_file")


def test_every_part_that_loads_keeps_to_the_rules(tmp_path):
    """Whatever the parts do, none may answer everything, or make you wait when you talk."""
    import importlib
    from pathlib import Path
    from vector.hands.safety import NEVER, OK
    from .fake_host import FakeHost
    root = Path(__file__).parents[1] / "vector" / "parts"
    for folder in [f for f in root.iterdir() if (f / "__init__.py").exists()]:
        kind = getattr(importlib.import_module(f"vector.parts.{folder.name}"), "part", None)
        if not kind: continue
        part = kind(FakeHost(tmp_path / folder.name, folder.name)); names = [t.name for t in part.tools()]; assert len(names) == len(set(names))
        for said in ("why is the sky blue", "tell me a joke", "open Spotify", "what's the weather like", "thanks"):
            t = time.time(); assert not part.wants(said) and part.answer(said) is None, (folder.name, said); assert time.time() - t < .3, (folder.name, said)
        assert part.rule == "" or len(part.rule) < 1500


def test_vectors_instructions_still_fit(): assert len(PERSONA) < 1500
