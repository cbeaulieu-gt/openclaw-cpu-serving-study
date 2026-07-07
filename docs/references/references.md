# References

This file is the append-only record of external sources cited in project decisions. See `CLAUDE.md` for the rules. Each entry has a stable `R-NNN` ID; decisions in `docs/references/decisions.md` link to references by ID (e.g. `[R-003]`).

---

<!--
## R-NNN — <short title>

- **URL:**
- **Retrieved:** YYYY-MM-DD
- **Type:** PDF | GitHub | HuggingFace | PyPI | Docker Hub | GHCR | Web docs | Blog | Other
- **Key finding:** <summary>
- **Relevant quote:** <verbatim, required for mutable sources with load-bearing findings>
-->

## R-001 — Original problem framing (not included in this public repo)

- **URL:** n/a — the original problem-framing document was a private, repo-local file and has been removed from this public copy of the project
- **Retrieved:** 2026-04-23 (file mtime, prior to removal)
- **Type:** PDF (no longer present)
- **Key finding:** The removed document specified two concrete artifacts to work with — a named open-source coding-agent project and a named small language model — and asked for a working local setup, a baseline measurement, and a series of speed-focused optimization passes on top of it. Its visible text used placeholder URLs (`<open-claw-repo>`, `<open-claw-image>`) rather than real links, but page 1 carried embedded PDF hyperlink annotations that resolved to the actual targets: `https://github.com/openclaw/openclaw` (anchored on the text "open-claw") and `https://huggingface.co/Qwen/Qwen3.5-0.8B` (anchored on "Qwen 3.5 0.8B"). Default `pdftotext` extraction drops these annotations; recovering them requires a PDF library that exposes `/Annots` → `/Link` → `/A` → `/URI` (e.g. `pypdf`).
- **Relevant quote:** Not reproduced — the source document was confidential and has been removed from this public repository. (See the paraphrased Key finding above for its substance.)

---

## R-002 — openclaw/openclaw GitHub repository (the project's target)

- **URL:** https://github.com/openclaw/openclaw
- **Retrieved:** 2026-04-24
- **Type:** GitHub
- **Key finding:** Public, MIT-licensed, owned by the `openclaw` organization. Primary language **TypeScript** (not Python). README self-describes as *"a personal AI assistant you run on your own devices"* supporting 20+ messaging channels (WhatsApp/Slack/Discord/iMessage/etc.), voice, and a live Canvas — a messaging-assistant platform, not a narrowly-scoped coding agent. Repo ships multiple Dockerfiles (`Dockerfile`, `Dockerfile.sandbox`, `Dockerfile.sandbox-browser`, `Dockerfile.sandbox-common`), `docker-compose.yml`, and `docker-setup.sh`. Release velocity is high — `v2026.4.23` shipped 2026-04-24 (same day we checked). Contains `pyproject.toml` but no `requirements.txt`; the brief's literal `pip install -r requirements.txt` step does not work against this repo.
- **Relevant quote:** README: *"OpenClaw is a personal AI assistant you run on your own devices. It answers you on the channels you already use. It can speak and listen on macOS/iOS/Android, and can render a live Canvas you control."* Also: *"Docker is the default sandbox backend."* Install instruction: *"`npm install -g openclaw@latest` / `openclaw onboard --install-daemon`"*.

---

## R-003 — Qwen/Qwen3.5-0.8B HuggingFace model card (the project's target model)

- **URL:** https://huggingface.co/Qwen/Qwen3.5-0.8B
- **Retrieved:** 2026-04-24
- **Type:** HuggingFace
- **Key finding:** Model exists and is the target identified via hyperlink in the original problem framing (see R-001). 800M parameters, Apache 2.0 license, post-trained Instruct variant, hybrid Gated DeltaNet + sparse MoE architecture (24 layers, hidden-dim 1024). **Multimodal** — includes a vision encoder not needed for a coding-agent workload (potential optimization target: text-only quantizations to strip vision weights). Native 262k context length. Released **February 2026** — after my training-data cutoff, which is why an earlier claim that the model "did not exist" was wrong. 95+ community quantizations available via llama.cpp / LM Studio / Ollama / Jan.
- **Relevant quote:** Model card: hybrid architecture *"6 × [3 × (Gated DeltaNet → FFN) → 1 × (Gated Attention → FFN)]"*. Non-thinking mode default; thinking mode available via `enable_thinking: True`.

