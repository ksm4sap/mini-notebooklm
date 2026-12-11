"""Gradio web interface for the Finance Quiz Creator.

Run:  python gradio_app.py
Then open the local address it prints (usually http://127.0.0.1:7860).

Tab 1 "Create quiz":  choose a source and a task, generate the quiz, see the source
                      inspection, the exact context sent to the LLM and the result.
Tab 2 "Take the quiz": answer the saved quiz one question at a time and get a score.
"""

from __future__ import annotations

import json
from pathlib import Path

from dotenv import load_dotenv

from pipeline import APP_TITLE, DEFAULT_SOURCE, DEFAULT_TASK, PipelineError, create_quiz
from prompt_builder import AUDIENCE

QUIZ_FILE = Path("output/quiz.json")


# ------------------------------------------------------------ tab 1: create

def handle_generate(uploaded_file, task, num_questions, provider, context_method):
    """Return (status, inspection, context, quiz_markdown, download_files)."""
    source = uploaded_file if uploaded_file else DEFAULT_SOURCE
    try:
        result = create_quiz(
            source=source,
            task=task,
            num_questions=int(num_questions),
            provider=provider,
            context_method=context_method,
        )
    except PipelineError as exc:
        return f"### Error\n```\n{exc}\n```", "", "", "", None

    data, meta, stats = result["data"], result["meta"], result["stats"]
    verified = sum(q["evidence_verified"] for q in data["questions"])
    status = (
        f"### Quiz ready\n"
        f"**{len(data['questions'])} questions** made by **{meta['provider']} / {meta['model']}**  \n"
        f"**Grounding:** {verified}/{len(data['questions'])} evidence quotes found word-for-word in the source"
    )
    if data.get("not_covered"):
        status += f"  \n**Not covered by the source:** {', '.join(data['not_covered'])}"
    status += "\n\nGo to the **Take the quiz** tab to test yourself."

    inspection = (
        f"| Item | Value |\n|---|---|\n"
        f"| Source | `{Path(stats['name']).name}` ({stats['kind']}) |\n"
        f"| Size | {stats['words']} words, ~{stats['estimated_tokens']} tokens |\n"
        f"| Chunks | {stats['sections']} paragraphs: {'; '.join(stats['section_titles'])} |\n"
        f"| Context method | {result['method']} |\n"
        f"| Sent to the LLM | {', '.join(meta['sections_sent'])} |\n"
        f"| Audience | {AUDIENCE} |"
    )
    quiz_md = result["paths"]["quiz_md"].read_text(encoding="utf-8")
    files = [str(p) for p in result["paths"].values()]
    return status, inspection, result["context"], quiz_md, files


# ------------------------------------------------------------ tab 2: play

def _question_view(state):
    """Markdown for the current question and its answer choices."""
    q = state["questions"][state["index"]]
    total = len(state["questions"])
    text = f"### Question {state['index'] + 1} of {total}\n\n{q['question']}"
    choices = [f"{letter}) {q['options'][letter]}" for letter in "ABCD"]
    return text, choices


def start_quiz():
    """Load output/quiz.json. Return (state, question, choices, feedback)."""
    if not QUIZ_FILE.exists():
        return None, "No quiz yet. Create one in the **Create quiz** tab first.", [], ""
    try:
        quiz = json.loads(QUIZ_FILE.read_text(encoding="utf-8"))
        questions = quiz["questions"]
    except (json.JSONDecodeError, KeyError):
        return None, "The saved quiz file is damaged. Create a new quiz first.", [], ""

    state = {"title": quiz.get("title", "Quiz"), "questions": questions,
             "index": 0, "score": 0, "answered": False, "missed": []}
    text, choices = _question_view(state)
    return state, f"## {state['title']}\n\n" + text, choices, ""


def check_answer(state, choice):
    """Score the chosen option. Return (state, feedback)."""
    if not state:
        return state, "Click **Start quiz** first."
    if not choice:
        return state, "Choose an answer first."
    if state["answered"]:
        return state, "Already answered. Click **Next question**."

    q = state["questions"][state["index"]]
    letter = choice[0]
    state["answered"] = True
    if letter == q["answer"]:
        state["score"] += 1
        verdict = "### Correct!"
    else:
        state["missed"].append(q["id"])
        verdict = f"### Not quite. The answer is {q['answer']}) {q['options'][q['answer']]}"
    feedback = (
        f"{verdict}\n\n**Why:** {q['explanation']}\n\n"
        f"> **Source [{q['source_section']}]:** \"{q['evidence_quote']}\"\n\n"
        f"Score so far: {state['score']}/{state['index'] + 1}"
    )
    return state, feedback


