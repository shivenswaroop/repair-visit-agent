# Integration design

This page is the one-page design for plugging the agent into an existing booking platform. The live HTML version is `/docs-integration`.

## Diagram

```text
Booking platform --webhook--> Agent orchestrator --outbound call--> Twilio/Exotel
        ^                            |                               |
        |                            v                               v
        +------ PATCH visit ---- PostgreSQL                    customer reply
                                 MongoDB transcripts
                                 Human coordinator queue
```

## APIs

- `GET /visits?date=tomorrow`
- `POST /calls`
- `PATCH /visits/{id}`
- `POST /schedule/rebuild`
- `POST /human-queue`

## Webhooks

- `visit.booked`, `visit.cancelled`
- `call.completed` with DTMF, speech, or no-answer
- `technician.slot.changed`

## Tables

PostgreSQL holds customers, visits, technicians, waiting list, call responses, and the final schedule. A unique constraint on technician + date + slot prevents double booking.

MongoDB holds transcripts, extracted JSON, and decision logs.

## Failure handling

- No answer: persist and retry once.
- Model or RAG failure: human handoff, no invented facts.
- Slot conflict: keep the original row, notify a human.
- Duplicate webhook: ignore by visit id + call sid.
- Mongo outage: keep the relational call outcome and replay later.
