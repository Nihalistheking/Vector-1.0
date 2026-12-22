"""School, with a made-up gradebook in the shape StudentVUE sends, and a made-up Schoology calendar. No real school is contacted."""
from datetime import date
from html import escape

import pytest

from vector.hands import school as s

TODAY = date(2026, 12, 21)
BOOK = """<Gradebook Type="Traditional"><Courses>
<Course Period="1" Title="CHEMISTRY (SCI201)" Room="12" Staff="T. Rivera"><Marks><Mark MarkName="S1" CalculatedScoreString="B+" CalculatedScoreRaw="88.4"><GradeCalculationSummary>
<AssignmentGradeCalc Type="Tests" Weight="60%" Points="170.00" PointsPossible="200.00" CalculatedMark="B"/><AssignmentGradeCalc Type="Homework" Weight="40%" Points="93.5" PointsPossible="100.00" CalculatedMark="A"/>
<AssignmentGradeCalc Type="TOTAL" Weight="100%" Points="263.5" PointsPossible="300"/></GradeCalculationSummary><Assignments>
<Assignment Measure="Limiting Reactants &amp;amp; Yield" Type="Tests" Date="12/01/2026" DueDate="12/02/2026" Score="18 out of 20.0000" Points="18.00 / 20.0000"/>
<Assignment Measure="Quiz 9" Type="Tests" Date="12/15/2026" DueDate="12/15/2026" Score="17 out of 20.0000" Points="17.00 / 20.0000"/>
<Assignment Measure="Lab report" Type="Homework" Date="12/18/2026" DueDate="12/22/2026" Score="Not Graded" Points="30.0000 Points Possible"/></Assignments></Mark></Marks></Course>
<Course Period="2" Title="US History" Staff=""><Marks><Mark MarkName="S1" CalculatedScoreString="A" CalculatedScoreRaw="93.1"><Assignments><Assignment Measure="Essay" Type="Essays" DueDate="12/10/2026" Points="47 / 50"/></Assignments></Mark></Marks></Course>
<Course Period="3" Title="PE" Staff=""><Marks/></Course></Courses></Gradebook>"""
ICS = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nSUMMARY:Lab report\r\nDTSTART;VALUE=DATE:20261222\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nSUMMARY:Reading quiz\\, ch\r\n  4\r\nDTSTART:20261223T075900Z\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nSUMMARY:Old\r\nDTSTART:20261101T075900Z\r\nEND:VEVENT\r\nEND:VCALENDAR"


def server(answer):
    asked = []
    def fetch(url, body=None, headers=None): asked.append((url, body)); return f"<soap><ProcessWebServiceRequestResult>{escape(answer)}</ProcessWebServiceRequestResult></soap>"
    return fetch, asked


def test_reads_a_gradebook():
    fetch, asked = server(BOOK); courses = s.StudentVue("studentvue.example.org/PXP2_Login.aspx", "me", "p<w&d", fetch).courses()
    assert [c.name for c in courses] == ["Chemistry", "US History", "PE"] and asked[0][0] == "https://studentvue.example.org/Service/PXP2Communication.asmx" and len(asked) == 1 and b"p&lt;w&amp;d" in asked[0][1]
    c = courses[0]; assert (c.grade, c.letter, len(c.work)) == (88.4, "B+", 3) and c.work[0].name == "Limiting Reactants & Yield" and c.work[1].percent == 85 and c.work[2].score is None and c.work[2].out_of == 30


def test_what_if_is_exact():
    c = s.StudentVue("a.example.org", "u", "p", server(BOOK)[0]).courses()[0]; start, each = line = s.what_if(c)
    # By hand: tests become (170 + 98) / 300, worth 60%, and homework stays 93.5% of 40%
    assert start + each * 98 == pytest.approx(60 * 268 / 300 + 40 * .935) and s.needed(line, 90) == 93 and start + each * 93 >= 90 > start + each * 92
    history = s.what_if(s.StudentVue("a.example.org", "u", "p", server(BOOK)[0]).courses()[1]); assert history[0] + history[1] * 100 == pytest.approx(100 * 147 / 150)
    assert s.needed((73.6667, 1 / 6), 90) == 98 and s.what_if(s.Course("New")) is None


