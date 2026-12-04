# Layout annotation implementation

## Authority and authorship

`PageLayoutResult` remains authoritative layout evidence.
`LayoutRegionProposal` remains unaccepted proposal evidence.
`LayoutReviewCase` remains deterministic comparison evidence.

`LayoutModelAnnotationCandidate` is model-authored evidence. It is not a human
annotation and does not become authoritative merely because it parses or
reaches replicated agreement. `LayoutAnnotationCollection` remains explicit
human annotation evidence. `LayoutHumanFinalReviewEvidence` binds a human
judgment to one exact admitted model resolution without rewriting model output.
No type in this package authorizes publication.

Any later authority transition requires a separately named acceptance operation.
Search or another downstream owner controls projection and chunk eligibility.
Workflow controls whether and when invocations, retries, human review,
approvals, checkpoints, or publication occur.

## Model invocation contract

`LayoutAnnotationModelRequest` binds:

- one exact parent `LayoutReviewCase`;
- one exact `LayoutAnnotationModelScope`;
- one exact `LayoutAnnotationModelResource`;
- one scope-derived `LayoutAnnotationModelPrompt`;
- one bounded `LayoutAnnotationModelConfiguration`; and
- one replica index.

The scope is a locator-free serializable view contract. It binds the parent case
and render identities, an exact parent-ordered subset of block and proposal
identities, an integer full-page crop, its source-page box, exact crop bytes by
managed artifact identity, and inverse crop/full-page pixel translations. The
scope validates against the complete parent case before prompting or invocation.

The prompt retains exact UTF-8 text, byte length, template digest, rendered
prompt digest, response-schema digest, case identity, and scope identity. Its
model-visible manifest contains only bounded scope-local integer aliases,
scoped block/proposal evidence, and crop-local geometry. Native identities and
the deterministic mapping back to the full page remain in immutable
scope/request evidence and are never repeated by the model.

`LayoutAnnotationModelResource` records provider, model name/version and digest,
and runtime name/version. These are domain values rather than vendor SDK types.

`LayoutAnnotationModelActionizer` is the runtime-neutral invocation port.
Concrete provider integrations must return
`LayoutAnnotationModelInvocationResult`, which retains the exact canonical
non-media request document, exact raw response bytes when present, provider and
assistant response identities even for bounded failures, the bound semantic
request, and a provider-neutral outcome. The generic Ollama boundary maps a
`length` done reason to `OUTPUT_LIMIT`; the layout adapter maps that to
`RESPONSE_LIMIT` and never parses or admits truncated content. Bounded
workflow executions may emit elapsed-time terminal heartbeats while a provider
request is pending; heartbeats carry no partial model content and do not alter
persisted annotation evidence. The
request document is reconstructed and compared byte-for-byte. It includes the
exact prompt, schema lineage, model/runtime resource, managed image reference,
sampling values, replica, and render/image identity. The port owns one invocation only. It does not infer
retries or Workflow lifecycle.

Large image bytes remain outside the request document. The provider receives
only the exact crop bytes bound by the scope; a concrete integration must
resolve and verify them through an explicit provider boundary. Provider-specific
wire encoding is integration evidence and must not be confused with the
canonical request document.

## Deterministic scope slicing

`DeterministicLayoutAnnotationModelScopeSlicer` derives connected components
from positive intersections among Ingestion-owned native block geometries. It
retains only components within configured block-count bounds, computes a
clamped integer crop with fixed padding, includes only bounded intersecting
proposal evidence, and emits deterministic PNG crop bytes. References units or
crops are not inputs to this derivation and may be used only for diagnostics.

The full-page review case remains parent evidence. A failed full-page inference
is negative evidence and does not authorize timeout escalation. Subsequent
inference uses one bounded scope and has no full-page compatibility request.

## Typed record serialization

Serializable retained records use `BaseTypedRecord`, copied from the
ksdft2effmass typed-record strategy. The base declares `_mapping`/`_from_mapping`
and owns final `to_dict`, `from_dict`, `to_json`, and `from_json` boundaries without
inferred defaults. `SemanticTypedRecord` preserves that exact base boundary
while exposing public semantic mapping methods in domains that prohibit private
member behavior. `StrWireEnum` supplies explicit stable string mappings for
future ordinary Enum vocabularies without implicit `str` inheritance.
`LayoutAnnotationModelScope` round-trips byte-for-byte through these boundaries
and revalidates its derived identity on reconstruction.

