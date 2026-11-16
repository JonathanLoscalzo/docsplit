# Changelog

## [0.6.2](https://github.com/JonathanLoscalzo/docsplit/compare/v0.6.1...v0.6.2) (2026-11-16)


### Bug Fixes

* add .DS_Store to .gitignore ([5a401fa](https://github.com/JonathanLoscalzo/docsplit/commit/5a401fa5ba5f45db9ee952783b796cdd8c7743ba))

## [0.6.1](https://github.com/JonathanLoscalzo/docsplit/compare/v0.6.0...v0.6.1) (2026-11-11)


### Bug Fixes

* **web:** load supabase/.env before starting the local stack ([#60](https://github.com/JonathanLoscalzo/docsplit/issues/60)) ([55b61e0](https://github.com/JonathanLoscalzo/docsplit/commit/55b61e089c405eeea42a783716509369add2f4fb))
* **web:** local dev serves the product pipelines (web_default) ([#59](https://github.com/JonathanLoscalzo/docsplit/issues/59)) ([59ceb61](https://github.com/JonathanLoscalzo/docsplit/commit/59ceb615125079acd591e3e7cc77860e7d6a1c8f))

## [0.6.0](https://github.com/JonathanLoscalzo/docsplit/compare/v0.5.0...v0.6.0) (2026-11-11)


### Features

* **api:** optional OCR image for scanned PDFs (web 12) ([#58](https://github.com/JonathanLoscalzo/docsplit/issues/58)) ([c939f59](https://github.com/JonathanLoscalzo/docsplit/commit/c939f59b45ca94a245fa45e03a3ce94e17bb096d))
* **web:** edit library checklists (web 15, part 2) ([#57](https://github.com/JonathanLoscalzo/docsplit/issues/57)) ([703c17a](https://github.com/JonathanLoscalzo/docsplit/commit/703c17a25433e8a6fc695f8c5ed0601ea27401cb))
* **web:** review a run — edit page ranges and save revisions (web 20) ([#55](https://github.com/JonathanLoscalzo/docsplit/issues/55)) ([7e0739d](https://github.com/JonathanLoscalzo/docsplit/commit/7e0739d9d9254da5d98698bc0c4f3b0b0cbf74d0))

## [0.5.0](https://github.com/JonathanLoscalzo/docsplit/compare/v0.4.0...v0.5.0) (2026-11-11)


### Features

* **api:** fail runs that never finished — shutdown marker + background reaper (web 13) ([#52](https://github.com/JonathanLoscalzo/docsplit/issues/52)) ([eb83d98](https://github.com/JonathanLoscalzo/docsplit/commit/eb83d98aeaa91eb520bfe24ae83168dd003912ff))
* checklists from the library by id; save a typed checklist from 'Nueva división'; show the checklist each run used (web 15) ([#49](https://github.com/JonathanLoscalzo/docsplit/issues/49)) ([3e2800b](https://github.com/JonathanLoscalzo/docsplit/commit/3e2800b3fc184f8a0a18c12c84ccfc9e28194bf9))
* **web:** delete a file — removes the PDF from Storage and its runs; admin delete policy on storage (web 16) ([#51](https://github.com/JonathanLoscalzo/docsplit/issues/51)) ([aedba7d](https://github.com/JonathanLoscalzo/docsplit/commit/aedba7decd8ac45a8ae91819e15a355b668ada74))
* **web:** Spanish/English UI with next-intl (web 7) ([#54](https://github.com/JonathanLoscalzo/docsplit/issues/54)) ([cd2dc13](https://github.com/JonathanLoscalzo/docsplit/commit/cd2dc13b7766021a583cfb00ab219a57883a47aa))
* **web:** UI polish 2 — dark mode, loading and error states, empty states, mobile/overflow fixes (web 17) ([#53](https://github.com/JonathanLoscalzo/docsplit/issues/53)) ([77179e6](https://github.com/JonathanLoscalzo/docsplit/commit/77179e68f88e342cfb18f3ab8d07d33bba357bcf))

## [0.4.0](https://github.com/JonathanLoscalzo/docsplit/compare/v0.3.0...v0.4.0) (2026-11-11)


### Features

* **web:** show what each run used — pipeline, model, tokens, cost, duration; default pipeline read-only ([#45](https://github.com/JonathanLoscalzo/docsplit/issues/45)) ([74d29c1](https://github.com/JonathanLoscalzo/docsplit/commit/74d29c16d43e980dab30697575b698b8272bb651))


### Bug Fixes

* **web:** show page ranges in the run's document table (long names pushed the column out) ([#40](https://github.com/JonathanLoscalzo/docsplit/issues/40)) ([33908c4](https://github.com/JonathanLoscalzo/docsplit/commit/33908c4688868978fcd1a934fc90fa066a64a675))

## [0.3.0](https://github.com/JonathanLoscalzo/docsplit/compare/v0.2.0...v0.3.0) (2026-11-11)


### Features

* **web:** UI polish — fix font (Geist), indigo theme, page headers, status badges, upload dropzone ([af6eab7](https://github.com/JonathanLoscalzo/docsplit/commit/af6eab782ba7d25b2642978795fe6b853b7af6c5))
* **web:** UI polish — fonts, theme, headers, status badges, upload field ([21d5f99](https://github.com/JonathanLoscalzo/docsplit/commit/21d5f9934eb00adad4e1c9004a4527d5004474e5))


### Bug Fixes

* **core:** memory tracing no longer imports the optional otel extra ([f01a06b](https://github.com/JonathanLoscalzo/docsplit/commit/f01a06b8157b8d5f288241d788ab5664da3b426d))
* **web:** redirect to NEXT_PUBLIC_SITE_URL, not request.url, after OAuth callback, sign out and auth gate ([99dbc7f](https://github.com/JonathanLoscalzo/docsplit/commit/99dbc7ff57c17df0ce11fa33e42d9ec64bfdd433))
* **web:** submit buttons in forms; add local dev scripts and README; keep uv.lock version in sync on release ([8c1ffaa](https://github.com/JonathanLoscalzo/docsplit/commit/8c1ffaaf1a854f08b7ab004511c77ff93cc3cd12))
* **web:** submit buttons, local dev scripts + README, uv.lock sync on release ([6cdc6ea](https://github.com/JonathanLoscalzo/docsplit/commit/6cdc6eaa8b30566f4e3c2775f2bf89f44f6c3c29))


### Documentation

* **web:** architecture diagrams, migrations how-to, db:new/db:push scripts ([783054f](https://github.com/JonathanLoscalzo/docsplit/commit/783054ff02c6ad8eb257c87a9116397b076fa486))
* **web:** architecture diagrams, what splits, access model, migrations and deploy index ([8e43872](https://github.com/JonathanLoscalzo/docsplit/commit/8e438721b9bee306554b310245f082e40e67f615))

## [0.2.0](https://github.com/JonathanLoscalzo/docsplit/compare/v0.1.0...v0.2.0) (2026-11-11)


### Features

* add examples and helper scripts ([7aa4081](https://github.com/JonathanLoscalzo/docsplit/commit/7aa4081e167a1a580898c31abec1f624e9d98747))
* **api:** /v1/runs for the web client (web 2/6) ([79c2af4](https://github.com/JonathanLoscalzo/docsplit/commit/79c2af44ea4c8a961b70cb1b3a36d5cf1b3bcdc2))
* **api:** POST /v1/runs — Supabase-authenticated runs for the web client ([e01353e](https://github.com/JonathanLoscalzo/docsplit/commit/e01353e38eb1ed0b5c81745b70a71fa780c30377))
* bring-your-own model credentials (LiteLLM adapter, AES-GCM secrets, credentials screen) ([0d45a5b](https://github.com/JonathanLoscalzo/docsplit/commit/0d45a5b0a35316f7a911f284af97ff1f9de30791))
* **clients:** add service layer and CLI, HTTP and MCP clients ([097f6d6](https://github.com/JonathanLoscalzo/docsplit/commit/097f6d60fc9fd9741d57e2a0a4005d690b77711f))
* **core:** add contracts, metrics, context and registry ([84b631d](https://github.com/JonathanLoscalzo/docsplit/commit/84b631da69a2265ecb8cee03dcdb115867eb48f1))
* **deploy:** Cloud Run image, default pipeline, guide (web 6/6) ([8133267](https://github.com/JonathanLoscalzo/docsplit/commit/8133267e4e327f0bff6c63fa212acc7b60e7fc93))
* **deploy:** engine image for Cloud Run, web_default pipeline, deployment guide ([0b9eea2](https://github.com/JonathanLoscalzo/docsplit/commit/0b9eea2e1b64384f464b79a5a5d9bf781437abda))
* **harness:** add datasets, scoring and paired comparison ([039a1b7](https://github.com/JonathanLoscalzo/docsplit/commit/039a1b7ceb2487913c91eeeb6ebd4b5de15a4edc))
* OpenTelemetry tracing (memory/otlp/console), docs and Strands span nesting ([b0c968c](https://github.com/JonathanLoscalzo/docsplit/commit/b0c968c68869026bdcac5656ee160b0e6ea4a927))
* per-user model credentials + LiteLLM adapter (web 3/6) ([7476e5e](https://github.com/JonathanLoscalzo/docsplit/commit/7476e5e5da3457767490c6c6889064543a510bca))
* **pipeline:** add YAML pipelines, conditions, runner and run records ([d4294d5](https://github.com/JonathanLoscalzo/docsplit/commit/d4294d553a03d239168a503a38f389957515a40a))
* **stages:** add optimize, extract, detect and validate stages ([cafb5b4](https://github.com/JonathanLoscalzo/docsplit/commit/cafb5b40574f89e574b8ef98b187c550e50046a7))
* **strands:** add Strands multimodal and OCR+text strategies ([6035f3b](https://github.com/JonathanLoscalzo/docsplit/commit/6035f3befee32b49cf0967068d28b4859fb92106))
* **web:** new split, run history/detail with realtime + PDF viewer, checklists ([2146bd4](https://github.com/JonathanLoscalzo/docsplit/commit/2146bd4f387a2fe4c2b67dd35597363c83a57193))
* **web:** Next.js app shell — GitHub login, super-admin gate, sidebar layout ([cc21122](https://github.com/JonathanLoscalzo/docsplit/commit/cc21122c62b340523b1ff758d82e0c8ae505f7c3))
* **web:** Next.js shell with GitHub OAuth and super-admin gate (web 4/6) ([3045ae0](https://github.com/JonathanLoscalzo/docsplit/commit/3045ae014221fe53c4e3b5f1e72ec1554875403f))
* **web:** split, history and checklist screens (web 5/6) ([d98b91f](https://github.com/JonathanLoscalzo/docsplit/commit/d98b91f10e45a695fd3a8a7385675cde7207e867))
* **web:** supabase schema, RLS and storage (web 1/6) ([0d66aff](https://github.com/JonathanLoscalzo/docsplit/commit/0d66aff9d0fd8f47101ef1fdbc7205a61a6258b5))
* **web:** supabase schema, RLS, private packets bucket, admins ([a896f7a](https://github.com/JonathanLoscalzo/docsplit/commit/a896f7ab3c13bf2bb1f960ca98b6eee9e9846e48))


### Bug Fixes

* **web:** allow http local redirect URLs for OAuth callback ([cc5e075](https://github.com/JonathanLoscalzo/docsplit/commit/cc5e07536e4ebc39d659ef49494fbe11f139df62))


### Documentation

* add deployment guide for multiple client profiles and queue consumers ([626fb11](https://github.com/JonathanLoscalzo/docsplit/commit/626fb11c9955c3e76292b3c1a2511542dc6b11d4))
* add plugin discovery guide ([d9574e0](https://github.com/JonathanLoscalzo/docsplit/commit/d9574e0c7703305d39ebd46ce63a415bf432d784))
* add README and documentation guide ([3f041c2](https://github.com/JonathanLoscalzo/docsplit/commit/3f041c2e3179a3ee7c2da5232cd072aba158ddba))

## Changelog