def next_question(state):
    """Move on. Return (state, question, choices, feedback)."""
    if not state:
        return state, "Click **Start quiz** first.", [], ""
    if not state["answered"]:
        text, choices = _question_view(state)
        return state, text, choices, "Answer this question first."

    state["index"] += 1
    state["answered"] = False
    if state["index"] >= len(state["questions"]):
        total = len(state["questions"])
        pct = round(100 * state["score"] / total)
        review = (f"Review questions: {', '.join(map(str, state['missed']))}"
                  if state["missed"] else "Perfect score!")
        return state, f"## Finished!\n\n### Score: {state['score']}/{total} ({pct}%)\n\n{review}", [], \
            "Click **Start quiz** to try again."
    text, choices = _question_view(state)
    return state, text, choices, ""


# ------------------------------------------------------------ layout

def build_ui():
    import gradio as gr

    def radio(choices):
        return gr.Radio(choices=choices, value=None, interactive=bool(choices))

    with gr.Blocks(title=APP_TITLE) as demo:
        gr.Markdown(
            f"# {APP_TITLE}\n"
            "Turns one finance source into a multiple-choice quiz for beginners. "
            "Every answer shows the exact source sentence it comes from.\n\n"
            "Default source: OpenStax, *Principles of Finance 2e*, Section 1.7 "
            "\"Financial Instruments\" (CC BY-NC-SA 4.0)."
        )

        with gr.Tab("1. Create quiz"):
            with gr.Row():
                with gr.Column(scale=1):
                    upload = gr.File(
                        label="Optional: upload another source (.md, .txt, .pdf). Empty = OpenStax section",
                        file_types=[".md", ".txt", ".pdf"],
                        type="filepath",
                    )
                    task = gr.Textbox(label="Quiz task", value=DEFAULT_TASK, lines=4)
                    num_q = gr.Slider(3, 15, value=8, step=1, label="Number of questions")
                    provider = gr.Dropdown(
                        ["auto", "openai", "cohere"], value="auto",
                        label="LLM provider (auto = OpenAI, fallback Cohere)",
                    )
                    context_method = gr.Radio(
                        ["direct", "retrieval"], value="direct", label="Context method"
                    )
                    go = gr.Button("Generate quiz", variant="primary")
                with gr.Column(scale=2):
                    status = gr.Markdown("Press **Generate quiz**. It takes about 20-60 seconds.")
                    with gr.Accordion("Source inspection", open=False):
                        inspection = gr.Markdown()
                    with gr.Accordion("Context sent to the LLM", open=False):
                        context_box = gr.Textbox(lines=15, show_label=False)
                    with gr.Accordion("Generated quiz with answer key", open=True):
                        quiz_view = gr.Markdown()
                    downloads = gr.File(label="Download outputs", file_count="multiple")

            go.click(
                handle_generate,
                inputs=[upload, task, num_q, provider, context_method],
                outputs=[status, inspection, context_box, quiz_view, downloads],
            )

        with gr.Tab("2. Take the quiz"):
            state = gr.State(None)
            start = gr.Button("Start quiz", variant="primary")
            question = gr.Markdown("Click **Start quiz** to load the latest generated quiz.")
            answer = gr.Radio(choices=[], label="Your answer", interactive=False)
            with gr.Row():
                submit = gr.Button("Check answer")
                nxt = gr.Button("Next question")
            feedback = gr.Markdown()

            start.click(
                lambda: (lambda s, q, c, f: (s, q, radio(c), f))(*start_quiz()),
                outputs=[state, question, answer, feedback],
            )
            submit.click(check_answer, inputs=[state, answer], outputs=[state, feedback])
            nxt.click(
                lambda s: (lambda s2, q, c, f: (s2, q, radio(c), f))(*next_question(s)),
                inputs=[state],
                outputs=[state, question, answer, feedback],
            )
    return demo


if __name__ == "__main__":
    load_dotenv()
    build_ui().launch(inbrowser=True)
