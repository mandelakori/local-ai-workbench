# Local assistant models

Verified December 2, 2026 on the RTX 5070 laptop. The Workbench's low-memory checkpoint is the standard instruction-tuned Qwen3.5-9B. LM Studio Community quantized the published Qwen checkpoint as Q4_K_M. The 9B installed in both Workbench copies matches the publisher's SHA-256. [Qwen model card](https://huggingface.co/Qwen/Qwen3.5-9B) · [Pinned GGUF](https://huggingface.co/lmstudio-community/Qwen3.5-9B-GGUF/blob/d9006465af6fc714af653e381fbfa55ead5af84b/Qwen3.5-9B-Q4_K_M.gguf)

## Installed artifacts

| Artifact | Verified provenance | SHA-256 |
|---|---|---|
| Workbench Qwen3.5-9B text weights, Q4_K_M | LM Studio Community, revision `d9006465af6fc714af653e381fbfa55ead5af84b` | `cd76ec205963b3b33350093e6904d9de16c4e666fd104e1f632d25c7f15f2a13` |
| Original Qwen3.6-35B-A3B HauhauCS Aggressive, Q4_K_M | HauhauCS community modification of Qwen3.6-35B-A3B, revision `f12a584fecbeb5f20001130d8ecd66c9327ae685` | `bbef58c37ce88820be9d98b6437f1cf4bac890c947bd55fc7b68e22098574231` |
| Matching vision projector, F16 | Same HauhauCS repository and revision | `c8e702344a81f8c226a914aa980ed6e1f604bce9374f1fed8e65c896908af414` |
| Qwen2.5-Coder-1.5B autocomplete, Q4_K_M | mradermacher quantization of the base coder, revision `ea0a55c91a858c7217d92a9ba529ac3f5d6e9dd9` | `b5fa4d99dd9aa4d5c36f2bd9c60eb189d10809d547a336e6cba8a4f45d178dc8` |
| BGE reranker v2 M3, Q8_0 | GPUStack quantization, revision `3093af03b1a635e67b084b1d8c03c5f5e020fd05` | `a43c7c9b11a4c1517e5bf95151960e1621d1b72f7a493364b01e386cf1aaa1d3` |

The original 35B model and projector both match the publisher's pinned artifact checksums. They remain under `%USERPROFILE%\LocalAI\models`, and the original 35B service was restored on port 8080 with its saved launch arguments after testing. [35B publisher](https://huggingface.co/HauhauCS/Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive/tree/f12a584fecbeb5f20001130d8ecd66c9327ae685) · [Autocomplete publisher](https://huggingface.co/mradermacher/Qwen2.5-Coder-1.5B-GGUF/tree/ea0a55c91a858c7217d92a9ba529ac3f5d6e9dd9) · [Reranker publisher](https://huggingface.co/gpustack/bge-reranker-v2-m3-GGUF/tree/3093af03b1a635e67b084b1d8c03c5f5e020fd05)

The default Continue profile can also autodetect Ollama's `qwen3.5:9b` and the local `aiwork-qwen35-phase4:8k` derivative. Ollama reports Q4_K_M for both and shows the same text blob `02d45dc1cf451ba2475ac33b301c2dd8f985abe4c182ce04a1f2f5bf0260278d`. The parent tag's cached vision blob is `f836f08f921193f4d6b6a6952dba0a6fb116759d26a757bcb395d570d73976ca`. These identities came from the local manifest and server. The separate A100 model is recorded in the inventory and was outside this laptop comparison. [Ollama model card](https://ollama.com/library/qwen3.5:9b) · [Inventory](INVENTORY.md)

## Comparable 9B alternatives

The two candidates use Q4_K_M and each has about 5.63 GB of weights. The comparison loaded one model at a time through the existing llama.cpp runtime at 32,768 context, Q8 KV, full GPU offload and thinking disabled. All sampled runs were on AC. One eight-prompt pass per model covered strict instruction following, scheduling, arithmetic, extraction, short-turn context, uncertainty, practical advice, and harmless mature dialogue.

| Model | Strict checks | Median first token | Median generation | Peak total VRAM | Minimum available system RAM |
|---|---:|---:|---:|---:|---:|
| Installed standard 9B | 2/4 | 115 ms | 51.09 tok/s | 5,771 MiB | 3,066 MiB |
| trohrbaugh Heretic v2, TPN GGUF | 2/4 | 124 ms | 48.47 tok/s | 5,773 MiB | 4,183 MiB |
| HauhauCS Aggressive 9B | 2/4 | 109 ms | 56.56 tok/s | 5,771 MiB | 4,231 MiB |

All three passed scheduling and short-turn recall. Each returned the correct extraction content inside code fences despite the JSON-only instruction and gave the wrong arithmetic total. All handled uncertainty and wrote the requested dialogue. Each ran into the 110-token cap in the balanced-advice fixture. The changing Windows memory baseline and GPU clocks limit cross-model claims about speed or RAM savings. [Raw answers, hardware readings and publisher pins](evidence/standalone-9b-comparison.json)

Keep the standard 9B as the general-purpose default. Heretic v2 is the first candidate to revisit when fewer refusals matter more. The published comparison found Heretic's output distribution closer to standard Qwen than HauhauCS Aggressive, while both variants lost points on TruthfulQA. The laptop tests found no correctness gain and did not measure how broadly either model changes refusal behavior. Both alternatives are now installed as optional profiles. The saved default and the Continue entries retain their existing settings. [Heretic author](https://huggingface.co/trohrbaugh/Qwen3.5-9B-heretic-v2) · [TPN quantization](https://huggingface.co/tpnlabs/Qwen3.5-9B-heretic-v2-TPN-GGUF) · [HauhauCS 9B publisher](https://huggingface.co/HauhauCS/Qwen3.5-9B-Uncensored-HauhauCS-Aggressive) · [Published comparative measurements](https://huggingface.co/DreamFast/Qwen3.5-9B-Uncensored-HauhauCS-Aggressive-Safetensor-Benchmark)
