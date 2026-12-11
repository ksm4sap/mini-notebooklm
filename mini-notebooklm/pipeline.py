"""The full source-to-quiz pipeline as one function, used by the Gradio interface.

app.py runs the same steps in the terminal and prints each one; this module
returns the results instead, so a user interface can display them.
"""

from __future__ import annotations

from datetime import datetime

from llm_client import LLMError, generate
from output_writer import OutputFormatError, parse_json, save_outputs, save_raw_failure, validate_quiz
from prompt_builder import AUDIENCE, SYSTEM_PROMPT, build_repair_prompt, build_user_prompt
from source_loader import SourceError, inspect_source, load_source, select_context

APP_TITLE = "Finance Quiz Creator (Mini NotebookLM)"
DEFAULT_SOURCE = "data/openstax_1-7_financial_instruments.md"
DEFAULT_TASK = (
    "Create a multiple-choice quiz that checks whether a beginner understands the "
    "difference between money market and capital market instruments and the main "
    "features of each instrument."
)


class PipelineError(Exception):
    """A step failed; the message is written for the user."""


def create_quiz(
    source: str = DEFAULT_SOURCE,
    task: str = DEFAULT_TASK,
    num_questions: int = 8,
    provider: str = "auto",
    context_method: str = "direct",
    max_words: int = 3000,
) -> dict:
    """Run load -> inspect -> select -> prompt -> LLM -> validate -> save.

    Returns a dict with stats, method, context, quiz data, meta and saved paths.
    Raises PipelineError with a clear message when a step fails.
    """
    task = (task or "").strip() or DEFAULT_TASK

    try:
        doc = load_source(source)
    except SourceError as exc:
        raise PipelineError(str(exc)) from exc

    stats = inspect_source(doc)
    method, context, chosen = select_context(doc, task, method=context_method, max_words=max_words)
    if not chosen:
        raise PipelineError("No source text was selected for the LLM. Try --context direct.")

    user_prompt = build_user_prompt(task, context, int(num_questions))
    prompt_text = f"[SYSTEM]\n{SYSTEM_PROMPT}\n[USER]\n{user_prompt}"
    section_ids = {s.section_id for s in chosen}

    try:
        result = generate(SYSTEM_PROMPT, user_prompt, provider=provider)
    except LLMError as exc:
        raise PipelineError(f"{exc}\nCheck your API keys in .env and your internet connection.") from exc

    data, problems = None, ["not parsed yet"]
    for attempt in (1, 2):
        try:
            data = parse_json(result["text"])
            problems = validate_quiz(data, context, section_ids)
        except OutputFormatError as exc:
            problems = [str(exc)]
        if not problems:
            break
        if attempt == 1:  # ask the model once to fix the format
            try:
                result = generate(
                    SYSTEM_PROMPT,
                    user_prompt + "\n\n" + build_repair_prompt(result["text"], problems),
                    provider=result["provider"],
                )
            except LLMError as exc:
                raise PipelineError(str(exc)) from exc

    if problems:
        path = save_raw_failure(result["text"])
        raise PipelineError(
            "The output does not match the quiz format:\n- " + "\n- ".join(problems[:8])
            + f"\nThe raw answer was saved to {path}."
        )

    meta = {
        "app": APP_TITLE,
        "source": doc.name,
        "task": task,
        "audience": AUDIENCE,
        "provider": result["provider"],
        "model": result["model"],
        "context_method": method,
        "sections_sent": [s.section_id for s in chosen],
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    paths = save_outputs(data, meta, context, prompt_text)

    return {
        "stats": stats,
        "method": method,
        "chosen": chosen,
        "context": context,
        "prompt_text": prompt_text,
        "data": data,
        "meta": meta,
        "paths": paths,
    }
