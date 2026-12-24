# DSViRE website workspace

**Status:** architecture plan only. No frontend or deployment is configured in
this folder yet.

The website work tracks [issue #188](https://github.com/TokitoAI/tokito-dsvire/issues/188)
and contributes to the authenticated review product in
[issue #159](https://github.com/TokitoAI/tokito-dsvire/issues/159).

## Product boundary

`dsvire.tokito.dev` is already the hosted service boundary: DNS, TLS, and an
authenticated HTTP API are live. The browser review product is not complete.
The website must not expose tenant PDFs, crops, evidence, or credentials through
public pages.

Plan these surfaces separately:

- **Public:** product overview, documentation, supported workflows, license and
  data-rights policy, and project status.
- **Authenticated application:** upload, durable job progress, evidence
  preview, correction, validation, bundle download, and separately confirmed
  contributions. Follow the tenant and retention requirements in #159 and
  [`SERVICE_ARCHITECTURE.md`](../docs/SERVICE_ARCHITECTURE.md).

Possible route grouping: `/` and `/docs/*` for public material, `/app/*` for
authenticated review and contribution. Final routes depend on the identity and
deployment design.

## TokitoUI fit

[TokitoUI](https://github.com/TokitoAI/ui) is MIT-licensed Rust UI code for
egui 0.38, not a React or HTML component package. egui can run on the web, so a
Rust/eframe WebAssembly frontend is the direct-reuse path. Test its keyboard,
screen-reader, mobile, file-upload, and detailed region-review behavior before
choosing it for the product.

If a conventional web framework is a better fit for browser accessibility,
authentication, or upload/review interactions, reuse approved visual tokens
and interaction guidance rather than treating the egui crate as web components.
Keep any font/icon license notices with the actual assets, and do not use
TokitoUI branding assets as generic DSViRE artwork.

## Delivery constraints

- Do not include customer PDFs, review crops, service credentials, or private
  evidence in public website content.
- Keep uploaded sources and derived artifacts private to the authenticated
  tenant unless a separate contribution is explicitly reviewed and published.
- Follow the service’s existing API contracts and the release gates in the
  Technical Bible; a public site must not imply that uncalibrated evidence can
  publish symbols.
- Follow the Buildkite migration in [PR #184](https://github.com/TokitoAI/tokito-dsvire/pull/184).
  Do not add a competing GitHub Actions workflow.
- Do not deploy this plan. The hosting, frontend stack, and authentication
  handoff need a documented implementation decision first.

## Expected contents

Keep this folder for browser-facing DSViRE source, assets, and build notes once
the stack decision is complete. The implementation PR should include a route
map, local development instructions, accessibility coverage, API/auth
integration, deployment ownership, and privacy behavior for retained and
expired user files.
