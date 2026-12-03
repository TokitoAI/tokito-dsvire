# AGENTS.md: tokito-dsvire

DS-ViRe: figure-level visual retrieval for semiconductor datasheets.

**Every rule and fact agents need lives in [tokito-brain](https://github.com/TokitoAI/tokito-brain), not in this repo.**
Before doing anything else:

1. Make sure the brain is cloned next to this repo and up to date:
   `gh repo clone TokitoAI/tokito-brain ../tokito-brain` if it's missing, then `git -C ../tokito-brain pull`.
   From a worktree or subfolder, the brain is the sibling of the repo's main checkout.
2. Read `../tokito-brain/AGENTS.md` in full and follow it. It is the single rulebook for every
   Tokito repo, including the work loop: your brain PR is opened and approved before any code.

This repo is public. The brain is private, so outside contributors follow `README.md` and `CONTRIBUTING.md`.

This repo's agent-facing `docs/` are being moved into the brain
([TokitoAI/tokito#1299](https://github.com/TokitoAI/tokito/issues/1299)). Until that lands, check anything
you take from them against the code, and write new facts only in the brain.
