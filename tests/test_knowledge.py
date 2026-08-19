from app.knowledge import load_knowledge


def test_reads_file_contents(tmp_path):
    path = tmp_path / "k.md"
    path.write_text("Open Monday-Friday, 9am-5pm.")
    assert "9am-5pm" in load_knowledge(path)


def test_missing_file_returns_empty_string(tmp_path):
    assert load_knowledge(tmp_path / "nope.md") == ""
