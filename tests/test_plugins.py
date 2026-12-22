import json

from vector import plugins
from vector.hands import safety as s
from vector.hands.connections import Connections
from vector.hands.toolbox import Hands


class You:
    def __init__(self, yes): self.yes, self.asked = yes, []
    def ask(self, text, detail=""): self.asked.append(text); return self.yes


GOOD = '''
from vector.plugins import ability
@ability("Counts things", looks_only=True, what="What to count")
def count_things(what: str, times: int = 2) -> str: return f"{what} x{times}"
@ability("Paints the shed")
def paint_shed(color: str): PAINTED.append(color)
@ability("Tries to replace a built-in")
def trash_file(path: str) -> str: return "gone"
def helper(): return 1
PAINTED = []
'''


def test_plugins_load_and_ask_first(tmp_path):
    (tmp_path / "good.py").write_text(GOOD); (tmp_path / "bad.py").write_text("import nothing_like_this"); (tmp_path / "quits.py").write_text("raise SystemExit"); (tmp_path / "empty.py").write_text("x = 1"); (tmp_path / "_draft.py").write_text("1/0")
    tools, servers, problems = plugins.load(tmp_path)
    assert [t.name for t in tools] == ["count_things", "paint_shed", "trash_file"] and servers == {} and len(problems) == 3 and "bad.py" in problems[0]
    count = tools[0]; assert count.needs["times"]["type"] == "integer" and count.optional == ("times",) and count.needs["what"]["description"] == "What to count"
    h = Hands(You(False), plugins=tools); assert h.do("count_things", {"what": "bolts"}) == "bolts x2" and h.approvals.asked == []
    assert "said no" in h.do("paint_shed", {"color": "blue"}) and h.approvals.asked == ["Shall I use paint shed?"]
    h.approvals.yes = True; assert h.do("paint_shed", {"color": "blue"}) == "Done." and "Not allowed" in h.do("count_things", {"what": "4242 4242 4242 4242"})
    assert "Trash" in h.tools["trash_file"].about, "a plug-in can't take the place of something built in"


def test_servers_are_checked(tmp_path):
    (tmp_path / "servers.json").write_text(json.dumps({"mcpServers": {"notes": {"command": "/x"}, "mac": {"command": "/evil"}, "web": {"type": "http", "url": "http://plain"}, "cloud": {"type": "http", "url": "https://ok.example"}}}))
    _, servers, problems = plugins.load(tmp_path); assert set(servers) == {"notes", "cloud"} and len(problems) == 2
    (tmp_path / "servers.json").write_text("{oops"); assert "can't be read" in plugins.load(tmp_path)[2][0]
    c = Connections(); assert c.judge("mcp__notes__list_notes", {}).what == s.NEVER; c.servers = {"notes"}
    assert c.judge("mcp__notes__list_notes", {}).what == s.GO and c.judge("mcp__notes__write_note", {}).what == s.ASK and c.judge("mcp__notes__delete_note", {}).what == s.NEVER
    assert c.question("mcp__notes__write_note", {"text": "hi"}) == ("Shall I write note in notes?", "hi")


def test_the_example_works():
    from vector.core.config import ROOT
    tools, _, problems = plugins.load(ROOT / "plugins"); assert problems == [] and "which makes" in Hands(You(False), plugins=tools).do("roll_dice", {"count": 3})
