"""Locked Frontier TDD suite for R-05: script arguments after the file are verbatim.

`shs run FILE --flag value` must bind `("--flag" "value")` to
`*command-line-args*` without needing a `--` separator, and the `--` form must
keep working. Everything after the script path belongs to the script, so a
script's own `--flag` can never be mistaken for an `shs` option.
"""
from __future__ import annotations

import io
from contextlib import redirect_stdout
from pathlib import Path

from shslisp.__main__ import _split_script_args, main


def _script(tmp_path: Path, name: str = "args_probe.scm") -> Path:
    script = tmp_path / name
    script.write_text("(display *command-line-args*)\n", encoding="utf-8")
    return script


def _run(argv: list[str]) -> str:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(argv)
    assert rc == 0
    return buf.getvalue().strip()


def test_run_flag_args_without_separator(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert _run(["run", str(script), "--only", "lockbox"]) == "(--only lockbox)"


def test_run_flag_args_with_separator_are_identical(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert _run(["run", str(script), "--", "--only", "lockbox"]) == "(--only lockbox)"


def test_run_without_args_binds_the_empty_list(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert _run(["run", str(script)]) == "()"


def test_gosh_style_script_arguments_pass_through(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert _run([str(script), "--workers", "6"]) == "(--workers 6)"


def test_script_flag_is_never_an_shs_option(tmp_path: Path) -> None:
    script = _script(tmp_path)
    # `--profile dsl` before `run` is shs's; the same spelling after the file is
    # the script's and must reach it untouched.
    assert _run(["--profile", "dsl", "run", str(script), "--profile", "x"]) == "(--profile x)"


def test_split_script_args_unit() -> None:
    assert _split_script_args(["run", "f.scm", "--", "a"]) == (["run", "f.scm"], ["a"])
    assert _split_script_args(["run", "f.scm", "--flag", "v"]) == (["run", "f.scm"], ["--flag", "v"])
    assert _split_script_args(["run", "f.scm"]) == (["run", "f.scm"], [])
    assert _split_script_args(["-e", "(+ 1 2)"]) == (["-e", "(+ 1 2)"], None)
    # an option value that happens to read `run` is not the command
    assert _split_script_args(["--plugin", "run", "-e", "(+ 1 2)"]) == (
        ["--plugin", "run", "-e", "(+ 1 2)"],
        None,
    )