## Strict typed parsing

`LayoutModelResponseParser` consumes one invocation. Both the actionizer and
`LayoutModelResponseParsingResult` use the same pure
`LayoutModelResponseInterpreter`, so direct result construction reconstructs
the only valid status, candidate, and limitation from the retained invocation
and exact raw bytes. The interpreter uses the shared strict bounded JSON parser,
so failed invocations, malformed UTF-8, duplicate fields, non-RFC constants,
non-finite numbers, excessive depth/items/strings, and trailing or non-JSON
output fail closed.

The model response has an exact field set:

- schema version and one closed annotation outcome;
- corrected regions with kinds, crop-local pixel boxes, and unique block
  indexes;
- directed reading-order edges using block indexes; and
- failure annotations using unique block, proposal, and corrected-region
  indexes.

Every array carries a scope-derived `maxItems` bound. Unknown, duplicate,
negative, or out-of-range indexes are rejected. Region indexes are resolved only
within the same response. The parser maps block and proposal aliases back to
native identities and crop-local boxes into full-page pixels before existing
annotation validation checks case identity, render bounds, duplicate use,
reading-order acyclicity, and outcome consistency.

A valid parse yields `LayoutModelAnnotationCandidate`. Unordered reference
arrays and annotation collections are normalized for candidate identity, while
the directed meaning of reading-order edges is preserved. Candidate identity
excludes invocation identity and response formatting, so it represents exact
semantic agreement across replicas. A failed parse yields
`LayoutModelAnnotationLimitation`; it never repairs or silently accepts the
response.

## Replication and agreement

`LayoutModelAnnotationResolutionPolicy` requires at least two invocations and at
least two agreeing valid candidates. `LayoutModelAnnotationResolutionRequest`
requires the exact configured replica count, canonical replica ordering,
distinct invocation identities, and identical case, scope, model resource,
prompt, temperature, and response limit. Replica seeds may differ while
remaining explicitly bound into each invocation request.

`LayoutModelAnnotationResolutionActionizer` is pure. It admits a candidate only
when:

1. the minimum valid response count is present;
2. every valid parsed response has the same candidate identity; and
3. the result can reconstruct the exact agreeing invocation set.

A valid conflicting response makes the case unresolved even when another group
meets the numeric threshold. Too few valid responses and conflicting valid
responses produce distinct explicit limitations. Rejected parsing evidence
remains available through the resolution request.

`ADMITTED` means admission into model-resolution evidence only. It does not mean
human affirmation, proposal acceptance, canonical layout authority, projection
eligibility, or publication authorization.

## Optional terminal human review

`LayoutHumanFinalReviewEvidence` has four explicit states:

- `NOT_HUMAN_REVIEWED` — no affirmation or rejection is implied;
- `AFFIRMED` — a named reviewer affirms the exact resolution;
- `CORRECTED` — a named reviewer appends a case-bound
  `LayoutAnnotationCollection` correction; and
- `REJECTED` — a named reviewer rejects the exact resolution.

Reviewed states require a bounded reviewer identity and review-protocol
identity. Correction evidence must be authored by the same reviewer, bind the
same case, and use the correction outcome. Affirmation and rejection cannot
carry correction evidence.

The record is immutable. A correction does not alter the raw response, parsed
candidate, replica evidence, or model resolution. Downstream policy chooses
whether any review state is eligible for later projection.

## Bounds and reconstruction

External text, counts, indexes, numbers, and response sizes are validated before
identity derivation. Derived identities use `init=False`. Direct construction
repeats all invariants. Candidate and resolution results retain their complete
requests, allowing reconstruction to reject substituted cases, prompts,
resources, replicas, candidates, or affected-invocation sets.

No generic metadata bag, vendor object, retry state, approval state, or
publication state enters these contracts. Parsing-result reconstruction rejects
a candidate or limitation classification substituted independently of the raw
response.
