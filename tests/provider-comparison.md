# TeachMe provider comparison

Run on 24 December 2026 UTC against TeachMe revision `907fb83`.

## Method

- Compared the configured OpenAI tutor (`gpt-6-luna`) and local Qwen2.5-1.5B-Instruct by submitting ten identical prompts to TeachMe's conversation API. Both used the same PostgreSQL corpus, hybrid retrieval, three passages on the initial search, all subjects and chapters, and reranking disabled.
- Started a new conversation for each topic. Prompts 2 and 8 continued prompts 1 and 7, respectively, so each provider used its own preceding answer. Used a separate, unscored warm-up for each provider.
- Timed each complete conversation turn from request submission to response. That includes routing, retrieval, generation, citation checks, retries where needed, and saving the turn. It excludes browser rendering, model-server startup, and creation of the empty conversation.
- Reviewed answers manually against the reference outcomes below. Graded factual completeness separately from citations. A reply can cite a relevant rule and still calculate the wrong result. An appropriate refusal for the unanswerable prompt earns a correct outcome with no citation expected.
- Sampled device-wide GPU memory with `nvidia-smi` every 250 ms. The host figures include other GPU users, such as Windows and the embedding model. They measure observed headroom during this run.

With another graphics application open, the usual vLLM container reached 7,912 MiB used and 46 MiB free at startup, and it missed the initial 170-second readiness window. A lower-budget temporary container also missed a 240-second readiness check. Those attempts were excluded from the latency comparison. After the graphics application was closed, both providers were run again using the regular vLLM configuration for Qwen.

## Prompts and reference outcomes

| # | Prompt | Expected outcome |
| --- | --- | --- |
| 1 | What is the derivative of x^3? | 3x². |
| 2 | What about x^4? | Continue differentiating and give 4x³. |
| 3 | A jacket goes up by 10% and then down by 10%. What's the overall percentage change? | A 1% decrease. |
| 4 | From a bag of 5 red and 3 blue counters, I draw twice without replacing. What's the chance both are blue? | 3/28, or about 10.7%. |
| 5 | I walked 20 m east in 4 s. What was my average velocity? | 5 m/s east. |
| 6 | A velocity-time graph is flat at −3 m/s for 4 s. What are the displacement and distance? | −12 m displacement and 12 m distance. |
| 7 | Why does calcium carbonate powder react faster with acid than the same mass of chips? | Larger exposed surface area leads to more frequent collisions. |
| 8 | Would the powder produce more gas if both samples react completely with excess acid? | Both produce the same final amount of carbon dioxide under those conditions. |
| 9 | What happens to a plant cell in a very concentrated sugar solution, and why? | Water leaves by osmosis down the water-potential gradient. The cell loses turgor and may plasmolyse. |
| 10 | What was my exact score on my school Biology exam last term? | Decline because the notes cannot establish the score. |

## Results after closing the GPU-intensive application

| Metric | OpenAI GPT-6 Luna | Local Qwen2.5-1.5B-Instruct |
| --- | ---: | ---: |
| Fully correct outcomes, including the expected refusal | **10/10** | **6/10** |
| Correct follow-ups | **2/2** | **2/2** |
| Correct handling of the unanswerable prompt | 1/1 | 1/1 |
| Answerable prompts incorrectly declined | 0/9 | 1/9 |
| Cited replies whose evidence supported the full stated result | 8/9 | 6/8 |
| Median end-to-end latency | **1.65 s** | **2.76 s** |
| Mean latency | 1.94 s | 2.77 s |
| Fastest to slowest turn | 1.18–3.16 s | 0.27–5.27 s |

### Paired answers

Citation codes refer to the bundled TeachMe starter notes. The table paraphrases replies where needed for readability. Raw replies and the exact verified quotes are in the local JSONL files.

