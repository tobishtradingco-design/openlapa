"""Offline tests: a fake LLM, no network."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lapa import memory, prompts, skills as skills_mod
from lapa.agent import Agent
from lapa.config import Config
from lapa.llm import LLMResponse, ToolCall
from lapa.sessions import SessionStore
from lapa.tools import all_tools, get_tool
from lapa.tools.base import ToolContext, ToolError


class FakeLLM:
    """Plays back a scripted list of responses."""

    def __init__(self, script: list[LLMResponse]):
        self.script = list(script)
        self.calls: list[list[dict]] = []

    def complete(self, messages, tools=None, tool_choice="auto"):
        self.calls.append(messages)
        if not self.script:
            return LLMResponse(text="done")
        return self.script.pop(0)

    def close(self):
        pass


@pytest.fixture()
def cfg(tmp_path: Path) -> Config:
    return Config(
        api_key="test",
        workspace=tmp_path / "ws",
        skills_dir=tmp_path / "skills",
        model="fake",
    ).prepare()


def make_agent(cfg: Config, script: list[LLMResponse]) -> Agent:
    return Agent(cfg, llm=FakeLLM(script))


# --- workspace -------------------------------------------------------------


def test_workspace_scaffolds_core_files(cfg: Config):
    for name in ("SOUL.md", "IDENTITY.md", "USER.md", "AGENTS.md", "MEMORY.md"):
        assert (cfg.workspace / name).is_file()
    assert (cfg.workspace / "memory").is_dir()
    assert (cfg.workspace / "sessions").is_dir()


def test_system_prompt_includes_memory_and_skills(cfg: Config):
    memory.append_daily(cfg.workspace, "the user hates tables")
    (cfg.skills_dir / "demo").mkdir(parents=True)
    (cfg.skills_dir / "demo" / "SKILL.md").write_text(
        "---\nname: demo\ndescription: A demo skill\n---\nDo the demo.\n", encoding="utf-8"
    )
    agent = make_agent(cfg, [])
    prompt = agent.system_prompt()
    assert "the user hates tables" in prompt
    assert "demo: A demo skill" in prompt
    assert "Workspace:" in prompt


def test_identity_name_pulled_from_file(cfg: Config):
    (cfg.workspace / "IDENTITY.md").write_text(
        "- **Name:** Коржик\n- **Emoji:** 🦔\n", encoding="utf-8"
    )
    prompt = prompts.build(cfg.workspace, [])
    assert "Коржик" in prompt


# --- memory ----------------------------------------------------------------


def test_append_and_read_daily(cfg: Config):
    memory.append_daily(cfg.workspace, "first note")
    memory.append_daily(cfg.workspace, "second note")
    recent = memory.recent_daily(cfg.workspace)
    assert len(recent) == 1
    assert "first note" in recent[0][1]
    assert "second note" in recent[0][1]


def test_replace_section_preserves_other_sections(cfg: Config):
    memory.append_longterm(cfg.workspace, "loose fact")
    memory.replace_section(cfg.workspace, "People", "Маша — сестра")
    memory.replace_section(cfg.workspace, "People", "Маша — сестра, живёт в Казани")
    text = (cfg.workspace / "MEMORY.md").read_text(encoding="utf-8")
    assert "loose fact" in text
    assert "Казани" in text
    assert text.count("## People") == 1


# --- skills ----------------------------------------------------------------


def test_skill_frontmatter_parsed(cfg: Config):
    folder = cfg.skills_dir / "weather"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(
        "---\nname: weather\ndescription: Weather, short forecasts.\n---\n\n# Weather\n",
        encoding="utf-8",
    )
    found = skills_mod.discover(cfg.skills_dir)
    assert len(found) == 1
    assert found[0].name == "weather"
    assert found[0].description.startswith("Weather")
    assert "# Weather" in found[0].body


# --- tools -----------------------------------------------------------------


def test_file_tools_are_jailed(cfg: Config):
    ctx = ToolContext(workspace=cfg.workspace)
    with pytest.raises(ToolError):
        get_tool("read_file").handler({"path": "/etc/passwd"}, ctx)


def test_write_then_edit(cfg: Config):
    ctx = ToolContext(workspace=cfg.workspace)
    get_tool("write_file").handler({"path": "notes/a.txt", "content": "hello world"}, ctx)
    get_tool("edit_file").handler({"path": "notes/a.txt", "old": "world", "new": "there"}, ctx)
    assert (cfg.workspace / "notes" / "a.txt").read_text() == "hello there"


def test_edit_requires_unique_match(cfg: Config):
    ctx = ToolContext(workspace=cfg.workspace)
    get_tool("write_file").handler({"path": "x.txt", "content": "aa aa"}, ctx)
    with pytest.raises(ToolError):
        get_tool("edit_file").handler({"path": "x.txt", "old": "aa", "new": "bb"}, ctx)


def test_shell_refuses_destructive_pattern(cfg: Config):
    ctx = ToolContext(workspace=cfg.workspace)
    with pytest.raises(ToolError):
        get_tool("shell").handler({"command": "rm -rf /"}, ctx)


def test_shell_runs_and_confirms(cfg: Config):
    asked: list[str] = []

    def confirm(command: str) -> bool:
        asked.append(command)
        return False

    ctx = ToolContext(workspace=cfg.workspace, confirm=confirm)
    out = get_tool("shell").handler({"command": "echo hi"}, ctx)
    assert "hi" in out and "exit 0" in out
    assert asked == []
    with pytest.raises(ToolError):
        get_tool("shell").handler({"command": "rm notes.txt"}, ctx)
    assert asked == ["rm notes.txt"]


def test_skill_read_tool(cfg: Config):
    folder = cfg.skills_dir / "x"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: x\n---\nBody here\n", encoding="utf-8")
    agent = make_agent(cfg, [])
    ctx = ToolContext(workspace=cfg.workspace, skills=agent.skills)
    out = get_tool("skill_read").handler({"name": "x"}, ctx)
    assert "Body here" in out


def test_shell_cwd_runs_in_skill_dir(cfg: Config):
    folder = cfg.skills_dir / "demo" / "scripts"
    folder.mkdir(parents=True)
    (cfg.skills_dir / "demo" / "SKILL.md").write_text(
        "---\nname: demo\ndescription: demo\n---\nRun a script.\n", encoding="utf-8"
    )
    (folder / "hello.py").write_text("print('from-skill')\n", encoding="utf-8")
    agent = make_agent(cfg, [])
    ctx = ToolContext(workspace=cfg.workspace, skills=agent.skills)
    out = get_tool("shell").handler(
        {"command": "python3 scripts/hello.py", "cwd": str(cfg.skills_dir / "demo")}, ctx
    )
    assert "from-skill" in out


def test_shell_cwd_outside_jail_refused(cfg: Config):
    agent = make_agent(cfg, [])
    ctx = ToolContext(workspace=cfg.workspace, skills=agent.skills)
    with pytest.raises(ToolError):
        get_tool("shell").handler({"command": "ls", "cwd": "/etc"}, ctx)


def test_all_tools_have_schema():
    schemas = [t.schema() for t in all_tools()]
    assert len(schemas) >= 10
    for schema in schemas:
        assert schema["type"] == "function"
        assert schema["function"]["name"]
        assert schema["function"]["parameters"]["type"] == "object"


# --- agent loop ------------------------------------------------------------


def test_agent_plain_answer(cfg: Config):
    agent = make_agent(cfg, [LLMResponse(text="Привет!")])
    turn = agent.run("s1", "привет")
    assert turn.text == "Привет!"
    assert turn.steps == []


def test_agent_calls_tool_then_answers(cfg: Config):
    call = ToolCall(id="c1", name="write_file", arguments={"path": "a.txt", "content": "x"})
    agent = make_agent(
        cfg,
        [
            LLMResponse(text="", tool_calls=[call]),
            LLMResponse(text="Записал."),
        ],
    )
    turn = agent.run("s1", "создай a.txt")
    assert (cfg.workspace / "a.txt").read_text() == "x"
    assert turn.text == "Записал."
    assert turn.steps[0].name == "write_file"
    assert not turn.steps[0].error


def test_agent_reports_tool_error_to_model(cfg: Config):
    call = ToolCall(id="c1", name="read_file", arguments={"path": "/etc/passwd"})
    agent = make_agent(
        cfg,
        [LLMResponse(tool_calls=[call]), LLMResponse(text="Не могу, доступ закрыт.")],
    )
    turn = agent.run("s1", "прочитай /etc/passwd")
    assert turn.steps[0].error is True
    assert "outside the workspace" in turn.steps[0].result
    assert turn.text.startswith("Не могу")


def test_agent_stops_at_max_steps(cfg: Config):
    cfg.max_steps = 3
    call = ToolCall(id="c", name="now", arguments={})
    agent = make_agent(cfg, [LLMResponse(tool_calls=[call]) for _ in range(5)])
    turn = agent.run("s1", "loop")
    assert turn.stopped is True
    assert len(turn.steps) == 3


def test_session_persists(cfg: Config):
    agent = make_agent(cfg, [LLMResponse(text="one")])
    agent.run("s1", "hello")
    store = SessionStore(cfg.workspace)
    session = store.load("s1")
    assert session.messages[0] == {"role": "user", "content": "hello"}
    assert session.messages[-1]["content"] == "one"


def test_web_endpoint_smoke(cfg: Config):
    from fastapi.testclient import TestClient

    from lapa.channels.web import build_app

    agent = make_agent(cfg, [LLMResponse(text="hi from web")])
    client = TestClient(build_app(agent))
    assert client.get("/healthz").json()["ok"] is True
    assert "openlapa" in client.get("/").text
    resp = client.post("/api/chat", json={"message": "hi", "session": "w1"})
    assert resp.json()["text"] == "hi from web"


# --- multi-root skills -----------------------------------------------------


def test_extra_skills_root_is_discovered(tmp_path: Path):
    mine = tmp_path / "mine"
    platform = tmp_path / "platform"
    for root, name in ((mine, "a"), (platform, "b")):
        folder = root / name
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: {name} skill\n---\nbody\n", encoding="utf-8"
        )
    found = skills_mod.discover([mine, platform])
    assert sorted(s.name for s in found) == ["a", "b"]


def test_later_skill_root_wins_on_name_clash(tmp_path: Path):
    mine = tmp_path / "mine"
    platform = tmp_path / "platform"
    for root in (mine, platform):
        folder = root / "dup"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(
            f"---\nname: dup\ndescription: from {root.name}\n---\nbody\n", encoding="utf-8"
        )
    found = skills_mod.discover([mine, platform])
    assert len(found) == 1
    assert found[0].description == "from platform"


def test_catalog_truncates_long_descriptions(tmp_path: Path):
    folder = tmp_path / "long"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(
        "---\nname: long\ndescription: " + "word " * 100 + "\n---\nbody\n", encoding="utf-8"
    )
    found = skills_mod.discover(tmp_path)
    line = skills_mod.catalog(found, max_desc=40)
    assert len(line) < 70
    assert line.endswith("…")


# --- branding --------------------------------------------------------------


def test_brand_defaults_render(cfg: Config):
    from fastapi.testclient import TestClient
    from lapa.channels.web import build_app

    agent = make_agent(cfg, [])
    html = TestClient(build_app(agent)).get("/").text
    assert "openlapa" in html
    assert "brand-256.png" in html


def test_brand_is_configurable(cfg: Config):
    from fastapi.testclient import TestClient
    from lapa.channels.web import build_app

    cfg.brand_name = "b33ko"
    cfg.brand_tagline = "busy as a bee"
    cfg.brand_accent = "#eeb923"
    agent = make_agent(cfg, [])
    html = TestClient(build_app(agent)).get("/").text
    assert "b33ko" in html
    assert "busy as a bee" in html
    assert "#eeb923" in html
    assert "b33" in html and "<span>ko</span>" in html


def test_healthz_reports_brand(cfg: Config):
    from fastapi.testclient import TestClient
    from lapa.channels.web import build_app

    cfg.brand_name = "b33ko"
    agent = make_agent(cfg, [])
    assert TestClient(build_app(agent)).get("/healthz").json()["brand"] == "b33ko"


def test_static_assets_are_served(cfg: Config):
    from fastapi.testclient import TestClient
    from lapa.channels.web import build_app

    agent = make_agent(cfg, [])
    client = TestClient(build_app(agent))
    for name in ("brand-256.png", "favicon-32.png", "icon-512.png"):
        assert client.get(f"/static/{name}").status_code == 200


def test_brand_names_the_assistant_when_identity_is_blank(cfg: Config):
    (cfg.workspace / "IDENTITY.md").write_text("# IDENTITY.md\n", encoding="utf-8")
    cfg.brand_name = "b33ko"
    cfg.brand_tagline = "busy as a bee"
    agent = make_agent(cfg, [])
    prompt = agent.system_prompt()
    assert "b33ko" in prompt
    assert "busy as a bee" in prompt


def test_identity_file_beats_brand(cfg: Config):
    (cfg.workspace / "IDENTITY.md").write_text(
        "- **Name:** Коржик\n- **Emoji:** 🦔\n", encoding="utf-8"
    )
    cfg.brand_name = "b33ko"
    agent = make_agent(cfg, [])
    prompt = agent.system_prompt()
    assert "Коржик" in prompt
    assert "You are b33ko" not in prompt


# --- learning: writing skills and studying repos ---------------------------


def test_skill_write_creates_a_discoverable_skill(cfg: Config):
    from lapa import skillwriter

    root = skillwriter.user_skills_dir(cfg.workspace)
    written = skillwriter.write_skill(
        root,
        "Repo Study",
        "Study a codebase and extract its ideas.",
        "# Repo study\n\nRead `repo_map` first.",
        scripts={"scripts/x.py": "print('hi')"},
    )
    assert written.name == "repo-study"
    doc = (written.path / "SKILL.md").read_text()
    assert "name: repo-study" in doc
    assert doc.startswith("---")
    assert (written.path / "scripts" / "x.py").exists()
    found = skills_mod.discover(root)
    assert [s.name for s in found] == ["repo-study"]
    assert "Study a codebase" in found[0].description


def test_skill_write_refuses_overwrite_without_flag(cfg: Config):
    from lapa import skillwriter

    root = skillwriter.user_skills_dir(cfg.workspace)
    skillwriter.write_skill(root, "dup", "first", "body")
    with pytest.raises(skillwriter.SkillWriteError):
        skillwriter.write_skill(root, "dup", "second", "body")
    written = skillwriter.write_skill(root, "dup", "second", "body", overwrite=True)
    assert written.created is False
    assert "second" in (written.path / "SKILL.md").read_text()


def test_skill_write_needs_a_description(cfg: Config):
    from lapa import skillwriter

    with pytest.raises(skillwriter.SkillWriteError):
        skillwriter.write_skill(skillwriter.user_skills_dir(cfg.workspace), "x", "  ", "b")


def test_skill_write_rejects_bad_names_and_escaping_scripts(cfg: Config):
    from lapa import skillwriter

    root = skillwriter.user_skills_dir(cfg.workspace)
    with pytest.raises(skillwriter.SkillWriteError):
        skillwriter.write_skill(root, "  ", "d", "b")
    with pytest.raises(skillwriter.SkillWriteError):
        skillwriter.write_skill(root, "ok", "d", "b", scripts={"../evil.py": "x"})


def test_user_skills_win_over_shared_root(cfg: Config):
    shared = cfg.skills_dir / "dup"
    shared.mkdir(parents=True)
    (shared / "SKILL.md").write_text("---\nname: dup\ndescription: shared\n---\nx\n")
    cfg.user_skills = str(cfg.workspace / "skills")
    agent = make_agent(cfg, [])
    from lapa import skillwriter

    skillwriter.write_skill(agent.user_skills, "dup", "mine", "y")
    agent.refresh_skills()
    dup = [s for s in agent.skills if s.name == "dup"]
    assert len(dup) == 1
    assert dup[0].description == "mine"


def test_skill_tools_roundtrip(cfg: Config):
    agent = make_agent(cfg, [])
    ctx = ToolContext(
        workspace=cfg.workspace, skills=agent.skills, user_skills_dir=str(agent.user_skills)
    )
    out = get_tool("skill_write").handler(
        {"name": "made", "description": "made by the agent", "body": "do it"}, ctx
    )
    assert "created skill" in out
    assert "made" in get_tool("skill_mine").handler({}, ctx)
    assert "trash" in get_tool("skill_remove").handler({"name": "made"}, ctx)


def test_repo_map_reports_structure(cfg: Config):
    repo = cfg.workspace / "repos" / "demo"
    (repo / "src").mkdir(parents=True)
    (repo / "README.md").write_text("# demo\n")
    (repo / "pyproject.toml").write_text("[project]\n")
    (repo / "src" / "main.py").write_text("print(1)\n" * 100)
    ctx = ToolContext(workspace=cfg.workspace)
    out = get_tool("repo_map").handler({"path": "repos/demo"}, ctx)
    assert "repo: demo" in out
    assert ".py:1" in out or ".py:1" in out.replace(" ", "")
    assert "has: README.md" in out
    assert "src/main.py" in out


def test_repo_clone_rejects_bad_input(cfg: Config):
    ctx = ToolContext(workspace=cfg.workspace)
    with pytest.raises(ToolError):
        get_tool("repo_clone").handler({"url": "not a url at all"}, ctx)


# --- read roots (cloned repos) ---------------------------------------------


def test_read_roots_are_readable_but_not_writable(cfg: Config, tmp_path: Path):
    outside = tmp_path / "reference"
    outside.mkdir()
    (outside / "README.md").write_text("# reference\n")
    ctx = ToolContext(workspace=cfg.workspace, read_roots=[str(outside)])

    # reading is fine
    out = get_tool("read_file").handler({"path": str(outside / "README.md")}, ctx)
    assert "reference" in out

    # writing is not
    with pytest.raises(ToolError):
        get_tool("write_file").handler(
            {"path": str(outside / "hacked.md"), "content": "no"}, ctx
        )


def test_without_read_roots_outside_paths_stay_blocked(cfg: Config, tmp_path: Path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "a.txt").write_text("x")
    ctx = ToolContext(workspace=cfg.workspace)
    with pytest.raises(ToolError):
        get_tool("read_file").handler({"path": str(outside / "a.txt")}, ctx)


def test_agent_skill_tools_share_one_root(cfg: Config):
    cfg.user_skills = str(cfg.workspace / "myskills")
    agent = make_agent(cfg, [])
    ctx = ToolContext(
        workspace=cfg.workspace, skills=agent.skills, user_skills_dir=str(agent.user_skills)
    )
    get_tool("skill_write").handler(
        {"name": "born", "description": "agent born skill", "body": "steps"}, ctx
    )
    # visible to skill_mine and, after refresh, to the agent itself
    assert "born" in get_tool("skill_mine").handler({}, ctx)
    agent.refresh_skills()
    assert "born" in [s.name for s in agent.skills]
    # and it lives in the configured root, not the workspace default
    assert (cfg.workspace / "myskills" / "born" / "SKILL.md").is_file()


def test_written_skill_is_readable_in_the_same_turn(cfg: Config):
    agent = make_agent(cfg, [])
    ctx = ToolContext(
        workspace=cfg.workspace, skills=agent.skills, user_skills_dir=str(agent.user_skills)
    )
    get_tool("skill_write").handler(
        {"name": "fresh", "description": "just written", "body": "# Fresh\nDo the thing."}, ctx
    )
    # no refresh in between — the tool updated the live list
    out = get_tool("skill_read").handler({"name": "fresh"}, ctx)
    assert "Do the thing." in out


def test_removed_skill_disappears_from_the_live_list(cfg: Config):
    agent = make_agent(cfg, [])
    ctx = ToolContext(
        workspace=cfg.workspace, skills=agent.skills, user_skills_dir=str(agent.user_skills)
    )
    get_tool("skill_write").handler({"name": "gone", "description": "d", "body": "b"}, ctx)
    get_tool("skill_remove").handler({"name": "gone"}, ctx)
    with pytest.raises(ToolError):
        get_tool("skill_read").handler({"name": "gone"}, ctx)
