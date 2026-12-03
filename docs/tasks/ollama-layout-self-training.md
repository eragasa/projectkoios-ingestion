# Ollama-assisted layout annotation and self-training

## Owner

Project Koios Ingestion owns Ollama-assisted layout weak labels, later training,
and deterministic layout-algorithm updates.

## First tranche

Implement one concrete Ollama layout-annotation actionizer that:

- implements the existing `LayoutAnnotationModelActionizer` port;
- consumes the existing `LayoutAnnotationModelRequest` prompt, response schema,
  resource identity, invocation configuration, and image reference;
- resolves exact image bytes through an injected resolver;
- delegates provider execution to the generic `OllamaInferenceClient` through
  an injected fakeable transport;
- maps exact provider and input failures into
  `LayoutAnnotationModelInvocationResult`; and
- is covered by deterministic fake-transport tests.

Do not reuse the transcription-only `OllamaMultimodalRegionProcessor`. Do not
call a real Ollama instance, construct the Garrigue case, admit
`automated_unreviewed` resolution, run replicas, or train a model in this
tranche.

## Validation and delivery

Run focused tests plus repository lint/type checks appropriate to changed
files. Commit and push the validated task and adapter, retaining the exact
Bootstrap task-context pointer, commit, tree, and test results.

## Later tranches

Construct the Garrigue review case, run bounded replicas, parse and resolve the
model outputs, admit automated-unreviewed weak labels, bootstrap training, and
feed validated deterministic algorithm updates back into Ingestion.
