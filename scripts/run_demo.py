import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.citation_service import ResearchNote, collect_citations, from_environment


def main() -> None:
    note = ResearchNote(
        course="Learning analytics",
        deadline="2026-11-15",
        educator="Mina Chen",
        question="How do online course deadlines affect learner completion and educator reporting?",
    )
    print(json.dumps(collect_citations(note, from_environment()), indent=2))


if __name__ == "__main__":
    main()
