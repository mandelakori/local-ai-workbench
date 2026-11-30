# Frozen laptop inference settings

The `low-memory` profile uses the instruction-tuned `Qwen/Qwen3.5-9B` checkpoint, quantized by LM Studio Community with llama.cpp `b8185`. The exact deployed artifact is `Qwen3.5-9B-Q4_K_M.gguf` at publisher revision `d9006465af6fc714af653e381fbfa55ead5af84b`. It is 5,627,044,256 bytes with SHA-256 `cd76ec205963b3b33350093e6904d9de16c4e666fd104e1f632d25c7f15f2a13`. The local file reports architecture `qwen35`, GGUF version 3, 427 tensors, and quantization format version 2. The profile loads text weights and has no vision projector. [Publisher model card](https://huggingface.co/lmstudio-community/Qwen3.5-9B-GGUF) · [Pinned GGUF](https://huggingface.co/lmstudio-community/Qwen3.5-9B-GGUF/blob/d9006465af6fc714af653e381fbfa55ead5af84b/Qwen3.5-9B-Q4_K_M.gguf)

The server binary is the existing Windows CUDA build of llama.cpp `b11554` at `966baae76`. The manager passes `GGML_CUDA_NO_PINNED=1` to the process. The effective arguments below omit only the full path to the executable. `<workbench>` is the install directory. [llama.cpp release](https://github.com/ggml-org/llama.cpp/releases/tag/b11554)

```text
-ngl 99 --n-cpu-moe 0 --device CUDA0 -fa on
-ctk q8_0 -ctv q8_0 -t 8 -tb 8 -b 512 -ub 256
--jinja --load-mode mmap --cache-ram 0 -n 8192 --reasoning-budget 2048
--temp 0.6 --top-p 0.95 --top-k 20 --min-p 0 --repeat-penalty 1.0
--chat-template-kwargs {"enable_thinking":false} --sleep-idle-seconds 600
-m <workbench>\.runtime\models\Qwen3.5-9B-Q4_K_M.gguf
--alias local-qwen --host 127.0.0.1 --port 8080
-c 32768 -np 1 --offline --fit off --metrics
```

These settings give the manager one 32,768-token slot, Q8 key and value caches, Flash Attention, memory-mapped model loading, and a 600-second idle timeout. Thinking is disabled in the default template arguments. A request can supply its own supported sampling and thinking parameters. The separate autocomplete process stays on CPU with two generation threads, two batch threads, and port 8083.
