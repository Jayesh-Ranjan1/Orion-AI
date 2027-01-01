"""Paired local model comparison using the same synthetic conversation and settings."""

import asyncio
from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from app.core.access import SessionStore
from app.core.context_optimization import attach, model_budget, optimize_context
from app.infrastructure.llm.providers.ollama_provider import OllamaProvider

MODEL = "llama3.2:3b"
QUESTION = "From the earlier calibration note, what is the exact calibration identifier? Output only the identifier."
EXPECTED = "ORION_729"


def prepare(count, database):
    store = SessionStore(f"sqlite:///{database}")
    _, (owner, _), _ = store.rotate(None, False)
    with closing(store.connect()) as db, db:
        db.execute("INSERT INTO conversation(owner,id,title,created,updated) VALUES(?,'default','Benchmark',0,0)", (owner,))
        for i in range(count):
            prompt = (f'Keep the calibration identifier exactly as "{EXPECTED}".' if i == 2
                      else f"Archived note {i}: no changes.")
            db.execute("INSERT INTO chat_turn(owner,created,prompt,result) VALUES(?,?,?,'{}')", (owner, i, prompt))
    return store, owner


async def run():
    inventory = await OllamaProvider("").inventory()
    if MODEL not in inventory:
        raise RuntimeError(f"{MODEL} must already be installed locally; no model is downloaded.")
    provider = OllamaProvider(MODEL, expected_digest=inventory[MODEL].get("digest"))
    await provider.generate_response("Reply with OK.")  # Warm up, not part of measurements.
    budget = model_budget(MODEL)
    with TemporaryDirectory() as directory:
        for size in (10, 50, 100):
            store, owner = prepare(size, Path(directory) / f"bench-{size}.sqlite3")
            operations = ("baseline", "optimized") if size != 50 else ("optimized", "baseline")
            result = {}
            for mode in operations:
                started = perf_counter()
                if mode == "baseline":
                    prompt = attach(QUESTION, store.conversation.context_candidates(owner, "default"))
                else:
                    optimized = optimize_context(
                        QUESTION, QUESTION, budget, lambda: store.retrieve_memory(owner, QUESTION),
                        lambda: store.conversation.context_candidates(owner, "default"),
                    )
                    prompt = optimized.prompt
                preparation = (perf_counter() - started) * 1000
                answer = await provider.generate_response(prompt)
                result[mode] = dict(
                    preparation_ms=round(preparation, 3), total_ms=round((perf_counter() - started) * 1000, 1),
                    usd_cost=None, actual_tokens=provider.usage.copy(), exact=answer.strip() == EXPECTED,
                    evidence_retained=EXPECTED in prompt, answer=answer[:96],
                )
            before = result["baseline"]["actual_tokens"].get("prompt_eval_count")
            after = result["optimized"]["actual_tokens"].get("prompt_eval_count")
            savings = before - after if before is not None and after is not None else None
            print(json.dumps(dict(turns=size, model=MODEL, input_tokens_saved=savings, **result)), flush=True)


if __name__ == "__main__":
    asyncio.run(run())
