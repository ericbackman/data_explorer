"""What leaves this repo: the public site mirror and the BigQuery files."""
import importlib.util
import pathlib
import sqlite3
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]


def load_script(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def site(tmp_path, monkeypatch):
    deploy = load_script(ROOT / "nba_site" / "deploy.py")
    src = tmp_path / "repo" / "nba_site"
    (src / "investigations" / "one").mkdir(parents=True)
    (src / "index.html").write_text("home")
    (src / "investigations" / "one" / "index.html").write_text("one")
    (src / "private-notes.txt").write_text("not for the public")
    (tmp_path / "repo" / ".gitignore").write_text("private-notes.txt\n")
    for cmd in (["init", "-q"], ["add", "-A"]):
        subprocess.run(["git", *cmd], cwd=tmp_path / "repo", check=True)
    monkeypatch.setattr(deploy, "HERE", str(src))
    dest = tmp_path / "mirror"
    (dest / ".github").mkdir(parents=True)
    (dest / "stale.html").write_text("old")
    return deploy, src, dest


def test_only_tracked_files_are_published(site):
    deploy, _, dest = site
    deploy.mirror_into(str(dest))
    files = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}
    assert files == {".gitignore", "index.html", "investigations/one/index.html"}
    assert (dest / ".github").is_dir()


def test_a_new_file_git_does_not_know_stops_the_deploy_before_anything_is_cleared(site):
    deploy, src, dest = site
    (src / "new.html").write_text("new")
    with pytest.raises(SystemExit, match="new.html"):
        deploy.mirror_into(str(dest))
    assert (dest / "stale.html").exists()


def test_an_export_that_stops_part_way_leaves_the_last_good_file(tmp_path, monkeypatch):
    pytest.importorskip("pyarrow")
    export = load_script(ROOT / "bigquery" / "export_to_parquet.py")
    monkeypatch.setattr(export, "BATCH_ROWS", 1)
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE games (game_id TEXT, game_date TEXT)")
    con.executemany("INSERT INTO games VALUES (?, ?)", [("1", "2026-01-01"), ("2", "2026-01-02")])
    run = lambda: export.export_table(con, "games", "SELECT * FROM games", tmp_path, {})  # noqa: E731
    assert run() == 2
    good = (tmp_path / "games.parquet").read_bytes()
    con.execute("UPDATE games SET game_date = 'not a date' WHERE game_id = '2'")
    with pytest.raises(Exception):
        run()
    assert (tmp_path / "games.parquet").read_bytes() == good
