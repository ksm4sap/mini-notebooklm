# Finance Quiz Creator (Mini NotebookLM)

A one-source, NotebookLM-style Python app. It reads one finance source, takes a quiz task,
sends the selected source text to an LLM and returns a **multiple-choice quiz in which every
question shows the exact source evidence it is based on**.

## Purpose and audience

- **Purpose:** turn course material into a self-check quiz, so learners can test whether they
  understood the text, and teachers can see where each question comes from.
- **Audience:** adult beginners taking an introductory finance course (no prior finance knowledge).

## Required decisions

| Decision | Our answer |
|---|---|
| Source | `data/openstax_1-7_financial_instruments.md`: OpenStax *Principles of Finance 2e*, Section 1.7 "Financial Instruments" ([link](https://openstax.org/books/principles-finance-2e/pages/1-7-financial-instruments)), saved as a text file. About 1,600 words on money market and capital market instruments |
| Question or content task | "Create a multiple-choice quiz that checks whether a beginner understands the difference between money market and capital market instruments and the main features of each instrument." (Users can type their own task.) |
| Audience | Adult beginners in an introductory finance course |
| Content artifact | Study quiz: 8 multiple-choice questions with an answer key, explanations and source evidence |
| Output format | `output/quiz.md` (readable quiz + answer key) and `output/quiz.json` (structured data) |
| LLM provider and model | OpenAI `gpt-5-nano` (main). Cohere `command-a-03-2025` is the automatic fallback. Both models can be changed in `.env` |
| Context method | Direct injection: the whole section is sent in every run (`--context retrieval` exists only as an option for long sources) |
| Why this context method fits one source | The section is about 1,600 words (~2,200 tokens), a small fraction of the model's context window, so sending all of it costs very little and adds no noticeable time. A quiz should test the whole section, and retrieval could leave out paragraphs the learner needs to know. Direct injection also keeps the one-day MVP simple and transparent, because the full context sent is saved in `output/context_sent.md`. |
| One known limitation | The grounding check matches evidence quotes word for word. It shows a quote really exists in the source, but it cannot prove that the question's *correct answer* is the right reading of that quote, so a person should still review the quiz. |

## About the source

The text of OpenStax, *Principles of Finance 2e*, Section 1.7 "Financial Instruments"
(Julie Dahlquist and Rainford Knight, Rice University) is saved in `data/` with its attribution.
It is licensed under CC BY-NC-SA 4.0: free for noncommercial use with attribution, and
adaptations must use the same license. This repository is a noncommercial course project.
Note: OpenStax also states that its content may not be ingested into generative AI products
without written permission, so check with your instructor if this project goes beyond the course.

How the app reads it: the text is split into 20 paragraph chunks (S1-S20). The attribution
chunk (S1) and the footnotes (S20) are not sent to the LLM; S2-S19 (the learning outcomes and
all teaching paragraphs) are. Footnote markers such as `[9](https://...)` are removed while cleaning.

## How it works

```
data/source  ->  load + clean  ->  inspect (words, tokens, sections)  ->  select context
             ->  prompt (role, task, audience, JSON format)  ->  LLM (OpenAI, fallback Cohere)
             ->  validate format + check evidence in source  ->  output/quiz.md + quiz.json
```

| File | What it does |
|---|---|
| `app.py` | Entry point: runs the steps and prints each one |
| `source_loader.py` | Loads .md/.txt/.pdf/URL, cleans text, splits it into paragraph chunks S1, S2..., selects the context |
| `prompt_builder.py` | System prompt (role, rules, audience, JSON schema), user prompt and repair prompt |
| `llm_client.py` | Calls OpenAI, falls back to Cohere, retries once per provider |
| `output_writer.py` | Parses and validates the JSON, checks evidence quotes, saves Markdown and JSON |
| `quiz_player.py` | Optional: plays `output/quiz.json` in the terminal, checks answers, shows evidence and a score |
| `pipeline.py` | The whole pipeline as one function, used by the web interface |
| `gradio_app.py` | Optional Gradio web interface: tab 1 creates the quiz (with source inspection and context shown), tab 2 lets learners take it and get a score |

## Setup

Requires Python 3.10 or later.

```bash
git clone <your-repo-url>
cd mini-notebooklm
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

Open `.env` and add at least one key.

### Required packages

`openai`, `cohere`, `python-dotenv`, `requests`, `beautifulsoup4`, `pypdf`, `gradio` (see `requirements.txt`).

### Required environment variables

| Variable | Required | Default |
|---|---|---|
| `OPENAI_API_KEY` | One of the two keys is required | none |
| `OPENAI_MODEL` | No | `gpt-5-nano` |
| `COHERE_API_KEY` | One of the two keys is required | none |
| `COHERE_MODEL` | No | `command-a-03-2025` |

## Run

```bash
python app.py                                  # asks for a task, Enter = default task
python app.py --task "Write 5 questions about bonds only" --num-questions 5
python app.py --provider cohere                # use Cohere only
python app.py --source data/other_file.pdf     # another source
python app.py --dry-run                        # show the prompt without calling the LLM
python app.py --context retrieval              # optional: keyword retrieval instead of direct injection
python app.py --play                           # take the saved quiz yourself in the terminal, with a score
python gradio_app.py                           # web interface: create the quiz and take it in the browser
```

## Output file location

| File | Content |
|---|---|
| `output/quiz.md` | Quiz for learners, then the answer key with explanations and source evidence |
| `output/quiz.json` | Same quiz as structured data, plus run metadata (provider, model, sections sent) |
| `output/context_sent.md` | The exact prompt and source context that were sent to the LLM |
| `output/example_quiz.md` / `.json` | Example in the app's format, kept for reference |

## Error handling

| Case | What the app does |
|---|---|
| Source file missing | Clear message, exit code 1 |
| Source has no usable text (under 50 words) | Clear message, exit code 1 |
| LLM call fails (no key, network, auth, rate limit) | Retries once, switches from OpenAI to Cohere, then shows every error. Exit code 2 |
| Output does not match the format (not JSON, missing fields, wrong options, unknown section) | Lists the problems and asks the model once to fix them. If it still fails, saves the raw answer to `output/failed_output_*.txt`. Exit code 3 |
| Evidence quote not found in the source | The question is kept but marked "NOT found word-for-word - check manually" in the answer key |

## Limitation and next improvement

- **Limitation:** see the table above. Also, the quiz only covers what the section covers: if the
  task asks about something else (for example, cryptocurrency or repurchase agreements, which the text only names), the app lists it under
  "Not covered by the source" instead of inventing questions.
- **Next improvement:** a second LLM check that confirms each correct answer against its
  evidence quote, and saving learners' scores so they can see their progress over time.

## Demo plan (3 to 5 minutes)

1. State the source, task, audience and output (table above).
2. Run `python app.py` and press Enter to use the default task.
3. Point at the printed source inspection and the "direct injection" line.
4. Open `output/context_sent.md` to show the prompt and selected context.
5. Open `output/quiz.md`: show a question, then its evidence quote in the answer key.
6. Explain the context decision, the limitation and the next improvement.

## Presentation

`presentation/Finance_Quiz_Creator_Demo.pptx`: two demo slides with speaker notes.
