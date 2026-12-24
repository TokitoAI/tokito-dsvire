# ColSmol dependency audit findings

## Confirmed failure

On 2026-12-24, the [GitHub Actions test job](https://github.com/TokitoAI/tokito-dsvire/actions/runs/51553693454/job/159331612667)
for [PR #190](https://github.com/TokitoAI/tokito-dsvire/pull/190) ran on merge
commit `70d894e0e3074716fc6569f7e618c3d6430caa35` (PR head `d19e943`, base
`72a18a2`). The model boundary step passed all 43 tests. The required
**Audit frozen ColSmol indexing profile** step then exited with code 1.

The scanner reported three findings across three packages and one ignored
finding. The log did not identify which of the two configured ignores matched.
The hash-pinning warning concerns how the profile was exported. The three
unignored findings caused this failure. The later release-wide verification and
container checks in that job did not run.

A local Windows scan of the same ColSmol export with pip-audit 2.10.1 and
Python 3.11.5 returned the same rows, ignored count and exit code. The
workflow and lockfiles were identical between the audited PR head and its
base. Linux VPS reproduction remains pending.

| Package | Locked | Advisory | Fix shown in job | Release evidence checked 2026-12-24 |
| --- | --- | --- | --- | --- |
| Pillow | 13.0.0 | [CVE-2026-137940](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) | None listed | The maintainer names 13.1.0. The [versioned PyPI endpoint](https://pypi.org/pypi/pillow/13.1.0/json) returned HTTP 404. Check again when work resumes. |
| pypdf | 6.21.4 | [CVE-2026-150312](https://github.com/py-pdf/pypdf/security/advisories/GHSA-vxwm-8m4v-3m2w) | 7.2.0 | The maintainer confirms the fix and [PyPI lists release files](https://pypi.org/project/pypdf/7.2.0/). |
| Transformers | 5.17.0 | [CVE-2026-145808](https://www.vulncheck.com/advisories/hugging-face-transformers-before-5.25.0-model-pin-bypass-via-load-model) | 5.25.0 | [Upstream release](https://github.com/huggingface/transformers/releases/tag/v5.25.0) and [PyPI package](https://pypi.org/project/transformers/5.25.0/) are available. |

## Scope and follow-up

- **pypdf** can consume excessive memory during PDF parsing. It is a core
  dependency and appears in both frozen profiles. The current `<7` requirement
  blocks 7.2.0. Test the major-version upgrade against PDF extraction,
  rendering and the existing resource-limit checks.
- **Pillow** has a crash advisory for affected ImageMath operations. Pillow
  also appears in both profiles. Check whether the specific affected operation
  is used before making a deployment exposure claim. Recheck PyPI and the
  advisory before choosing a version.
- **Transformers** has an authorization bug in its upstream serving CLI. The
  DSViRE retrieval encoders load the library in-process. Presence of the pin
  alone does not establish that DSViRE exposes that serving path. Both
  `colsmol` and `colqwen` pin 5.17.0, so test both retrieval paths and their
  pinned model and adapter compatibility before changing either pin.

The [runtime lock](../requirements/runtime.lock) has a separate hash-checked
audit in [release verification](../src/dsvire/release_verify.py). The two
[existing ColSmol exceptions](../SECURITY.md) are profile-specific. Preserve
the strict gate and review the existing exceptions during remediation. If a
published Pillow fix is still unavailable, leave that item open for maintainer
review.

[Buildkite build #4](https://buildkite.com/tokito/tokito-dsvire/builds/4) is a
separate failed check. Its logs were unavailable through GitHub, so the cause
is unverified. The repository's [Buildkite bootstrap](../.buildkite/upload.sh)
dispatches on-demand benchmarks. Their installed-environment audits differ
from the frozen ColSmol requirements audit in the
[GitHub workflow](../.github/workflows/ci.yml). Changing CI hosts does not
resolve an affected dependency or establish equivalent audit coverage.

## Reproduce on the VPS

Use a fresh Linux checkout, Python 3.12, uv 0.12.3, and access to the package
index and its advisory feed. Use the recorded base revision for historical
source comparison. The PR #190 merge revision above identifies the original
job. For remediation, select the remediation PR's current commit instead.
Record the actual SHA and tool versions.

```bash
git clone https://github.com/TokitoAI/tokito-dsvire.git
cd tokito-dsvire
git checkout --detach 72a18a23b9999534428f712a115af408037511d9
git rev-parse HEAD
uv --version
uv sync --locked --python 3.12 --extra test --extra visual
uv run --frozen --no-sync python --version
uv run --frozen --no-sync pip-audit --version

uv run --frozen --no-sync pip-audit \
  --requirement requirements/colsmol.lock \
  --no-deps --disable-pip --strict \
  --ignore-vuln PYSEC-2026-3804 \
  --ignore-vuln PYSEC-2026-3929
```

Capture stdout, stderr, the exit code and the UTC timestamp in the run record.
The advisory feed can change even at the same Git revision. The selected
environment executes the scanner. It does not install the ColSmol profile or
require model weights, benchmark datasets or a GPU for this audit.

## VPS task list

| Status | Owner | Task and evidence |
| --- | --- | --- |
| Done | PR author | Match the three rows and exit code to the hosted log, check the repository pins and verify upstream release evidence. |
| Waiting for VPS | CI maintainer | Run the frozen-profile command on the new host and retain the revision, toolchain and audit result. Inspect the failed Buildkite build in its own logs if available. |
| Open | Dependency maintainer | Test pypdf 7.2.0 or a later suitable release. Resolve the core constraint and verify PDF workflows and runtime artifacts. |
| Open | Retrieval maintainer | Test Transformers 5.25.0 or a later suitable release in separate ColSmol and ColQwen environments. Verify model loading, preprocessing and retrieval behavior against the pinned artifacts. |
| Waiting for published fix | Dependency maintainer | Recheck Pillow release availability and validate image rendering and both audit profiles when a suitable fix is available. |
| After dependency changes | Dependency and CI maintainers | Regenerate `uv.lock` and the affected exports using the [lock check](../scripts/check_dependency_lock.py) and the [ColSmol export command](../requirements/colsmol.lock). Run the strict ColSmol audit, release verification, and the relevant PDF, model and container checks at the proposed revision. Record results and any skipped work. |
| After VPS validation | CI maintainer | If Buildkite is to replace the GitHub gate, explicitly add or verify parity for the frozen ColSmol audit and the hash-checked runtime audit. Confirm a nonzero audit exit fails the required check and retain logs tied to the tested revision. |
