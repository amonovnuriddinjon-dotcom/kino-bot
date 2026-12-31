import pytest

from scripts.backup_restore_drill import _connection, run_restore_drill


def test_restore_connection_keeps_password_out_of_arguments():
    args, env, database = _connection(
        "postgresql://restore-user:p%40ss@db.example.com:5433/kino_restore_test?sslmode=require"
    )
    assert database == "kino_restore_test"
    assert "p@ss" not in " ".join(args)
    assert env["PGPASSWORD"] == "p@ss"
    assert env["PGSSLMODE"] == "require"


def test_restore_drill_refuses_non_isolated_target_before_running():
    with pytest.raises(ValueError, match="kino_restore_"):
        run_restore_drill(
            "postgresql://user:secret@db.example.com/kino",
            "postgresql://user:secret@db.example.com/kino",
            "phase10_restore_probe",
            "verified",
        )


def test_restore_drill_refuses_same_database():
    with pytest.raises(ValueError, match="bir xil"):
        run_restore_drill(
            "postgresql://user:secret@db.example.com/kino_restore_test",
            "postgresql://user:secret@db.example.com/kino_restore_test",
            "phase10_restore_probe",
            "verified",
        )


def test_restore_drill_validates_marker_characters():
    with pytest.raises(ValueError, match="Tekshiruv belgisi"):
        run_restore_drill(
            "postgresql://user:secret@db.example.com/kino",
            "postgresql://user:secret@db.example.com/kino_restore_test",
            "phase10_restore_probe",
            "value'; DROP TABLE users; --",
        )
