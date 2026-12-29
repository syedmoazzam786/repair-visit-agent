# Integration design — one-page proposal (not implemented)

```mermaid
flowchart LR
  A[Existing booking platform] -->|GET visits and waiting list| B[Worker / LangGraph]
  B -->|POST call request| C[Telephony provider]
  C -->|Signed DTMF and status webhooks| B
  B -->|Transactional booking updates| D[(PostgreSQL)]
  B -->|Transcript and decision logs| E[(MongoDB)]
  B -->|Create review ticket| F[Human operations]
  B -->|Outbox event / status API| A
```

**APIs:** `GET /visits?date=YYYY-MM-DD`, `GET /waiting-list`, `POST /calls`, `PATCH /visits/{id}` with version check, `POST /human-tickets`, `GET /schedule?date=...`. Provider endpoints are conceptual. No real calls in this MVP.

**Webhooks:** `POST /webhooks/call-status` (answered/no answer/failed), `POST /webhooks/dtmf` (choice), `POST /webhooks/transcript` (speech-to-text result). Verify signatures, persist event ID, deduplicate retries, handle out-of-order events using version/state checks.

**Database:** PostgreSQL: customers (DNC), visits, technicians, waiting list, call responses, schedule, proposed outbox and webhook-event tables. MongoDB: transcripts, extracted JSON, RAG source IDs, decision reasons and human flags. Use mock IDs only in traces.

**Reliability:** Retry network failures with bounded backoff; no-answer holds slot until reviewed. Unclear, urgent, unknown price, opt-out and full-slot cases enter human queue. Before dispatch, recheck booking/version and DNC. A transaction locks/validates the target slot; unique `(technician_id, visit_date, slot)` prevents duplicate reservations. Promote waitlist only on released slots and after agreement (mock dataset is pre-consenting). PostgreSQL is authoritative; outbox and idempotent Mongo writes repair partial failures. Do not release holds automatically. Redact personal data; protect credentials and limit transcript retention.
