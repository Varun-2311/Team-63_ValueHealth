# LLM response cache

Gemini (`gemini-3.5-flash-lite`) answers for every bill and claim the evaluations sent, one JSON file per request,
named by the SHA-256 of model, prompt and input text. They hold only the model's answer, no credentials.

To rerun the LLM evaluations exactly, without a Gemini key, point the cache here. The model name must match
(it is part of the file name hash); any key value works, because cached requests never reach the network:

    LLM_CACHE_DIR=evaluation/llm_cache LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai \
    LLM_API_KEY=cached LLM_MODEL=gemini-3.5-flash-lite python -m evaluation.run --split hard-dev --llm
