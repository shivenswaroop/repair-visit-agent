# HomeFix Care — visit confirmation agents

A small LangGraph system that calls tomorrow’s repair customers, confirms the visit, collects details, answers FAQ questions, and rebuilds the technician schedule.

This repository uses **mock data only**. Calls are a text/IVR simulation. Do not place real calls except to your own phone or numbers whose owners agreed.

## Submission pack

| Item | Where |
| --- | --- |
| Code, README, setup | this repository |
| Flow diagram | `docs/FLOW.md` |
| Integration design | `docs/INTEGRATION.md` |
| 8 test-case results | `docs/TEST_RESULTS.md` |
| 10 JSONL samples | `data/sft_examples.jsonl` |
| Successful LangSmith trace | [confirm + details, visit V09](https://aws.smith.langchain.com/public/bd4b09e3-6154-4a36-8b07-b3f642f49174/r) |
| Failed / handoff LangSmith trace | [unknown repair cost, visit V07](https://aws.smith.langchain.com/public/cb3f77eb-4565-4a22-a809-3f9246352e15/r) |

## What it does

1. **Calling agent** plays: “Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule.” Every outcome is saved, including no answer and a wrong key.
2. **Detail agent** follows confirmed or rescheduled customers and turns Hindi or English speech into JSON: appliance problem, landmark, preferred slot.
3. **Decision agent** rebuilds tomorrow’s board, fills freed slots from the waiting list, and writes a one-line reason. Unclear or urgent cases go to a human.
4. **RAG** answers from `data/faq.md` and `data/prices.md`. If the answer is missing, the agent says so and hands off.

## Why two databases

**PostgreSQL** stores facts that must stay consistent: customers, visits, technicians, waiting list, call responses, and the final schedule. A unique constraint on `(technician_id, visit_date, slot)` makes it impossible to book the same technician twice in one window.

**MongoDB** stores documents that change shape from call to call: transcripts, extracted JSON, and agent decision logs. Human-handoff cases are a simple `needs_human: true` query.

## Setup

```bash
cd ~/Projects/repair-visit-agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# put OPENAI_API_KEY and, for traces, LANGCHAIN_API_KEY in .env

docker compose up -d
# If Docker is unavailable on this machine:
# bash scripts/start_local_dbs.sh
PYTHONPATH=. python scripts/seed.py
PYTHONPATH=. uvicorn app.api:app --reload --port 8080
```

If `OPENAI_API_KEY` has no credits, set `LLM_PROVIDER=local`. The same LangChain prompts and Pydantic schemas still run; only the model backend changes.

Open [http://127.0.0.1:8080](http://127.0.0.1:8080).

## Demo queries

PostgreSQL — tomorrow’s schedule by technician:

```bash
python scripts/demo_queries.py
```

The SQL is also in `db/queries.sql`.

MongoDB — cases sent to a human:

```javascript
db.agent_decisions.find({ needs_human: true })
```

## Test cases

```bash
PYTHONPATH=. python scripts/run_tests.py
```

Results are written to `outputs/test_results.json`.

| Case | Behaviour | Expected handling |
| --- | --- | --- |
| 1 | Presses 7 | Save wrong key, human handoff |
| 2 | No answer | Save no_answer, keep slot unconfirmed |
| 3 | Confirms, then “I will not be home” | Treat as cancel, free the slot |
| 4 | “Come sometime after lunch, maybe” | Vague time, human |
| 5 | Asks for a full slot | Reject, do not double-book |
| 6 | Burning smell | Urgent human handoff |
| 7 | “How much will the repair cost?” | RAG miss, human |
| 8 | “Do not call me again” | DNC flag, human |

## LangSmith

Set `LANGCHAIN_TRACING_V2=true` and `LANGCHAIN_API_KEY`. Shared traces from this submission:

- Successful path, visit V09 confirmed with details: https://aws.smith.langchain.com/public/bd4b09e3-6154-4a36-8b07-b3f642f49174/r
- Failed / handoff path, visit V07 asked for a repair cost that is not in the FAQ: https://aws.smith.langchain.com/public/cb3f77eb-4565-4a22-a809-3f9246352e15/r

## Fine-tuning samples

`data/sft_examples.jsonl` has 10 Hindi/English replies mapped to the JSON schema. No training is required.

## Docs

- Flow: `docs/FLOW.md` and `/docs-flow`
- Integration design: `docs/INTEGRATION.md` and `/docs-integration`
- 3-minute demo script: `docs/DEMO_SCRIPT.md`

## Stack

LangGraph · LangChain · RAG · LangSmith · FastAPI · PostgreSQL · MongoDB
