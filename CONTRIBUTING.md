# Contributing to DS-ViRe

You can start by reproducing a retrieval failure, improving a CLI example or
adding a regression test. Please follow the [Code of Conduct](CODE_OF_CONDUCT.md).
Report vulnerabilities privately via the [security policy](SECURITY.md).

## Before you start

- Search [existing issues](https://github.com/TokitoAI/tokito-dsvire/issues).
  For a new indexing unit, model change or incompatible pack format, open
  an issue first and describe the impact on existing consumers.
- Read the relevant [architecture](docs/TECHNICAL_BIBLE.md) and
  [contracts](docs/CONTRACTS.md). For a retrieval bug, include the expected
  region, page, part number and package when public. A synthetic reproduction
  or public manufacturer URL and document hash helps others check the result.
- Keep credentials, signed URLs, private paths, PDF files, model weights
  and generated packs out of issues, logs and commits.

## Set up and test

Fork the repository and clone your fork. From its root, use Python 3.11+
and [uv](https://docs.astral.sh/uv/) with the committed lockfile.

```bash
uv sync --locked --extra test
uv run --frozen --no-sync pytest -q tests/test_query_ranking.py
```

The ranking tests exercise the offline evaluator in the
[quick start](README.md#quick-start). Choose the test file that covers your
change. For a bug fix, add a test that fails before the fix and passes after it.

```bash
uv run --frozen --no-sync ruff check .
uv run --frozen --no-sync ruff format --check .
uv run --frozen --no-sync mypy src
```

Run the full suite with the visual extra, which supplies the process monitor
used in the resource tests.

```sh
uv sync --locked --extra test --extra visual
uv run --frozen --no-sync pytest -q
```

For changes to the public examples, follow the [website checks](website/README.md#preview-and-test).
See [Usage](docs/USAGE.md) for dependency updates and optional model setup.
For release checks, see [the verification commands](README.md#reproduce-the-release-gate).

## Which checks run?

GitHub Actions reports one required result named `test`. A failed, cancelled
or missing selected job blocks the merge.

| Change | Required jobs |
| --- | --- |
| Website, README, changelog, contribution guide or issue and PR templates | Static archive and Chromium tests |
| Service code, dependencies, packaging or an unclassified path | Full service checks including dependency audits and container tests |
| Website and service together or unknown base | Both |
| Shared CI routing or Buildkite dispatch | Archive, Chromium, routing tests and the full Python test suite |
| Changes to the qualification runner or steps | All of the above, including the full service audit |

The [scope script](.github/ci-scope.sh) compares the base and merged trees.
The workflow comparison uses Ruby’s standard YAML library. For a local check, run `bash .github/ci-scope.sh "$(git rev-parse origin/main)"`
after committing your changes. The [website guide](website/README.md) explains
how to reproduce the browser job. A passing website job does not qualify a
service release. Version tags still use the [release workflow](.github/workflows/release.yml).

Buildkite webhooks validate the static package without accessing the private
benchmark corpus. Manual UI or API benchmark builds require `TASK=openclip-query` or
`TASK=query-ranking`. Missing and unknown manual tasks fail.

## Open a pull request

Keep the change focused. Explain what a caller will observe, link the issue
and list the checks you ran and any you skipped. Update the architecture
document for changes to the design or service objectives. Include reproduction
commands and the exact split and candidate set for benchmark claims.

Preserve the frozen [evaluation](evaluation/README.md) files for cycles v2
through v4. Only human authors may write cycle v5 query text. Keep sealed
queries and judgments out of public reports and examples.

## Dataset contributions

Dataset work belongs under [`datasets/`](datasets/), while frozen benchmark
registries remain under [`evaluation/`](evaluation/). Start from
[`datasets/corpus-v1/CONTRIBUTION.template.json`](datasets/corpus-v1/CONTRIBUTION.template.json)
and open an issue before a bulk acquisition.

- Submit source URLs, immutable hashes, source-term evidence, validation
  outcomes, and original annotations. Do not submit third-party PDF bytes
  without an explicit redistribution license covering the repository's use.
- Check source URL, final redirect URL, content hash, and normalized part-family
  markers against every sealed calibration/evaluation registry.
- Treat catalog names as weak labels. Exact identity, package, pin-row, region,
  and relevance labels require evidence specific to each assertion.
- Cluster document revisions and related orderable parts before assigning a
  development split. Random hash splitting is not acceptable.
- Quarantine malformed, encrypted, repaired, duplicate, off-domain, or
  identity-ambiguous inputs instead of silently admitting them.

For corpus proposals, [open a public issue](https://github.com/TokitoAI/tokito-dsvire/issues/new/choose) with provenance and licensing details.

## License

Contributions are under Apache License 2.0 (see [LICENSE](LICENSE)).