def test_a_wrong_login_is_never_retried():
    fetch, _ = server('<RT_ERROR ERROR_MESSAGE="Invalid user id or password"/>')
    with pytest.raises(s.WrongLogin, match="won't try it again"): s.StudentVue("a.example.org", "u", "p", fetch).courses()
    with pytest.raises(s.SchoolTrouble, match="don't trust"): s.StudentVue("a.example.org", "u", "p", server('<!DOCTYPE x [<!ENTITY a "b">]><x/>')[0]).courses()
    with pytest.raises(s.SchoolTrouble): s.StudentVue("a.example.org", "u", "p", lambda *a: "<html>down</html>").courses()


def test_addresses_are_secure():
    for typed, kept in ((" http://StudentVUE.example.org ", ""), ("studentvue.example.org/PXP2_Login_Student.aspx?regenerate=true", ""), ("HTTPS://studentvue.example.org/ALCS", "/ALCS"), ("studentvue.example.org/acs/", "/acs"),
                        ("https://studentvue.example.org/aps_pvue/PXP2_Login.aspx", "/aps_pvue"), ("studentvue.example.org/rt2910/Service/PXPCommunication.asmx", "/rt2910"), ("studentvue.example.org/Home_PXP2.aspx", "")):
        assert s.tidy_address(typed) == "https://studentvue.example.org" + kept, typed
    for bad in ("", "not an address", "localhost", "10.0.0.1", "javascript:alert(1)", "a.example.org/x y", "a.example.org/%2e%2e/x"):
        with pytest.raises(s.SchoolTrouble): s.tidy_address(bad)
    with pytest.raises(s.SchoolTrouble, match="isn't secure"): s._fetch("http://example.org")


def test_due_dates_and_the_screen():
    courses = s.StudentVue("a.example.org", "u", "p", server(BOOK)[0]).courses(); cal = s.fetch_calendar("webcal://x.example.org/feed", TODAY, lambda url: ICS if url.startswith("https://") else "")
    assert [(w.name, w.due.day) for w in cal][0] == ("Lab report", 22) and cal[1].name == "Reading quiz, ch 4" and len(cal) == 2
    v = s.for_screen(courses, cal, TODAY); assert v["gpa"] == "3.50" and [c["name"] for c in v["classes"]] == ["Chemistry", "US History"] and v["classes"][0]["last"] == "Quiz 9, 17 of 20"
    assert [d["what"] for d in v["due"]] == ["Lab report", "Reading quiz, ch 4"], "the lab report is only listed once" 
    assert v["due"][0]["when"] == "Tomorrow" and v["due"][0]["soon"] and v["tests"][v["test"]]["name"] == "Chemistry" and "1.6" not in str(v["noticed"])
    words = s.in_words(courses, cal, TODAY); assert "Chemistry: 88.4% B+ (recent:" in words and "93 for 90%" in words and "Due: Lab report tomorrow" in words
    with pytest.raises(s.SchoolTrouble, match="not a calendar"): s.fetch_calendar("https://x.example.org", TODAY, lambda url: "<html>")


def test_it_can_only_read(): assert not [n for n in dir(s) if any(w in n.lower() for w in ("submit", "upload", "post", "hand_in"))]


def random_course(r):
    kinds = {k: (r.choice([0, 10, 25, 40, 60]), 0.0, 0.0) for k in r.sample(["Tests", "Homework", "Labs", "Quizzes"], r.randint(1, 4))}
    kinds = {k: (w, round(r.random() * o, 1), o) for k, (w, _, _) in kinds.items() for o in [float(r.choice([0, 50, 137, 400]))]}
    return s.Course("X", grade=85.0, weights=kinds)


def test_the_slider_and_vector_always_agree():
    """The page does its own sums while you drag. This runs that code on random gradebooks and compares."""
    import json, random, re, shutil, subprocess
    from pathlib import Path
    js = (Path(__file__).parents[1] / "vector/hud/web/hud.js").read_text(); node = shutil.which("node") or next(iter(map(str, Path(__file__).parents[1].glob(".venv/lib/python*/site-packages/playwright/driver/node"))), None)
    if not node: pytest.skip("needs node")
    code = re.search(r"function gradeLine\(.*?\n}\n", js, re.S)[0] + re.search(r"const lowest = .*?;\n", js)[0]
    r, cases = random.Random(7), []
    while len(cases) < 400:
        c = random_course(r); worth = r.choice([5, 20, 50, 100, 250]); table = s.score_table(c)
        if (line := s.what_if(c, worth)) and line[1] > 0: cases.append((table, s.usual_kind(table), worth, *line, s.needed(line, 90)))
    asked = json.dumps([[{"kinds": t}, k, w] for t, k, w, *_ in cases])
    out = json.loads(subprocess.run([node, "-e", code + f"console.log(JSON.stringify({asked}.map(([c,k,w])=>{{const l=gradeLine(c,k,w);return [l.start,l.each,lowest(l,90)]}})))"], capture_output=True, text=True, check=True).stdout)
    for (*_, start, each, need), (a, b, n) in zip(cases, out): assert (a, b) == (pytest.approx(start), pytest.approx(each)) and n == need


