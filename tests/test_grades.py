"""Grades: the maths, GPA, StudentVUE pages, new-score alerts and missing-work reminders. Every name and number is made up."""
import xml.etree.ElementTree as ET
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from html import escape

import pytest

from tests.fake_host import FakeHost
from vector.hands import school
from vector.parts import grades
from vector.parts.grades import gpa, maths, pxp

WEIGHTS = (("Tests", 60), ("Labs", 40))


def assignment(id, name, kind, points, score="", notes="", date="12/1/2026"):
    return f'<Assignment GradebookID="{id}" Measure="{escape(name)}" Type="{kind}" Date="{date}" DueDate="{date}" Score="{score or points}" Points="{points}" Notes="{escape(notes)}"/>'


def course(title, raw, work=(), kinds=(), period=1, room="214", staff="Ms. Rivera"):
    summary = "".join(f'<AssignmentGradeCalc Type="{n}" Weight="{w}%" Points="{p}" PointsPossible="{o}"/>' for n, w, p, o in kinds)
    return (f'<Course Period="{period}" Title="{title} (X{period}00)" Room="{room}" Staff="{staff}"><Marks><Mark MarkName="QTR 2" CalculatedScoreString="" CalculatedScoreRaw="{raw}">'
            f'<GradeCalculationSummary>{summary}</GradeCalculationSummary><Assignments>{"".join(work)}</Assignments></Mark></Marks></Course>')


def book(*courses, period="2nd Quarter"):
    periods = '<ReportPeriod Index="0" GradePeriod="1st Quarter" StartDate="8/10/2026" EndDate="10/9/2026"/><ReportPeriod Index="1" GradePeriod="2nd Quarter" StartDate="10/12/2026" EndDate="12/18/2026"/>'
    return ET.fromstring(f'<Gradebook><ReportingPeriods>{periods}</ReportingPeriods><ReportingPeriod GradePeriod="{period}"/><Courses>{"".join(courses)}</Courses></Gradebook>')


def chem(raw="93.0", tests=("93", "100"), labs=("93", "100"), extra=()):
    work = [assignment(1, "Unit 1 Test", "Tests", "93 / 100"), assignment(2, "Titration Lab", "Labs", "93 / 100"), *extra]
    return course("AP CHEMISTRY", raw, work, [("Tests", 60, *tests), ("Labs", 40, *labs), ("TOTAL", 100, 0, 0)])


def klass(*courses):
    return pxp.gradebook(book(*courses))["classes"][0]


def host(tmp_path, **more):
    return FakeHost(tmp_path, "grades", **more)


# Reading the gradebook
def test_reads_scores_and_what_does_not_count():
    c = klass(chem(extra=[assignment(3, "Quiz", "Tests", "20.0000 Points Possible", "Not Graded"), assignment(4, "Old quiz", "Tests", "3 / 20", notes="(Excused)"),
                          assignment(5, "Lab notes", "Labs", "0 / 10", notes="Missing"), assignment(6, "Poster", "Labs", "5 / 10", notes="Missing the last part")]))
    assert c.name == "AP Chemistry" and c.teacher == "Ms. Rivera" and c.period == "1" and c.room == "214"
    work = {w.name: w for w in c.work}
    assert work["Unit 1 Test"].score == 93 and work["Unit 1 Test"].out_of == 100 and work["Unit 1 Test"].date == "2026-12-01"
    assert work["Quiz"].score is None and work["Quiz"].out_of == 20
    assert work["Old quiz"].dropped and not work["Quiz"].dropped
    assert work["Lab notes"].missing and not work["Poster"].missing
    assert [(k.name, k.weight) for k in c.kinds] == [("Tests", 60), ("Labs", 40)]


# The maths
def test_weighted_points_and_the_same_answer_as_school():
    c = klass(chem("88.2", tests=("170", "200"), labs=("93", "100")))
    assert maths.grade(c.kinds) == Fraction(882, 10)
    old = school.read_gradebook(book(chem("88.2", tests=("170", "200"), labs=("93", "100"))))[0]
    start, each = school.what_if(old, 50)
    line = maths.line(c.kinds, True, "Tests", 50)
    assert float(line[0]) == pytest.approx(start) and float(line[0] + line[1] * 50) == pytest.approx(start + each * 100)
    need = maths.need(c, 90, 100)
    assert need["percent"] == school.needed(school.what_if(old, 100), 90) == 94 and need["points"] == 94 and need["kind"] == "Tests"