---

## R-004 — PyPI `openclaw` package (unrelated same-name project, discarded)

- **URL:** https://pypi.org/pypi/openclaw/json (raw metadata)
- **Retrieved:** 2026-04-24
- **Type:** PyPI
- **Key finding:** A real Python agent-orchestration framework published at PyPI v2026.3.20 by maintainer `markolofsen`. Source repo is `github.com/commandoperator/cmdop-sdk` (**not** `openclaw/openclaw`). Depends on the `cmdop` package (`requires_dist: ['cmdop', 'pydantic>=2.0']`). Project description positions it against LangChain/CrewAI/AutoGen/Semantic Kernel as an agent-framework competitor. **This is a different project that shares the "openclaw" name with the project's linked target (R-002)** — different GitHub org, different website (cmdop.com vs. openclaw.ai), different product category (server-ops agent framework vs. personal messaging assistant). Initially mischaracterized as a "CMDOP plugin" — correction: it is its own branded product that happens to share infrastructure with CMDOP. Discarded as the project's target on the strength of R-001's hyperlink evidence pointing to `openclaw/openclaw`.
- **Relevant quote:** PyPI summary: *"OpenClaw — open-source agent orchestration plugin for CMDOP"*. Description: *"OpenClaw delivers an extensible automation framework for open-source agent orchestration and an AI plugin system in Python. Unlike LangChain, CrewAI, AutoGen, and Semantic Kernel, OpenClaw prioritizes modularity."* Project URLs: `Homepage: cmdop.com`, `Repository: github.com/commandoperator/cmdop-sdk`.

---

## R-005 — CMDOP product homepage (context for R-004's provenance)

- **URL:** https://cmdop.com
- **Retrieved:** 2026-04-24
- **Type:** Web docs
- **Key finding:** CMDOP is an infrastructure-management product ("AI agent that runs your servers") for server access, log analysis, deployment automation. Operates as a cloud-relay system: `Your Code ── Cloud Relay ── Agent (on server)`. Contains zero references to `openclaw.ai` or the `openclaw/openclaw` GitHub project. This page corroborates that PyPI `openclaw` (R-004) belongs to a project ecosystem entirely separate from the project's linked target (R-002).
- **Relevant quote:** Homepage tagline: *"Your OS. Online."* Product description: *"Full access to your machines from anywhere. Not files — the whole system."*

---

## R-006 — openclaw Docker install docs (prebuilt images on GHCR)

- **URL:** https://docs.openclaw.ai/install/docker
- **Retrieved:** 2026-04-24
- **Type:** Web docs
- **Key finding:** Pre-built openclaw Docker images are published at **GitHub Container Registry**, not Docker Hub. Tag format includes `main`, `latest`, and versioned tags like `2026.2.26`. Install flow is a `./scripts/docker/setup.sh` script that either builds locally (default) or consumes a pre-built image when the `OPENCLAW_IMAGE` env var is set. Docker Hub equivalent (`hub.docker.com/r/openclaw/openclaw`) returns 404 — GHCR is the canonical registry. This finding removes the "must build from source" concern and establishes the pull-vs-build choice for D-008.
- **Relevant quote:** *"Pre-built images are published at the GitHub Container Registry."* Usage: *"export OPENCLAW_IMAGE='ghcr.io/openclaw/openclaw:latest'"*.

---

## R-007 — openclaw Models concept docs (local model / custom baseUrl support)

- **URL:** https://docs.openclaw.ai/concepts/models
- **Retrieved:** 2026-04-24
- **Type:** Web docs
- **Key finding:** openclaw supports local and custom model providers as a first-class feature. The CLI exposes `openclaw models list --local` to filter local-only providers. Custom providers with configurable `baseUrl` fields are written into `models.json` under `models.providers`. The `/model status` command reports the configured provider's `baseUrl`. This confirms that pointing openclaw at a local Qwen3.5-0.8B endpoint (via llama.cpp server or Ollama exposing an OpenAI-compatible `/v1` URL) is supported via *runtime config* and does not require rebuilding the image — a prerequisite for the Docker-image-based bring-up in D-008.
- **Relevant quote:** *"`openclaw models list --local` filters for local providers only."* and *"Custom providers in `models.providers` are written into `models.json`."*

---

## R-008 — openclaw Skills docs (runtime extensibility, volume-mountable)

