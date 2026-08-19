import json

from app.leads import append_lead


def test_append_writes_one_jsonl_line_with_timestamp(tmp_path):
    path = tmp_path / "leads.jsonl"
    append_lead({"psid": "U1", "answers": {"health_concern": "migraines"}}, path=path)

    lines = path.read_text().strip().splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["psid"] == "U1"
    assert record["answers"] == {"health_concern": "migraines"}
    assert "logged_at" in record  # stamped automatically


def test_appends_multiple_records(tmp_path):
    path = tmp_path / "leads.jsonl"
    append_lead({"psid": "U1"}, path=path)
    append_lead({"psid": "U2"}, path=path)
    assert len(path.read_text().strip().splitlines()) == 2