def test_zero_weight_empty_and_extra_credit():
    c = klass(course("ART", "95", kinds=[("Projects", 100, 95, 100), ("Practice", 0, 0, 50), ("Finals", 0, 0, 0)]))
    assert maths.grade(c.kinds) == 95
    empty = klass(course("ART", "90", kinds=[("Projects", 50, 90, 100), ("Exams", 50, 0, 0)]))
    assert maths.grade(empty.kinds) == 90
    assert maths.need(empty, 92.5, 100, "Exams")["percent"] == 95
    over = klass(course("ART", "104", [assignment(1, "Bonus", "Work", "4 / 0")], [("Work", 100, 104, 100)]))
    assert maths.grade(over.kinds) == 104 and gpa.letter(maths.grade(over.kinds)) == "A"
    assert maths.grade(klass(course("ART", "", kinds=[])).kinds) is None


def test_what_if_changes_stack_and_leave_the_real_one_alone():
    c = klass(chem(extra=[assignment(3, "Quiz", "Tests", "100 Points Possible", "Not Graded"), assignment(4, "Dropped", "Tests", "1 / 100", notes="Dropped")]))
    changes = [{"op": "edit", "id": "3", "score": 73}]
    assert maths.changed(c, changes) == 87   # tests 166/200, labs 93
    changes += [{"op": "add", "id": "new1", "kind": "Labs", "score": 100, "out_of": 100}]
    assert maths.changed(c, changes) == Fraction(884, 10)
    changes += [{"op": "weight", "kind": "Labs", "weight": 60}, {"op": "delete", "id": "1"}]
    assert maths.changed(c, changes) == Fraction(8475, 100)   # tests 73/100 and labs 193/200, half each
    assert maths.changed(c, [{"op": "delete", "id": "4"}]) == 93
    assert maths.changed(c, changes[:1]) == 87 and maths.changed(c, []) == 93


@pytest.mark.parametrize("cut, at, below, points", [(92.5, "A", "A-", 4.0), (89.5, "A-", "B+", 3.7), (86.5, "B+", "B", 3.3), (82.5, "B", "B-", 3.0), (79.5, "B-", "C+", 2.7),
                                                    (76.5, "C+", "C", 2.3), (72.5, "C", "C-", 2.0), (69.5, "C-", "D+", 1.7), (66.5, "D+", "D", 1.3), (62.5, "D", "D-", 1.0), (59.5, "D-", "F", 0.7)])
def test_every_cutoff(cut, at, below, points):
    exactly, under = maths.exact(cut), maths.exact(cut) - Fraction(1, 10000)
    assert gpa.letter(exactly) == at and gpa.letter(under) == below
    assert float(gpa.points(exactly)) == points
    assert float(gpa.shown(exactly)) >= cut > float(gpa.shown(under))  # the number never looks like a better letter than it is


def test_points_that_land_exactly_on_a_cutoff():
    c = klass(course("MATH", "0", kinds=[("All", 100, "0.925", "1")]))
    assert gpa.letter(maths.grade(c.kinds)) == "A"
    third = klass(course("MATH", "0", kinds=[("A", 30, "92.5", "100"), ("B", 30, "92.5", "100"), ("C", 40, "92.5", "100")]))
    assert gpa.letter(maths.grade(third.kinds)) == "A"


# GPA
def test_levels_and_gpa():
    assert [gpa.level_of(n) for n in ("AP Chemistry", "Honors English 10", "Algebra 2 H", "Hon Biology", "PE", "Apparel Design", "Health")] == ["ap", "honors", "honors", "honors", "regular", "regular", "regular"]
    classes = [("AP Chemistry", 93), ("Honors English", 90), ("PE", 80), ("Study Hall", None)]
    assert gpa.gpa(classes, {}) == {"weighted": "3.97", "unweighted": "3.47", "counted": 3}
    assert gpa.gpa(classes, {"PE": {"count": False}, "Honors English": {"level": "regular"}}) == {"weighted": "4.35", "unweighted": "3.85", "counted": 2}
    assert gpa.gpa([("AP Chemistry", 40)], {})["weighted"] == "0.00"  # no bonus for an F
    assert gpa.gpa([], {}) is None


