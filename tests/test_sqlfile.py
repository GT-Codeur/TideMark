import pytest

from tidemark_core.sqlfile import statements


def test_microbatch_file_has_ten_statements_in_order():
    sqls = statements("sql/microbatch/microbatch.sql", {"DATABASE": "tidemark", "BUCKET": "b"})
    kinds = [" ".join(s.split()[:3]) for s in sqls]
    assert kinds == [
        "MERGE INTO tidemark.erased_customers",
        "DELETE FROM tidemark.feedback_events",
        "DELETE FROM tidemark.late_events",
        "MERGE INTO tidemark.feedback_events",
        "MERGE INTO tidemark.late_events",
        "MERGE INTO tidemark.feedback_events",
        "MERGE INTO tidemark.late_events",
        "DELETE FROM tidemark.scores",
        "MERGE INTO tidemark.scores",
        "MERGE INTO tidemark.scores",
    ]
    assert all("${" not in s for s in sqls)


def test_missing_variable_is_reported():
    with pytest.raises(ValueError, match="SNAPSHOT"):
        statements("sql/proofs/02_edit_time_travel.sql", {"DATABASE": "tidemark", "EVENT_ID": "e1"})


@pytest.mark.parametrize("path, n", [("sql/ddl/03_iceberg_tables.sql", 7), ("sql/maintenance/maintenance.sql", 8)])
def test_other_files_parse(path, n):
    assert len(statements(path, {"DATABASE": "tidemark", "BUCKET": "b"})) == n
