"""Read one paired ticket using the course's saved answer runs and current corpus snapshot."""
import argparse

from evals.dataset import contains_evidence, load_all_conversations, load_all_golden
from kitebox.corpus import load_corpus
from lessons.l03_evals.report import answer_pair
from lessons.l04_chunking.strategies import chosen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ticket", help="a saved question ID, e.g. ret-02")
    parser.add_argument("--grades", action="store_true", help="reveal the saved grades after making your own judgment")
    args = parser.parse_args()
    baseline, candidate = answer_pair()
    if args.ticket not in baseline:
        parser.error(f"Unknown saved ticket: {args.ticket}")

    questions = load_all_golden() + [c.as_question() for c in load_all_conversations()]
    question = next(q for q in questions if q.id == args.ticket)
    print(f"{question.id} | {question.q}\nReference: {question.a}")
    print("\nRequired evidence:")
    for evidence in question.ev:
        print(f"  {evidence.doc}: {evidence.quote}")
    if not question.ev:
        print("  No supporting passage in the reference.")

    chunks = {chunk.id: chunk for doc in load_corpus() for chunk in chosen(doc)}
    print("\nPassages in saved rank order (text reconstructed from the course corpus):")
    for rank, chunk_id in enumerate(baseline[question.id]["chunks"], 1):
        chunk = chunks[chunk_id]
        matches = [str(n) for n, ev in enumerate(question.ev, 1)
                   if chunk.doc_id == ev.doc and contains_evidence(chunk.context, ev)]
        print(f"\n{rank}. {chunk_id} | exact reference fragments: {', '.join(matches) or 'none'}")
        print(chunk.context)

    for name, row in (("Original", baseline[question.id]), ("Revised", candidate[question.id])):
        print(f"\n{name} reply: {row['text']}")
        if name == "Revised":
            print(f"Accepted citation IDs: {row['citations']}")
            print(f"Rejected citation IDs: {row['invented_citations']}")
        if args.grades:
            print(f"Saved grade: {row['verdict']} | {row['reason']}")


if __name__ == "__main__":
    main()
