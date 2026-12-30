# Agent flow

```mermaid
flowchart TD
  startNode[Start] --> calling[Calling agent]
  calling -->|question| rag[RAG FAQ]
  calling -->|confirm or reschedule| detail[Detail agent]
  calling -->|cancel or no answer| decision[Decision agent]
  calling -->|wrong key, DNC, urgent, unclear| human[Human handoff]
  detail -->|question| rag
  detail -->|urgent, vague, DNC| human
  detail -->|structured JSON| decision
  rag -->|found| decision
  rag -->|not in FAQ| human
  decision -->|needs human| human
  decision -->|ok| finish[End]
  human --> finish
```

The calling agent always speaks the IVR line first. Every response is stored in PostgreSQL `call_responses` and the transcript is stored in MongoDB.
