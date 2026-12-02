"""File and shell tool tests, run against a temporary workspace. No network."""

import pytest

from harness.tools import fs, shell
from harness.tools.registry import Registry

TOOLS = Registry.merge(fs.registry, shell.registry)


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    """Point the tools at an empty temp dir so tests never touch the real workspace/."""
    monkeypatch.setenv("HARNESS_WORKSPACE", str(tmp_path))
    return tmp_path


def run(name, **kwargs):
    return TOOLS.run(name, kwargs)


# --- 2.2 read-only tools ---

def test_list_dir_marks_folders(workspace):
    (workspace / "a.py").write_text("x")
    (workspace / "sub").mkdir()
    assert run("list_dir") == ("sub/\na.py", False)


def test_list_dir_empty(workspace):
    assert run("list_dir") == ("(empty directory)", False)


def test_read_file_numbers_lines_and_ranges(workspace):
    (workspace / "a.txt").write_text("one\ntwo\nthree\n")
    text, err = run("read_file", path="a.txt", start_line=2, end_line=3)
    assert not err and text == "    2\ttwo\n    3\tthree"


def test_read_file_missing_is_error():
    text, err = run("read_file", path="nope.txt")
    assert err and "list_dir" in text


def test_read_file_start_past_end(workspace):
    (workspace / "a.txt").write_text("one\n")
    assert run("read_file", path="a.txt", start_line=5)[1] is True


def test_grep_finds_matches_with_line_numbers(workspace):
    (workspace / "a.py").write_text("def f():\n    pass\n")
    assert run("grep", pattern=r"def \w+") == ("a.py:1: def f():", False)


def test_grep_no_match_and_bad_regex(workspace):
    (workspace / "a.py").write_text("x")
    assert run("grep", pattern="zzz") == ("No matches.", False)
    assert run("grep", pattern="(")[1] is True


def test_grep_caps_matches(workspace):
    (workspace / "a.txt").write_text("hit\n" * (fs.MAX_GREP_MATCHES + 5))
    text, _ = run("grep", pattern="hit")
    assert "stopped at" in text


@pytest.mark.parametrize("path", ["../outside", "/etc/passwd"])
def test_paths_outside_workspace_are_refused(path):
    text, err = run("read_file", path=path)
    assert err and "outside the workspace" in text


# --- 2.3 write tools ---

def test_write_file_creates_and_shows_diff(workspace):
    text, err = run("write_file", path="d/new.py", content="a = 1\n")
    assert not err and text.startswith("Created d/new.py") and "+a = 1" in text
    assert (workspace / "d" / "new.py").read_text() == "a = 1\n"


def test_edit_file_replaces_and_shows_diff(workspace):
    (workspace / "a.py").write_text("x = 1\ny = 2\n")
    text, err = run("edit_file", path="a.py", old_string="x = 1", new_string="x = 10")
    assert not err and "-x = 1" in text and "+x = 10" in text
    assert (workspace / "a.py").read_text() == "x = 10\ny = 2\n"


def test_edit_file_ambiguous_match_is_error_and_file_untouched(workspace):
    (workspace / "a.py").write_text("x = 1\nx = 1\n")
    text, err = run("edit_file", path="a.py", old_string="x = 1", new_string="x = 2")
    assert err and "matches 2 places" in text
    assert (workspace / "a.py").read_text() == "x = 1\nx = 1\n"


def test_edit_file_not_found_string_and_file(workspace):
    (workspace / "a.py").write_text("x")
    assert "not found" in run("edit_file", path="a.py", old_string="q", new_string="r")[0]
    assert run("edit_file", path="missing.py", old_string="q", new_string="r")[1] is True


# --- 2.4 shell tool ---

def test_bash_runs_in_workspace(workspace):
    (workspace / "marker.txt").write_text("x")
    text, err = run("bash", command="ls")
    assert not err and text.startswith("exit code: 0") and "marker.txt" in text


def test_bash_nonzero_exit_is_data_not_error():
    text, err = run("bash", command="echo oops >&2; exit 3")
    assert not err and "exit code: 3" in text and "oops" in text


def test_bash_timeout_is_error():
    text, err = run("bash", command="sleep 5", timeout=1)
    assert err and "killed after 1s" in text


def test_bash_output_is_capped():
    text, _ = run("bash", command=f"head -c {shell.MAX_OUTPUT_CHARS * 2} /dev/zero | tr '\\0' a")
    assert "truncated" in text and len(text) < shell.MAX_OUTPUT_CHARS + 200


# --- 2.5 errors as data ---

def test_validation_errors_tell_the_model_what_to_fix():
    assert "missing required parameter(s): path" in run("read_file")[0]
    text, err = run("read_file", path="a", bogus=1)
    assert err and "unknown parameter(s): bogus" in text and "Allowed:" in text
    text, err = run("read_file", path="a", start_line="3")
    assert err and "must be integer" in text


def test_bool_is_not_accepted_as_integer():
    assert run("read_file", path="a", start_line=True)[1] is True


def test_non_dict_input_is_error():
    assert TOOLS.run("list_dir", "oops")[1] is True  # type: ignore[arg-type]


def test_merge_rejects_duplicate_names():
    with pytest.raises(ValueError):
        Registry.merge(fs.registry, fs.registry)
