# Public Ollama inference boundary

`projectkoios.llm.inference.ollama` is the provider boundary shared by callers
that need bounded local Ollama inference without importing ingestion-domain
objects. Its stable public API version is `1.0`, exposed as
`OLLAMA_INFERENCE_API_VERSION`.

The package owns:

- normalized loopback-only HTTP endpoints, direct transport, connected-peer
  verification, fixed API routes, and injectable `OllamaTransport` requests;
- connect/read timeouts and request, metadata-response, and inference-response
  byte bounds;
- immutable generation options and non-streaming chat request construction;
- strict duplicate-free, finite, bounded UTF-8 JSON parsing;
- exact runtime-version, model-name, digest, and capability preflight;
- exact model-name/digest postflight after every chat response;
- SHA-256 and byte-length identities for metadata, raw HTTP, and assistant text;
- complete/failed provider results and provider-neutral failure kinds.

It does not import `projectkoios.ingestion`, `DataObjectActionizer`, rendered
regions, source identities, or ingestion result types. It does not select or
encode images, author prompts or domain schemas, validate document coverage,
or create application cache/publication identities.

## Stable composition API

```python
from projectkoios.llm.inference.ollama import (
    OllamaChatMessage,
    OllamaInferenceClient,
    OllamaInferenceConfiguration,
    OllamaInferenceRequest,
)

configuration = OllamaInferenceConfiguration(
    endpoint="http://127.0.0.1:11434",
    model_name="explicit-local-model:tag",
    expected_model_digest="0123456789abcdef" * 4,
    expected_runtime_version="0.12.3",
    required_capabilities=("vision",),
)
request = OllamaInferenceRequest.create(
    messages=(
        OllamaChatMessage(
            role="user",
            content="Return the requested JSON object.",
            images=(already_base64_encoded_image,),
        ),
    ),
    response_format=application_owned_json_schema,
)
result = OllamaInferenceClient(configuration=configuration).infer(request)
```

Callers may inject an `OllamaTransport` implementation for tests. The concrete
`LoopbackOllamaHttpTransport` never consults proxy settings, follows redirects,
or permits non-loopback peers. Supported methods and routes are deliberately
closed to `GET`/`POST` and `/api/version`, `/api/tags`, `/api/show`, `/api/chat`.

A complete inference performs requests in this order:

1. `GET /api/version`;
2. `GET /api/tags`;
3. `POST /api/show`;
4. `POST /api/chat`;
5. `GET /api/tags`.

The successful result records limitation `non_atomic_tag_to_chat_binding`.
Ollama does not report the manifest digest that served a chat response, so the
two tag observations cannot be represented as an atomic proof. A postflight
change discards assistant content and returns a failed result.

## Versioning

API `1.0` includes the exported names listed by the package's `__all__`, the
closed enum values, validation guarantees, route/order guarantees, and the
meaning of result identities. Compatible additions may extend documentation or
add new names. A field removal, enum reinterpretation, weaker bound, changed
identity meaning, or changed verification guarantee requires a new API version
and an explicit caller migration; there are no compatibility aliases for
changed contract meanings.
