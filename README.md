# Support Ticket Classification Audit by Loopdose

Which support ticket routing classifier meets your accuracy floor at the lowest **cost per correctly routed support ticket**? Compare saved predictions with reviewed queues in one GitHub Actions step. Include paid retries and human review. The JSON file can come from an earlier step in the same job. No pip install, API key, Loopdose account or model calls.

This action applies [Loopdose’s cost per successful result method](https://github.com/loopdose/loopdose#check-your-own-runs) to ticket routing. Use the same rule and the same reviewed tickets for every candidate.

## Try four fictional tickets

Use a Linux runner with Bash and Python 3.9+. GitHub fetches the action. Its bundled evaluator reads the batch locally without network requests. The example needs no checkout of your repository.

```yaml
name: Check ticket routing
on: workflow_dispatch
permissions:
  contents: read
jobs:
  review:
    runs-on: ubuntu-24.04
    steps:
      - name: Compare two fictional routers
        id: routing
        uses: loopdose/ticket-routing-audit@main
        with:
          batch: public-example
```

This quick test follows the development branch. Before using real data, review the action and replace `main` with the full commit SHA of your chosen release. Save the workflow as `.github/workflows/routing.yml` on your default branch and run it from Actions. Open the run summary.

| Run | Correct | Full spend | USD per correct | Qualifies at 75% |
| --- | ---: | ---: | ---: | --- |
| 1 | 3/4 | $0.024 | $0.008 | Yes |
| 2 | 4/4 | $0.040 | $0.010 | Yes |

Run 1 wins. The failed assignment stays in the denominator. The first run includes one retry. These are fictional amounts.

## Repeat a review

Use the following step **after** your job creates `audits/current.json` in the workspace. For a committed file, check out your own repository first. Use a reviewed commit in place of `main` for repeated checks.

```yaml
- name: Review the current batch
  id: routing
  uses: loopdose/ticket-routing-audit@main
  with:
    batch: audits/current.json
```

1. Copy the [sample JSON](https://github.com/loopdose/ticket-routing-audit/blob/main/examples/ticket-classification/sample.json) to that path. Set `contract.acceptance.min_acceptance_rate` to `0.90`. Only run 2 qualifies. The shortcut `public-example` always uses 75%.
2. To check a change, set T3's `router-a` to `"access"` in the fictional file and repeat at 90%. Both runs get 4/4. Run 1 wins at $0.006 per correct ticket.
3. For each new review, supply the latest reviewed batch in the same job. Record what changed, the decision, the floor and the action SHA. A different file hash alone can reflect formatting. A reviewer can repeat the example before applying the same rule to their own data.

For recurring reviews of committed batches, the [pull request guide](https://github.com/loopdose/loopdose/blob/main/examples/ticket-classification/README.md#review-each-new-batch-in-a-pull-request) also shows the job-level workflow. Choose one integration per review.

## Input and privacy

- Use a workspace-relative JSON path. Keep the queue text contract shown in the sample. Set a minimum fraction greater than zero and at most one.
- Use one row per distinct ticket, up to 10,000. Each row needs a unique nonblank string `id`, a reviewed `reference` queue and each router's final queue. Missing or null predictions count as incorrect. Do not duplicate tickets for retries.
- Use 1–100 runs with unique lowercase aliases like `router-a`. Aliases must match the prediction keys. Supply `retries` and total costs in millionths of a US dollar. Include all attempts, review, compute, correction, setup and other costs. The retry count itself adds no charge. Use zero for known zero costs and null for unknowns.
- Keep ticket text and personal data out of the file. The job summary contains counts, prices, floor and a SHA-256 digest of the input. Outputs omit IDs, queue values and aliases. Use files and aggregates appropriate for the job's audience. The action never posts comments or sends reports to Loopdose.

## Outputs

Read `steps.routing.outputs.decision`, `steps.routing.outputs.winner` or `steps.routing.outputs.results` in subsequent steps.

| Output | Meaning |
| --- | --- |
| `decision` | `winner`, `tie`, `no-qualifier` or `incomplete-cost` |
| `winner` | One-based position in the input's `runs` object, empty unless the winner is unique |
| `results` | JSON array in that order with aggregate counts, retries, acceptance rate, floor eligibility and costs in USD micros |

A green step means evaluation succeeded. Inspect the decision before acting. A qualifying run with unknown costs leaves the comparison open. Costs are ranked as exact fractions. Displayed per-correct amounts truncate to whole USD micros. Invalid input fails the step.

## Reproducibility

The [MIT-licensed SDK source](https://github.com/loopdose/loopdose/tree/9a48a5d75056be65cc76732048d3701fe9675c83) supplies unchanged copies of `verify.py`, `receipt.py`, the ticket example's `compare.py` and `sample.json`. This action exports only the two offline functions the comparison uses. Test locally with `python3 -I -S -B test_audit.py -v`.

With permission, [share optional public feedback](https://github.com/loopdose/loopdose/issues/new?template=reuse.md) about discovery, first use or reuse. Leave out individual records, identifiers, logs and private figures.