def test_what_if_in_words():
    c = s.StudentVue("a.example.org", "u", "p", server(BOOK)[0]).courses(); say = lambda *a, **k: s.answer_what_if(c, *a, **k)
    assert say("chem", goal=90) == "Chemistry is 88.4% now. For one more score worth 100 points counted as Tests: 90% needs 93% (93 out of 100)."
    assert "getting 45 out of 50 makes it" in say("Chemistry", 50, "homework", 45) and "counted as Homework" in say("Chemistry", 50, "home")
    assert "can't tell which class" in say("biology") and "Chemistry, US History" in say("biology") and "counts these kinds of work: Tests, Homework" in say("chem", kind="Labs")
    assert "any score at all" in say("us history", goal=30) and "one score can't do" in say("chem", 5, goal=95)


def test_a_new_kind_of_work_still_counts():
    """The first test of the term: only homework has scores so far, but tests are worth 60%."""
    c = s.Course("Bio", 95.0, weights={"Tests": (60, 0, 0), "Homework": (40, 95, 100)}); start, each = s.what_if(c)
    assert start == pytest.approx(38) and start + each * 90 == pytest.approx(92) and s.what_if(c, 0) is None


def test_older_servers_still_work_and_a_wrong_password_is_only_sent_once():
    def only(name, answer):
        asked = []
        def fetch(url, body=None, headers=None):
            asked.append(url)
            if name not in url: raise s.SchoolTrouble("not there")
            return f"<x><ProcessWebServiceRequestResult>{escape(answer)}</ProcessWebServiceRequestResult></x>"
        return fetch, asked
    fetch, asked = only("/PXPCommunication", BOOK); assert len(s.StudentVue("a.example.org/dist", "u", "p", fetch).courses()) == 3 and asked == [f"https://a.example.org/dist/Service/{n}.asmx" for n in ("PXP2Communication", "PXPCommunication")]
    fetch, asked = only("PXP", '<RT_ERROR ERROR_MESSAGE="Invalid user id or password"/>')
    with pytest.raises(s.WrongLogin): s.StudentVue("a.example.org", "u", "p", fetch).courses()
    assert len(asked) == 1, "so a wrong password can't count twice against you"
    fetch, asked = only("nowhere", "")
    with pytest.raises(s.SchoolTrouble, match="not there"): s.StudentVue("a.example.org", "u", "p", fetch).courses()


def test_a_schoology_link_is_checked_when_you_paste_it():
    good = "https://app.schoology.com/calendar/feed/ical/1700000000/0123abcd/ical.ics"
    for typed in (good, good.replace("https", "webcal"), f"  <{good}> ", good.replace("https", "http")): assert s.tidy_link(typed) == good
    for typed in ("https://app.schoology.com/calendar", "https://myschool.schoology.com/home", "hello", "", "webcal://", "https://app.schoology.com/login?x=1"):
        with pytest.raises(s.SchoolTrouble, match="copy the link with “ical” in it"): s.tidy_link(typed)


def test_a_calendar_link_may_move_within_its_own_site_only():
    import urllib.request
    go = lambda handler, to: handler().redirect_request(urllib.request.Request("https://app.schoology.com/calendar/feed/ical/1"), None, 302, "", {}, to)
    assert go(s._SameSite, "https://myschool.schoology.com/calendar/feed/ical/1").full_url.startswith("https://myschool.")
    for handler, to in ((s._SameSite, "https://evil.com/x"), (s._SameSite, "http://app.schoology.com/x"), (s._SameSite, "https://schoology.com.evil.com/x"), (s._SameHost, "https://myschool.schoology.com/x")):
        with pytest.raises(s.SchoolTrouble): go(handler, to)