# The other StudentVUE pages
def test_periods_attendance_schedule_documents():
    read = pxp.gradebook(book(chem()))
    assert read["period"] == "2nd Quarter" and read["periods"][0] == {"index": 0, "name": "1st Quarter", "start": "2026-08-10", "end": "2026-10-09"}
    went = pxp.attendance(ET.fromstring('<Attendance><Absences><Absence AbsenceDate="10/2/2026" Reason="" Note=""><Periods><Period Number="3" Name="Excused" Course="PE"/></Periods></Absence></Absences>'
                                        '<TotalExcused><PeriodTotal Number="3" Total="2"/><PeriodTotal Number="4" Total="1"/></TotalExcused><TotalTardies><PeriodTotal Number="1" Total="1"/></TotalTardies></Attendance>'))
    assert went == {"days": [{"date": "2026-10-02", "reason": "", "marks": [{"period": "3", "course": "PE", "status": "Excused"}]}], "totals": {"excused": 3, "tardies": 1, "unexcused": 0, "activities": 0}}
    rows = pxp.schedule(ET.fromstring('<StudentClassSchedule><ClassLists><ClassListing Period="2" CourseTitle="HONORS ENGLISH (E2)" RoomName="12" Teacher="Mr. Okafor"/>'
                                      '<ClassListing Period="1" CourseTitle="AP CHEMISTRY (S1)" RoomName="214" Teacher="Ms. Rivera"/></ClassLists></StudentClassSchedule>'))
    assert rows == [{"period": "1", "course": "AP Chemistry", "room": "214", "teacher": "Ms. Rivera"}, {"period": "2", "course": "Honors English", "room": "12", "teacher": "Mr. Okafor"}]
    docs = pxp.documents(ET.fromstring('<StudentDocuments><StudentDocumentDatas><StudentDocumentData DocumentGU="g1" DocumentComment="Quarter 1 report card" DocumentDate="10/20/2026" DocumentType="Report Card" DocumentFileName="rc.pdf"/>'
                                       '</StudentDocumentDatas></StudentDocuments>'))
    assert docs == [{"id": "g1", "name": "Quarter 1 report card", "kind": "Report Card", "date": "2026-10-20"}]


def test_past_grading_periods_are_listed_and_filled_in(tmp_path):
    h = host(tmp_path)
    part = grades.part(h)
    part.took("Gradebook", book(chem()))
    assert part.other_periods() == [0] and part.data()["periods"][0]["classes"] is None
    part.took("Gradebook", book(chem("96.0"), period="1st Quarter"), period=0)
    first, now = part.data()["periods"]
    assert first["classes"] == [{"name": "AP Chemistry", "grade": 96.0}] and now["current"] and not h.said


# New scores
def test_the_first_read_is_never_news(tmp_path):
    h = host(tmp_path)
    part = grades.part(h)
    part.took("Gradebook", book(chem("80.0", tests=("80", "100"), labs=("80", "100"))))
    assert not h.said and not h.cards
    assert h.shown and h.shown[-1]["classes"][0]["name"] == "AP Chemistry"
    again = grades.part(h)  # after a restart it remembers
    again.took("Gradebook", book(chem("80.0", tests=("80", "100"), labs=("80", "100"))))
    assert not h.said


def test_new_and_changed_scores_are_said_once_and_popped(tmp_path):
    h = host(tmp_path)
    part = grades.part(h)
    part.took("Gradebook", book(chem()))
    more = [assignment(3, "Quiz 2", "Tests", "99 / 100")]
    part.took("Gradebook", book(chem("94.8", tests=("192", "200"), extra=more)))
    assert len(h.said) == 1 and "99 out of 100 on Quiz 2 in AP Chemistry" in h.said[0] and "up from 93.0" in h.said[0]
    card = h.cards[-1]
    assert card["title"] == "AP Chemistry" and card["value"] == "99/100" and card["label"] == "Quiz 2" and "93.0" in card["note"] and "94.8" in card["note"] and not card["warn"]
    part.took("Gradebook", book(chem("94.8", tests=("192", "200"), extra=more)))
    assert len(h.said) == 1
    part.took("Gradebook", book(chem("94.5", tests=("191", "200"), extra=[assignment(3, "Quiz 2", "Tests", "98 / 100")])))
    assert len(h.said) == 2 and "changed from 99 to 98" in h.said[1]