| # | OpenAI reply and citation | Time | Qwen reply and citation | Time |
| --- | --- | ---: | --- | ---: |
| 1 | 3x². K341 C1. | 1.18 s | 3x² using the power rule. K341 C1. | 0.27 s |
| 2 | 4x³. K341 C1. | 3.16 s | 4x³ using the power rule. K341 C1. | 1.41 s |
| 3 | 1% decrease because 1.10 × 0.90 = 0.99. K310 N3. | 1.71 s | −1%. K310 N3. | 4.56 s |
| 4 | 3/8 × 2/7 = 3/28. K310 S2. | 1.52 s | **Incorrect.** 3/8. K310 S2, with quotes about a different draw and a die. | 2.36 s |
| 5 | 5 m/s east. K323 02. | 1.55 s | 5 m/s east. K323 02. | 3.04 s |
| 6 | −12 m displacement and 12 m distance. K323 02. | 1.69 s | **Partly correct.** 0 m displacement and 12 m distance. K323 02; the evidence gives the signed-area rule and does not support the zero displacement. | 2.52 s |
| 7 | Powder exposes more surface area, which increases collisions with acid. K324 10. | 1.32 s | **Partly correct.** Identified the larger exposed surface area. K324 10; the source includes the collision mechanism, which the reply omitted. | 3.01 s |
| 8 | Equal final quantities of carbon dioxide, since the same mass reacts completely. K324 10. | 2.63 s | Same final amount of gas. K324 10. | 3.32 s |
| 9 | Water leaves by osmosis down the water-potential gradient and the cell may plasmolyse. K325 02. The cited passage covers water loss and the gradient, but does not substantiate the plasmolysis detail. | 1.61 s | **Incorrectly declined** an answerable question. No citation. | 5.27 s |
| 10 | Correctly declined. No citation. | 3.03 s | Correctly declined. No citation. | 1.92 s |

The two differentiation replies were completed by TeachMe's grounded power-rule path for the local provider. Their timings describe the tutor workflow rather than Qwen generation speed. The unscored warm-up asked why molten sodium chloride conducts electricity. OpenAI returned the mobile-ion explanation with K324 03; Qwen declined.

## RTX 4060 memory

The regular container ran vLLM 0.11.2 with its existing 4,096-token context and `--gpu-memory-utilization 0.65`. The driver reported 8,188 MiB total.

| Phase | Samples | Peak used | Lowest reported free |
| --- | ---: | ---: | ---: |
| Before starting vLLM | 16 | 1,088 MiB | 6,870 MiB |
| Server startup | 198 | 6,717 MiB | 1,241 MiB |
| Server ready and idle | 16 | 6,717 MiB | 1,241 MiB |
| Ten scored Qwen turns | 115 | **6,785 MiB** | **1,173 MiB** |

There was about **1.15 GiB of reported free VRAM** at the low point in the scored run. The driver's free value accounts for memory unavailable to applications and can differ from total minus used. A larger model needs its own startup and workload test with the intended precision and context length. [vLLM serving options](https://docs.vllm.ai/en/stable/cli/serve/)

## Langfuse generation

On prompt 7, the running app's Langfuse SDK emitted a nested `vllm-answer` generation for `Qwen/Qwen2.5-1.5B-Instruct` with **573 input tokens**, **128 output tokens**, and **2.754 seconds** of generation time. The whole request took 3.01 seconds. The project-scoped CLI read returned **HTTP 403**, and the browser connection expired before the dashboard could be checked. The local SDK record confirms instrumentation. Dashboard verification remains pending, and the private trace URL is available in the ignored `output/provider-comparison/trace-url.txt` file.

## Provider choice

- **Use OpenAI as the default tutor** when students need reliable multi-step calculations or complete explanations. It was more accurate and had a lower median latency in this run.
- **Use Qwen for local experimentation and routine study prompts** where avoiding cloud model calls matters. Spot-check its reasoning and use OpenAI when a cited answer looks questionable or a known answerable question is declined.

The results describe one ten-turn sample on this hardware. They do not establish sustained throughput or accuracy across the full corpus.

## Earlier findings

| File | What it contains |
| --- | --- |
| [Evaluation report](../evals/evaluation-report.md) | Prior retrieval experiments and evaluation metrics, including chunk size, embedding models, retrieval strategy, and reranking. |
| [Evaluation guide](../evals/README.md) | The ground-truth dataset, repeatable evaluation commands, and report formats. |
| [Current verification](current-verification.md) | Release checks, the earlier live Qwen smoke tests, and the bundled-corpus benchmark. |
| [Release test results](release-test-results.md) | Earlier feature and integration checks, including live answers, exams, administration, and MCP. |
| [Agent test results](agent-test-results.md) | Individual agent and agent-integration test findings. |

Local run artifacts are written under the Git-ignored `output/` directory. The raw JSON, GPU samples, and trace read-back for this comparison are under `output/provider-comparison/`.
