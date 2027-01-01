"""Read one reviewed batch and emit aggregate GitHub Actions outputs."""
import hashlib
import json
import os
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXAMPLE = ROOT / "examples/ticket-classification"
sys.path[:0] = [str(ROOT / "python/src"), str(EXAMPLE)]
from compare import compare, InvalidTicketID


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def load_batch(name):
    if name == "public-example":
        path = EXAMPLE / "sample.json"
    else:
        workspace = Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True)
        requested = Path(name)
        path = (workspace / requested).resolve(strict=True)
        if requested.is_absolute() or workspace not in path.parents or path.suffix.lower() != ".json":
            raise ValueError("Expected workspace JSON")
    if not path.is_file():
        raise ValueError("Expected a file")
    raw = path.read_bytes()
    batch = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys)
    rule = batch["contract"]["acceptance"]
    if rule["fields"] != [{"name": "queue", "type": "text"}]:
        raise ValueError("Expected a queue")
    runs = batch["runs"]
    if not isinstance(runs, dict) or not 1 <= len(runs) <= 100 or {"id", "reference"} & runs.keys():
        raise ValueError("Invalid run list")
    if not isinstance(batch["tickets"], list) or not 1 <= len(batch["tickets"]) <= 10000:
        raise ValueError("Invalid ticket list")
    for row in batch["tickets"]:
        if not isinstance(row["reference"], str) or not row["reference"].strip():
            raise ValueError("Missing review")
        if any(row.get(k) is not None and not isinstance(row[k], str) for k in runs):
            raise ValueError("Expected queue labels")
    rows = list(compare(batch).values())
    return rows, rule["min_acceptance_rate"], hashlib.sha256(raw).hexdigest()


def decide(rows):
    eligible = [(n, row) for n, row in enumerate(rows, 1) if row["meets_minimum"]]
    if not eligible:
        return "no-qualifier", "", "No run meets the accuracy floor."
    if any(row["full_cost_micros"] is None for _, row in eligible):
        return "incomplete-cost", "", "A qualifying run has incomplete costs."
    prices = {n: Fraction(row["full_cost_micros"], row["accepted"]) for n, row in eligible}
    best = min(prices.values())
    top = [str(n) for n, price in prices.items() if price == best]
    if len(top) > 1:
        return "tie", "", "Tie between qualifying runs " + ", ".join(top) + "."
    return "winner", top[0], f"Run {top[0]} has the lowest cost per correct ticket among qualifying runs."


def usd(value):
    return "unknown" if value is None else f"${value // 1000000}.{value % 1000000:06d}"


def main():
    name = os.environ.get("ROUTING_BATCH", "")
    try:
        rows, floor, digest = load_batch(name)
        decision, winner, message = decide(rows)
        results = json.dumps(rows, separators=(",", ":"), allow_nan=False)
    except InvalidTicketID:
        raise SystemExit("Each ticket needs a distinct nonempty string ID. Combine retries before scoring.") from None
    except (OSError, KeyError, TypeError, ValueError, AttributeError, ArithmeticError, RuntimeError):
        raise SystemExit("Cannot score this batch. Check the workspace path, IDs, queues, threshold and costs against the sample.") from None

    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
        print("## Support ticket routing audit", file=out)
        print("Fictional example" if name == "public-example" else "Workspace batch", file=out)
        print(f"\n**{message}**\n\nMinimum correct fraction: {floor}. Batch SHA-256: `{digest}`.\n", file=out)
        print("| Run | Correct / tickets | Retries | Total USD | USD per correct | Qualifies |", file=out)
        print("| --- | --- | --- | --- | --- | --- |", file=out)
        for n, row in enumerate(rows, 1):
            count = row["accepted"]
            ratio = usd(row["cost_per_accepted_micros"]) if count else "undefined"
            ok = "yes" if row["meets_minimum"] else "no"
            total = usd(row["full_cost_micros"])
            print(f"| {n} | {count}/{row['attempted']} | {row['retries']} | {total} | {ratio} | {ok} |", file=out)
        print("\nRows follow input order. Ranking uses exact prices. Displayed ratios truncate to whole USD micros.", file=out)
        print("\n[Repeat the audit](https://github.com/loopdose/ticket-routing-audit#repeat-a-review) "
              "with the same action revision and floor. Keep the batch with its owner.", file=out)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        print(f"decision={decision}\nwinner={winner}\nresults={results}", file=out)


if __name__ == "__main__":
    main()
