"""Extract only the numeric ratings used in the lesson from IBM's original MTRAG file."""
import argparse
import hashlib
import json
from pathlib import Path

SOURCE_SHA256 = "ba8518617eca8dd31cadfcbbec1e3b38464e3c6cea33d902865e4acd05e8673e"
RESULT = Path(__file__).resolve().parents[2] / "results/l03/mtrag-ratings.json"


def extract(source: Path):
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("The source differs from the published lesson snapshot.")
    rows = []
    for row in json.loads(raw)["evaluations"]:
        if row["model_id"] == "gpt-4o":
            ratings = row["annotations"]
            rows.append({"id": row["task_id"], "human": sorted(int(v["value"]) for v in ratings["faithfulness"].values()),
                         "judge": ratings["rl_f"]["composite"]["value"]})
    return sorted(rows, key=lambda item: item["id"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, default=RESULT)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(extract(args.source), separators=(",", ":")) + "\n", encoding="utf-8")
