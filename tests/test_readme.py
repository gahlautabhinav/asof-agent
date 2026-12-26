"""README.md must be exactly what the committed results produce."""
import make_readme
from conftest import ROOT


def test_readme_matches_the_committed_results():
    assert (ROOT / "README.md").read_text(encoding="utf-8") == make_readme.build()


def test_a_changed_result_changes_the_readme(monkeypatch):
    real = make_readme.read

    def changed(path):
        data = real(path)
        if path == "diagnostic/report.json":
            data["b"]["followed"] = 999
        return data
    monkeypatch.setattr(make_readme, "read", changed)
    assert "999 of 160" in make_readme.build()


def test_percentages_are_rounded_once():
    assert [make_readme.pct({"followed": a, "lines": b}) for a, b in ((735, 1224), (114, 160), (1, 1), (0, 5))] == [
        "60.0%", "71.3%", "100.0%", "0.0%"]
