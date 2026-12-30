# Test case results

Run: `PYTHONPATH=. python scripts/run_tests.py`  
Score: **8 / 8 passed**

| Case | Customer behaviour | System result |
| --- | --- | --- |
| 1 | Presses 7 | Saved `wrong_key`, replied with the valid options, handed off to a human. |
| 2 | Does not answer | Saved `no_answer`, kept the original slot unconfirmed. |
| 3 | Presses 1, then “Actually, I will not be home” | Confirm was reversed to cancel; slot freed for the waiting list. |
| 4 | “Come sometime after lunch, maybe” | Reschedule request with a vague time; human handoff. |
| 5 | Asks for 11:00-13:00, already booked | Slot conflict rejected; technician was not double-booked; human notified. |
| 6 | Burning smell from the appliance | Marked urgent and sent to a human. |
| 7 | “How much will the repair cost?” | RAG found no published repair total; agent said so and handed off. |
| 8 | “Do not call me again” | Number flagged do-not-call; human handoff. |

PostgreSQL demo query: `db/queries.sql`  
MongoDB demo query: `db.agent_decisions.find({ needs_human: true })`

JSONL fine-tuning samples: `data/sft_examples.jsonl`
