"""A refresh that goes wrong leaves the previous Lahman tables in place. No network."""
import csv
import sqlite3

import pytest

from mlb import build

GOOD = {
    "People.csv": [{"playerID": "a01", "birthYear": "1980"}],
    "Batting.csv": [{"playerID": "a01", "yearID": "2001", "stint": "1", "G": "10"}],
    "Pitching.csv": [{"playerID": "a01", "yearID": "2001", "stint": "1", "G": "2"}],
    "AwardsPlayers.csv": [{"playerID": "a01", "awardID": "MVP", "yearID": "2001"}],
    "HallOfFame.csv": [{"playerID": "a01", "yearid": "2010"}],
}
TABLES = ("people", "batting", "pitching", "awards_players", "hall_of_fame")


def load(conn, tmp_path, monkeypatch, files):
    paths = {}
    for name, rows in files.items():
        paths[name] = tmp_path / name
        with open(paths[name], "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=GOOD[name][0].keys())
            writer.writeheader()
            writer.writerows(rows)
    monkeypatch.setattr(build.chadwick, "fetch_lahman_csvs", lambda session, raw_dir: paths)
    return build.load_chadwick_tables(conn, session=None)


@pytest.mark.parametrize("name, rows", [
    ("Batting.csv", [{"playerID": "a01", "yearID": "2001", "stint": "1", "G": "ten"}]),
    ("HallOfFame.csv", []),
])
def test_a_bad_refresh_keeps_the_previous_tables(tmp_path, monkeypatch, name, rows):
    db = tmp_path / "mlb.db"
    conn = sqlite3.connect(db)
    build.init_schema(conn)
    load(conn, tmp_path, monkeypatch, GOOD)
    with pytest.raises(ValueError):
        load(conn, tmp_path, monkeypatch, {**GOOD, name: rows})
    conn.close()
    conn = sqlite3.connect(db)
    assert [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES] == [1] * 5