- **URL:** https://docs.openclaw.ai/tools/skills
- **Retrieved:** 2026-04-24
- **Type:** Web docs
- **Key finding:** Skills are openclaw's runtime extension mechanism. They load from multiple locations (`~/.openclaw/skills`, `<workspace>/skills`, `~/.agents/skills`, plus bundled/managed skills), and the Gateway hot-reloads when `SKILL.md` files change. Skills can be added to the prebuilt Docker image by mounting these directories as volumes — no rebuild required. Skills influence behavior via prompt injection and tool exposure but **cannot modify the agent's round-trip logic, caching, or tool-parallelism** — those require editing openclaw's TypeScript source. This delineates which Phase 2 optimizations are achievable on the prebuilt image (prompt/context, skills-mediated tool changes) vs. which require a rebuild (core agent-loop changes).
- **Relevant quote:** *"OpenClaw uses AgentSkills-compatible skill folders to teach the agent how to use tools."* and *"OpenClaw watches skill folders and bumps the skills snapshot when SKILL.md files change."* and *"Modifying round-trip logic, caching, or parallel execution requires editing OpenClaw's TypeScript source directly."*

---

## R-009 — openclaw Architecture concept docs (agent-loop customization boundary)

- **URL:** https://docs.openclaw.ai/concepts/architecture
- **Retrieved:** 2026-04-24
- **Type:** Web docs
- **Key finding:** The Gateway is a control-plane / protocol layer (sessions, channels, events, WebSocket protocol). LLM invocation happens separately; specifics of the agent loop (round-trip count, caching, tool-call parallelism) are documented in a companion `/concepts/agent-loop` page not yet retrieved. This establishes that optimization categories from the brief split cleanly: model-layer optimizations (quantization, inference engine, hardware tuning) live outside openclaw entirely and are image-agnostic; agent-layer optimizations (prompt/context) are partly config-driven via Skills (R-008); core agent-loop changes require source edits. Supports the pivot-trigger clause in D-008.
- **Relevant quote:** Gateway role: *"Maintains provider connections. Exposes a typed WS API (requests, responses, server-push events)."*

---

## R-010 — llama.cpp and `llama-server` (the inference engine and its OpenAI-compatible comm layer)

- **URL:** https://github.com/ggml-org/llama.cpp (repo) and https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md (server docs)
- **Retrieved:** 2026-04-24
- **Type:** GitHub
- **Key finding:** `llama.cpp` is the MIT-licensed C/C++ LLM inference engine (owner `ggml-org`, 106k+ stars, last push 2026-04-24 — very active). It ships a built-in HTTP server binary named **`llama-server`** that exposes an **OpenAI-compatible API** (`/v1/chat/completions`, `/v1/completions`, embeddings, etc.) on `127.0.0.1:8080` by default and consumes **GGUF** model files directly (`./llama-server -m models/<model>.gguf`). This is the load-bearing comm layer between our Docker-hosted openclaw instance and the Qwen3.5-0.8B model weights — openclaw's `models.providers` custom-baseUrl (R-007) points at this server's `/v1` URL (`host.docker.internal:8080/v1` from inside the container). Its CPU-tuning flags are the direct levers for the brief's "hardware-specific tuning" optimization category: `-t/--threads`, `-tb/--threads-batch`, `-b/--batch-size`, `-ub/--ubatch-size`, `--mmap`/`--no-mmap`, `-c/--ctx-size`. It is also the tool that loads whichever **quantization** we choose (Q4_K_M, Q5_K_M, Q8_0, etc.), making it the concrete touchpoint for two of the four image-agnostic optimization categories in D-008.
- **Relevant quote:** Server README: *"Set of LLM REST APIs and a web UI to interact with llama.cpp"* with *"OpenAI API compatible chat completions, responses, and embeddings routes."* Quick-start: *"by default listens on `127.0.0.1:8080`"*. Example: *"`./llama-server -m models/7B/ggml-model.gguf`"*. Tuning flags quoted verbatim above.

---

## R-011 — HuggingFace Transformers quantization methods overview (cross-method support matrix)

