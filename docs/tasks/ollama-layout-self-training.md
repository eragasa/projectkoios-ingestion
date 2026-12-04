# Ingestion-owned layout annotation and self-training

## Ownership

Project Koios Ingestion owns the complete layout-annotation capability:

- deterministic case construction from `LayoutReviewCase`;
- model invocation, strict parsing, candidate evidence, and replicated
  resolution;
- explicit human annotation through `LayoutAnnotationCollection` and optional
  `LayoutHumanFinalReviewEvidence`;
- geometry and reading-order correction;
- annotation API and UI behavior;
- automated-unreviewed weak-label admission, training, and evaluation; and
- validated application of learned improvements to deterministic layout
  algorithms.

References supplies source identity and rights evidence. Existing References
annotation UI, artifacts, and executions are prototype or diagnostic evidence,
not a second production workflow or ownership boundary. Migration must not
create a dual workflow or compatibility facade.

## First tranche

The bounded first tranche delivers one concrete Ollama implementation of the
existing `LayoutAnnotationModelActionizer` port. It:

- consumes `LayoutAnnotationModelRequest`, its prompt and response schema,
  resource identity, invocation configuration, and managed image reference;
- resolves and verifies exact image bytes through an injected resolver;
- delegates provider execution to the generic `OllamaInferenceClient` through
  an injected fakeable transport;
- maps exact provider and input failures into
  `LayoutAnnotationModelInvocationResult`; and
- is covered by deterministic fake-transport tests.

This tranche does not reuse the transcription-only
`OllamaMultimodalRegionProcessor`, call a real Ollama instance, construct the
Garrigue case, run replicas, admit `automated_unreviewed` resolution, expose an
annotation service/UI, or train a model.

## Garrigue replay and scoped inference tranche

The exact corrected-v7 page-7 case was reconstructed from retained
Ingestion-owned source evidence. A bounded full-page run with 98 blocks, no
region proposals, a 26,134-byte prompt, and a 1190x1684 image produced three
`ollama.chat.timeout` failures at the existing 300-second limit. That private
run remains immutable negative evidence; it must not be retried by merely
raising the timeout.

The follow-up tranche introduces `LayoutAnnotationModelScope`, deterministic
overlap-connected slicing, and deterministic mapping of parsed crop geometry
into parent full-page coordinates. Prompt/schema v3 uses bounded scope-local
integer aliases so the model never repeats native block/proposal identities.
Every response and reference array has a scope-derived bound, and parsing maps
validated unique indexes back to native evidence. It performs one pinned smoke
call on the smallest bounded ambiguous scope. The first indexed call exhausted
a 1,024-token budget. The pinned 2,048-token smoke retained the original
300-second ceiling and timed out after 300.046902667 seconds before Ollama
returned a JSON response. A separately authorized 600-second smoke emitted
15-second terminal heartbeats and completed after 165.175327458 seconds with
`done_reason=stop`, 1,853 prompt tokens, and 1,479 generated tokens. Strict
parsing rejected it as `invalid_annotation`: the response declared
`no_failure_observed` while carrying 12 corrected regions and six reading-order
edges. No candidate, replicas, or resolution were produced.
Exactly three replicas run only when the smoke invocation completes and parses. It stops
before additional scopes, human review, weak-label admission, training, UI/API
work, or deterministic-layout mutation.

Reusable retained-record boundaries follow the ksdft2effmass pattern:
`BaseTypedRecord` owns final `to_dict`/`from_dict` and
`to_json`/`from_json` methods, concrete records own exact mappings, and
`StrWireEnum` owns explicit ordinary-Enum string labels.

## Later phases

1. Construct and replay the Garrigue `LayoutReviewCase` using exact
   Ingestion-owned image and source evidence.
2. Run bounded model replicas, parse them into
   `LayoutModelAnnotationCandidate`, and resolve agreement with
   `LayoutModelAnnotationResolutionActionizer`.
3. Exercise geometry and reading-order corrections, explicit
   `LayoutAnnotationCollection`, and optional `LayoutHumanFinalReviewEvidence`.
4. Build an Ingestion-owned annotation API and UI over these existing domain
   contracts, without delegating workflow authority to References.
5. Validate behavioral and evidence parity against the References prototype
   artifacts while treating those artifacts as diagnostic inputs only.
6. Admit policy-qualified automated-unreviewed resolutions as weak labels,
   bootstrap training, evaluate reproducibly, and apply validated changes to
   deterministic layout algorithms.
7. Retire the References annotation implementation after parity and migration
   gates pass; do not retain a compatibility facade or parallel workflow.

## Validation and delivery

Each phase must retain exact task context, immutable evidence identities,
focused and repository-wide validation results, commit and tree identities, and
explicit authority limitations. Annotation evidence does not itself authorize
publication or downstream projection.