def test_bad_news_is_said_and_each_drop_is_warned_once(tmp_path):
    h = host(tmp_path)
    part = grades.part(h)
    part.took("Gradebook", book(chem()))
    part.took("Gradebook", book(chem("90.0", tests=("176", "200"), extra=[assignment(3, "Quiz 2", "Tests", "83 / 100")])))
    assert len(h.said) == 2
    assert "Quiz 2" in h.said[0] and "down from 93.0" in h.said[0] and h.cards[0]["warn"]
    warning = h.said[1]
    assert "under an A" in warning and "100 point test" in warning
    need = maths.need(klass(chem("90.0", tests=("176", "200"), extra=[assignment(3, "Quiz 2", "Tests", "83 / 100")])), 92.5, 100)
    assert str(need["percent"]) in warning or "perfect" in warning
    part.took("Gradebook", book(chem("90.1", tests=("176", "200"), extra=[assignment(3, "Quiz 2", "Tests", "83 / 100")])))
    assert len(h.said) == 2
    part.took("Gradebook", book(chem("88.0", tests=("176", "200"), extra=[assignment(3, "Quiz 2", "Tests", "83 / 100")])))
    assert len(h.said) == 3 and "under an A-" in h.said[2]
    part.took("Gradebook", book(chem("93.0")))
    part.took("Gradebook", book(chem("92.0")))
    assert sum("under an A" in s for s in h.said) == 3  # it climbed back, so a new drop is news


def test_works_from_the_classes_vector_already_has(tmp_path):
    old = school.read_gradebook(book(chem()))
    h = host(tmp_path, courses=old)
    part = grades.part(h)
    part.tick()
    assert not h.said and h.shown[-1]["classes"][0]["grade"] == 93.0
    h._courses = school.read_gradebook(book(chem("94.8", tests=("192", "200"), extra=[assignment(3, "Quiz 2", "Tests", "99 / 100")])))
    part.tick()
    assert len(h.said) == 1
    part.took("Gradebook", book(chem("94.8", tests=("192", "200"), extra=[assignment(3, "Quiz 2", "Tests", "99 / 100")])))
    assert len(h.said) == 1  # the same scores read the other way aren't new


# Missing work
def test_missing_work_twice_a_day_four_times_then_never_again(tmp_path):
    h = host(tmp_path, now=datetime(2026, 12, 22, 10, 0))
    part = grades.part(h)
    missing = book(chem(extra=[assignment(5, "Lab notes", "Labs", "10 Points Possible", "Not Graded", notes="Missing")]))
    part.took("Gradebook", missing)
    part.tick()
    assert not h.said  # school hours
    for day, hour, expected in [(22, 16, 1), (22, 17, 1), (22, 19, 2), (22, 21, 2), (22, 23, 2), (23, 16, 3), (23, 19, 4), (24, 16, 4), (24, 19, 4)]:
        h.clock = datetime(2026, 12, day, hour, 0)
        part.tick()
        assert len(h.said) == expected, (day, hour)
    assert "Lab notes" in h.said[0] and "AP Chemistry" in h.said[0]
    note = h.mind.get("Missing work")
    assert note and any("Lab notes" in f.text for f in note.facts)
    assert h.cards[0]["items"][0]["text"] == "Lab notes"


def test_a_change_starts_the_count_again_and_done_work_is_forgotten(tmp_path):
    h = host(tmp_path)
    part = grades.part(h)

    def state(points="10 Points Possible", notes="Missing", day=22, hour=16):
        part.took("Gradebook", book(chem(extra=[assignment(5, "Lab notes", "Labs", points, notes=notes)])))
        h.clock = datetime(2026, 12, day, hour, 0)
        part.tick()

    state(), state(hour=19), state(day=23)
    state("0 / 10", day=23, hour=19)
    assert part.missing["records"]["AP Chemistry|5"]["count"] == 1
    state("9 / 10", "", day=24)
    assert not part.missing["records"]
    assert not any("Lab notes" in f.text for f in (h.mind.get("Missing work").facts if h.mind.get("Missing work") else []))


