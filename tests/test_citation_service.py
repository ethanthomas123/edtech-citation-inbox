from src.citation_service import Citation, should_keep


def test_near_duplicate_is_not_added_to_the_research_note():
    citation = Citation("New result", "https://example.test/new", "same topic", [0.1, 0.2])
    assert should_keep(citation, [{"score": 0.95}]) is False
    assert should_keep(citation, [{"score": 0.81}]) is True
    assert should_keep(citation, []) is True