- **URL:** https://huggingface.co/docs/transformers/main/en/quantization/overview
- **Retrieved:** 2026-04-24
- **Type:** Web docs
- **Key finding:** Authoritative side-by-side comparison of 19+ quantization methods used in the HuggingFace ecosystem, with explicit support flags for each hardware target (CPU / CUDA GPU / ROCm GPU / Metal / Intel GPU) and each feature (on-the-fly quantization, PEFT fine-tuning, torch.compile, etc.). For our three methods of interest the table shows: **GGUF / GGML (llama.cpp)** — CPU 🟢, CUDA 🟢, Metal 🟢, Intel GPU 🟢; **AWQ** — CPU 🟢, CUDA 🟢, ROCm 🟢, Intel GPU 🟢 (but library pointer is `casper-hansen/AutoAWQ`, the HF-integrated PyTorch wrapper, not the original CUDA-kernel implementation); **GPT-QModel (the maintained GPTQ lineage)** — CPU 🟢, CUDA 🟢, ROCm 🟢, Metal 🟢. **The key nuance this table surfaces**: all three methods have CPU support flags, but the libraries that provide those CPU paths are ecosystem-specific — GGUF via llama.cpp (C++, CPU-native), AWQ via AutoAWQ+Transformers (Python/PyTorch), GPTQ via GPTQModel+Transformers (Python/PyTorch). So the quant-method choice is inseparable from the inference-engine choice, which is what D-011 documents.
- **Relevant quote:** *"Transformers supports many quantization methods, each with their pros and cons, so you can pick the best one for your specific use case."* GGUF row library pointer: *"https://github.com/ggerganov/llama.cpp"*. AWQ row library pointer: *"https://github.com/casper-hansen/AutoAWQ"*. GPTQ (GPT-QModel) row library pointer: *"https://github.com/ModelCloud/GPTQModel"*.

---

## R-012 — AWQ reference implementation (`mit-han-lab/llm-awq`, MLSys 2024 Best Paper)

- **URL:** https://github.com/mit-han-lab/llm-awq
- **Retrieved:** 2026-04-24
- **Type:** GitHub
- **Key finding:** The original AWQ implementation from the MIT HAN Lab (won MLSys 2024 Best Paper). README explicitly lists *"Efficient CUDA kernel implementation for fast inference"* as a top-level feature. Demo benchmarks quoted in the README are all on GPU/accelerator hardware: **"TinyChat with LLaMA-3-8b on RTX 4090 (2.7x faster than FP16)"**, **"TinyChat with LLaMA-3-8b on Jetson Orin (2.9x faster than FP16)"**. Dependencies and kernel implementations target CUDA. A separate HuggingFace-integrated fork exists (`casper-hansen/AutoAWQ`, see R-011) that wraps the algorithm for use through HF Transformers on CPU, but this is a Python-level PyTorch path, not the optimized kernels. Establishes that AWQ is GPU-first in its canonical form; CPU paths exist only through secondary PyTorch wrappers — confirming the experimental-design argument in D-011 that choosing AWQ on CPU means also switching inference engines to PyTorch.
- **Relevant quote:** From README: *"AWQ: Activation-aware Weight Quantization for LLM Compression and Acceleration."* Features list: *"Efficient CUDA kernel implementation for fast inference (support context and decoding stage)"*. Benchmark example: *"TinyChat with LLaMA-3-8b on RTX 4090: W4A16 is 2.7x faster than FP16"*. The `mit-han-lab/llm-awq` project repo description: *"[MLSys 2024 Best Paper Award] AWQ: Activation-aware Weight Quantization for LLM Compression and Acceleration."*

---

## R-013 — GPTQ reference implementation (`IST-DASLab/gptq`, ICLR 2023)

- **URL:** https://github.com/IST-DASLab/gptq
- **Retrieved:** 2026-04-24
- **Type:** GitHub
- **Key finding:** The original GPTQ implementation from IST-DASLab (ICLR 2023). README lists *"A 3-bit quantized matrix full-precision vector product CUDA kernel"* as a core feature. Dependencies: PyTorch on CUDA 11.4 explicitly noted — *"setup for compiling PyTorch CUDA extensions ... tested on CUDA 11.4"*. Experimental hardware: *"All experiments were run on a single 80GB NVIDIA A100."* Like AWQ, GPTQ does have a CPU path through downstream HuggingFace integrations (`ModelCloud/GPTQModel`, see R-011) and AutoGPTQ, but these are PyTorch wrappers, not the optimized CUDA kernels. Confirms the experimental-design argument in D-011 for GPTQ the same way R-012 confirms it for AWQ.
- **Relevant quote:** Repo description: *"Code for the ICLR 2023 paper 'GPTQ: Accurate Post-training Quantization of Generative Pretrained Transformers'."* Features: *"A 3-bit quantized matrix full-precision vector product CUDA kernel: `quant_cuda_kernel.cu`, `quant_cuda.cpp`, `setup_cuda.py`"*. Dependencies: *"(to run 3-bit kernels: setup for compiling PyTorch CUDA extensions ... tested on CUDA 11.4)"*. Experimental setup: *"All experiments were run on a single 80GB NVIDIA A100. However, most experiments will work on a GPU with a lot less memory as well."*