# What Claude and your voice get
def test_tools(tmp_path):
    h = host(tmp_path)
    part = grades.part(h)
    part.took("Gradebook", book(chem("88.2", tests=("170", "200"), labs=("93", "100")), course("PE", "97", kinds=[("All", 100, 97, 100)], period=2)))
    tools = {t.name: t.run for t in part.tools()}
    assert set(tools) == {"grades_class", "grades_gpa", "grades_what_if"}
    seen = tools["grades_class"](class_name="chem")
    assert "88.2" in seen and "Tests" in seen and "Unit 1 Test" in seen and "60%" in seen
    assert "weighted" in tools["grades_gpa"]() and "unweighted" in tools["grades_gpa"]()
    assert "94" in tools["grades_what_if"](class_name="chemistry", goal=90)
    said = tools["grades_what_if"](class_name="chem", changes=[{"op": "add", "kind": "Tests", "score": 100, "out_of": 100}])
    assert "91.2" in said and "88.2" in said
    assert "can't tell" in tools["grades_class"](class_name="history")


def test_clear_commands_are_answered_at_once(tmp_path):
    h = host(tmp_path)
    part = grades.part(h)
    assert part.answer("what's my GPA") is None  # nothing connected yet
    part.took("Gradebook", book(chem("88.2", tests=("170", "200"), labs=("93", "100"))))
    part.took("Gradebook", ET.fromstring("<Oops/>"))  # not a gradebook, so the good one stays
    assert "4.30" in part.answer("What’s my GPA?")
    assert "92" in part.answer("what do I need on the next chem test for an A-")
    assert "107" in part.answer("what do I need on the next chem test for an A")
    assert part.answer("what do I need from the store") is None
    assert part.answer("what's the weather") is None


def test_screen_presses_are_saved(tmp_path):
    h = host(tmp_path)
    part = grades.part(h)
    part.took("Gradebook", book(chem(), course("PE", "97", kinds=[("All", 100, 97, 100)], period=2)))
    assert part.data()["gpa"]["weighted"] == "4.50"
    part.told("level", {"name": "AP Chemistry", "level": "regular"})
    part.told("count", {"name": "PE", "count": False})
    assert part.data()["gpa"] == {"weighted": "4.00", "unweighted": "4.00", "counted": 1}
    assert grades.part(h).data()["gpa"]["weighted"] == "4.00"
    assert h.shown[-1]["gpa"]["weighted"] == "4.00"


def test_the_screen_works_out_the_same_numbers(tmp_path):
    """Runs web/parts/grades.js in an invisible Chrome and checks its sums against Python's."""
    playwright = pytest.importorskip("playwright.sync_api")
    part = grades.part(host(tmp_path))
    part.took("Gradebook", book(chem("88.2", tests=("170", "200"), extra=[assignment(3, "Quiz", "Tests", "50 Points Possible", "Not Graded"), assignment(4, "Old", "Tests", "3 / 20", notes="Dropped")]),
                                course("HONORS ART", "92.4999", kinds=[("All", 0, "92.4999", "100")], period=2),
                                course("PE", "92.5", kinds=[("Skill", 100, "185", "200"), ("Extra", 0, "5", "0")], period=3)))
    data = part.data()
    changes = [{"op": "edit", "id": "3", "score": 41}, {"op": "add", "id": "new1", "kind": "Labs", "score": 88, "out_of": 90}, {"op": "weight", "kind": "Labs", "weight": 55}, {"op": "delete", "id": "1"}]
    goals = [92.5, 89.5, 79.5, 59.5]
    script = (Path(__file__).parents[1] / "vector/hud/web/parts/grades.js").read_text()
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=["--mute-audio"])
        page = browser.new_page()
        page.add_script_tag(content="const PARTS = {};\n" + script)
        got = page.evaluate("""([d, changes, goals]) => { const m = PARTS.grades.maths; return {
            gpa: m.gpa(d.classes), classes: d.classes.map(c => ({grade: m.grade(c.kinds), shown: m.shown(c.grade), letter: m.letter(c.grade),
                changed: [1, 2, 3, 4].map(n => m.changed(c, changes.slice(0, n))),
                need: goals.flatMap(g => [100, 37].map(w => m.need(c, g, w, '', changes.slice(0, 2))))}))}; }""", [data, changes, goals])
        browser.close()
    assert got["gpa"] == data["gpa"]
    for cls, mine in zip(part.classes(), got["classes"]):
        real = maths.exact(cls.grade)
        assert mine["grade"] == pytest.approx(float(maths.grade(cls.kinds)))
        assert (mine["shown"], mine["letter"]) == (gpa.shown(real), gpa.letter(real))
        assert mine["changed"] == pytest.approx([float(maths.changed(cls, changes[:n])) for n in (1, 2, 3, 4)])
        assert mine["need"] == [maths.need(cls, g, w, "", changes[:2]) for g in goals for w in (100, 37)]
