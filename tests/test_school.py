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
    assert [c.name for c in courses] == ["Chemistry", "US History", "PE"] and asked[0][0] == "https://studentvue.example.org/Service/PXPCommunication.asmx" and b"p&lt;w&amp;d" in asked[0][1]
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
    assert s.tidy_address(" http://StudentVUE.example.org/x ") == "https://studentvue.example.org"
    for bad in ("", "not an address", "localhost", "10.0.0.1", "javascript:alert(1)"):
        with pytest.raises(s.SchoolTrouble): s.tidy_address(bad)
    with pytest.raises(s.SchoolTrouble, match="isn't secure"): s._fetch("http://example.org")


def test_due_dates_and_the_screen():
    courses = s.StudentVue("a.example.org", "u", "p", server(BOOK)[0]).courses(); cal = s.fetch_calendar("webcal://x.example.org/feed", TODAY, lambda url: ICS if url.startswith("https://") else "")
    assert [(w.name, w.due.day) for w in cal][0] == ("Lab report", 22) and cal[1].name == "Reading quiz, ch 4" and len(cal) == 2
    v = s.for_screen(courses, cal, TODAY); assert v["gpa"] == "3.50" and [c["name"] for c in v["classes"]] == ["Chemistry", "US History"] and v["classes"][0]["last"] == "Quiz 9, 17 of 20"
    assert [d["what"] for d in v["due"]] == ["Lab report", "Reading quiz, ch 4"], "the lab report is only listed once" 
    assert v["due"][0]["when"] == "Tomorrow" and v["due"][0]["soon"] and v["test"]["name"] == "Chemistry" and "1.6" not in str(v["noticed"])
    words = s.in_words(courses, cal, TODAY); assert "Chemistry: 88.4% B+ (recent:" in words and "93 for 90%" in words and "Due: Lab report tomorrow" in words
    with pytest.raises(s.SchoolTrouble, match="isn't a calendar"): s.fetch_calendar("https://x.example.org", TODAY, lambda url: "<html>")


def test_it_can_only_read(): assert not [n for n in dir(s) if any(w in n.lower() for w in ("submit", "upload", "post", "hand_in"))]