---

## R-014 — ZDNET 2026 article on PC/Mac RAM standards (consumer hardware ceiling)

- **URL:** https://www.zdnet.com/article/how-much-ram-pc-mac-2026/
- **Retrieved:** 2026-04-24 (verbatim text supplied by the user; Claude Code's WebFetch is blocked from `zdnet.com`)
- **Type:** Web article
- **Key finding:** Establishes 16 GB as the current consumer-PC/laptop RAM standard for 2026, used as the reference target for our "consumer laptop, no GPU" deployment ceiling assumed for this project. Used to anchor D-012's context-size budget calculation: if 16 GB is the target consumer system, our model + KV cache + workspace + Docker container must fit comfortably within that ceiling, leaving headroom for the OS and typical user processes (browser, IDE, etc.). This grounds the context-window choice in real-world deployment expectations rather than the developer's local hardware (a 64 GB workstation in this case).
- **Relevant quote:** ZDNET's key takeaways (verbatim, transcribed by the user): *"RAM allows computers to run fast and optimally. 16GB is now the standard for PCs and laptops. Heavy users may need more RAM. Know when to upgrade."*

---

## R-015 — Qwen/Qwen3.5-0.8B at pinned revision 2fc06364 (D-014 source weights)

- **URL:** https://huggingface.co/Qwen/Qwen3.5-0.8B/tree/2fc06364715b967f1860aea9cf38778875588b17
- **Retrieved:** 2026-04-25
- **Type:** HuggingFace
- **Key finding:** Specific HF git revision `2fc06364715b967f1860aea9cf38778875588b17` resolved at download time by `hf download Qwen/Qwen3.5-0.8B` and used as the source weights for the D-014 GGUF ladder build. This is the reproducibility pin for the source side of the conversion: anyone re-running `scripts/build-gguf-ladder.ps1` against this exact revision should produce GGUFs with the SHA256s recorded in `.models/qwen3.5-0.8b-gguf/sha256-manifest.txt` (assuming bitwise determinism in the convert + quantize chain at llama.cpp tag b8922). If HF main moves to a newer commit, our script will pull the newer snapshot and produce different SHA256s — pinning the revision explicitly via `--revision` is a possible future hardening, deferred for now per the project's "keep items low" Phase 2 budget. Revision SHA recovered from `.cache/huggingface/download/<file>.metadata` files (line 1 of each, identical across all files in the snapshot) — `hf download` does not log the revision in stdout when run with default verbosity. R-003 references the model's general HF page; this entry pins the specific revision used.
- **Relevant quote:** Cache metadata file format (3 lines per file): line 1 = HF git commit SHA (snapshot revision), line 2 = per-file content hash (git blob SHA-1 for text, SHA256 for LFS like `model.safetensors-00001-of-00001.safetensors`), line 3 = Unix epoch download timestamp.

---

## R-016 — openclaw gateway/local-models docs (custom OpenAI-compatible provider schema)

- **URL:** https://docs.openclaw.ai/gateway/local-models
- **Retrieved:** 2026-04-25
- **Type:** Web docs
- **Key finding:** Source for the `models.providers` schema used in `configs/openclaw.json` for the D-015 smoke-test config. Documents the generic OpenAI-compatible provider shape: `baseUrl` (must include `/v1` suffix), `apiKey` (required, dummy value `"sk-local"` documented), `api` (`"openai-completions"` or `"openai-responses"`), per-model definition with `id`, `name`, `reasoning`, `input`, `cost`, `contextWindow`, `maxTokens`, and optional `compat` overrides (`requiresStringContent`, `supportsTools`). Also confirms that "vLLM, LiteLLM, OAI-proxy, or custom gateways work if they expose an OpenAI-style /v1 endpoint" — placing llama.cpp's `llama-server` squarely in the supported set. R-007 references the higher-level `/concepts/models` page; R-016 pins the schema-detail page used to write the actual config we tested.
- **Relevant quote:** Sample config (verbatim from docs): *"baseUrl: 'http://127.0.0.1:8000/v1'", "apiKey: 'sk-local'", "api: 'openai-responses'"*. Quote on `/v1` suffix: *"vLLM, LiteLLM, OAI-proxy, or custom gateways work if they expose an OpenAI-style `/v1` endpoint."* Compatibility flags: *"compat.requiresStringContent: true (for servers accepting only string messages[].content); compat.supportsTools: false (for backends unstable with tool schemas)."*

---

## R-017 — openclaw Thinking levels docs (`thinkingDefault` and `reasoningDefault` semantics)

- **URL:** https://docs.openclaw.ai/tools/thinking
- **Retrieved:** 2026-04-25
- **Type:** Web docs
- **Key finding:** Documents openclaw's two agent-level thinking controls used by D-016. **`thinkingDefault`** (per-agent and global default via `agents.defaults.thinkingDefault`) accepts `off | minimal | low | medium | high | xhigh | adaptive | max`, mapped to provider budget hints aliased as: `minimal` = "think", `low` = "think hard", `medium` = "think harder", `high` = "ultrathink (max budget)", `xhigh` = "ultrathink+ (GPT-5.2+ / Codex / Claude Opus 4.7)", `adaptive` = "provider-managed adaptive thinking", `max` = "provider max reasoning". **`reasoningDefault`** (`on | off | stream`) is independent of `thinkingDefault` and controls **visibility** of reasoning traces in the response: `on` surfaces reasoning as a separate "Reasoning:"-prefixed message; `stream` (Telegram only) streams reasoning into a draft bubble. The page documents these for native-reasoning providers (Anthropic / GPT-5+ Codex / Gemini); the wire-level pass-through behavior for OpenAI-compatible custom endpoints (e.g. llama-server) is **not documented** and is the open question filed in D-016's "future investigation" section and the mandatory revisit on first baseline run.
- **Relevant quote:** Levels list verbatim: *"Levels (aliases): `off | minimal | low | medium | high | xhigh | adaptive | max`"*. Reasoning visibility: *"When enabled, reasoning is sent as a separate message prefixed with 'Reasoning:'"*. Stream-mode (Telegram-only): *"`stream` (Telegram only): streams reasoning into the Telegram draft bubble while the reply is generating, then sends the final answer without reasoning."*

---

## R-018 — openclaw Model providers docs (`reasoning` field is a capability declaration)

- **URL:** https://docs.openclaw.ai/concepts/model-providers
- **Retrieved:** 2026-04-25
- **Type:** Web docs
- **Key finding:** Resolves the load-bearing ambiguity behind D-016: the per-model `reasoning: true/false` field is a **capability declaration** ("does this model support reasoning?"), not a runtime toggle. For custom providers whose model entries omit the field, openclaw defaults to `reasoning: false`. The runtime on/off behavior for thinking is controlled separately at the agent layer via `thinkingDefault` (R-017), and visibility separately via `reasoningDefault` (R-017). The page lists `reasoning` alongside `contextWindow` and `maxTokens` as immutable model properties, supporting the "capability declaration" interpretation. **Critical implication for D-016:** our previous `openclaw.json` value `reasoning: false` was openclaw's silent default for an unrecognized model, not an active "thinking off" choice — because the `reasoning` flag does not actually suppress trace emission. A model that emits `<think>...</think>` (like Qwen3.5-0.8B with chat-template default on) will continue emitting them regardless of this flag's value; the flag only affects whether openclaw parses those blocks as reasoning content vs treating them as raw response text. Setting `reasoning: true` correctly aligns the parsing layer with the model's actual behavior.
- **Relevant quote:** Default behavior for custom providers: *"For custom providers, `reasoning`, `input`, `cost`, `contextWindow`, and `maxTokens` are optional. When omitted, OpenClaw defaults to: `reasoning: false`."* Field semantics: the page does not explicitly state "capability declaration" verbatim, but lists `reasoning` alongside other immutable properties (`contextWindow`, `maxTokens`) and provides no documentation suggesting it acts as a runtime suppression toggle — interpretation logged in this entry's Key finding is based on the absence of any contrary documentation and the field's structural placement.
