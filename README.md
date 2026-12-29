# Repair visit agent

A text simulation for tomorrow’s appliance repair visits. Run ten mock calls, inspect a decision, and compare the original bookings with the dispatch sheet. All customers and prices are fictitious. No phone numbers, outbound calls or live bookings.

[Call flow](flow.md) · [One-page integration design](integration.md) · [Scenario output](offline_demo.json) · [10 training examples](training_examples.jsonl) · [Integration runs](../../actions)

## Start with Python 3.11

Use a fresh virtual environment. On Windows activate with `.venv\Scripts\activate`. On Linux or macOS use `source .venv/bin/activate`.

```sh
python -m venv .venv
# Activate the environment before installing packages.
python -m pip install -r requirements.txt
python -m unittest -v
python demo.py
python web.py
```

Open http://127.0.0.1:8765 to replay the mock batch or enter a reply. The CLI and web interface use LangGraph by default. On a machine with only Pydantic 2 installed, use `python demo.py --offline` or `python web.py --offline`. These call the same node functions in plain Python. The offline path requires no credentials. The web app is loopback-only and never writes to the databases.

### Routing and extraction

The calling node records each key, one optional retry and unanswered attempts. Only 1 and 3 enter detail collection. The decision node checks urgency and contact preferences before scheduling. A handoff adds a review message and flags the document for a human. Held bookings reserve capacity but are excluded from technician dispatch. A replacement must fit a released time and have prior agreement. Unused capacity does not cause an unsolicited promotion.

The default extractor supports labeled Hindi or English fields, some natural phrases and four fixed times. Try “Fridge not cooling. Near park. 10 AM.” or “मशीन नहीं चल रही। पार्क के पास। सुबह 10 बजे।” For broader phrasing, copy `.env.example` to `.env`, configure an available Gemini model and key, then run `python demo.py --llm`. This optional mode calls LangChain with a chat prompt and typed Pydantic output. Enter mock data only. Provider charges may apply. If the model fails, keep the slot for review. Local consent and urgency checks override model output.

The FAQ retriever matches bilingual phrases against [four short entries](faq.json). The response uses the retrieved wording and records source IDs. With the model enabled, a second structured prompt selects from the retrieved IDs only. An inspection costs INR 299 in the mock list. A repair estimate is unknown. Unanswered questions go to a human. The small phrase index can miss paraphrases.

## What happened in the recorded run

| Case | Input | Outcome |
|---|---|---|
| 1 | 7 | Repeat menu, log wrong key, hold if no valid retry |
| 2 | Silence | Log no answer, hold for callback review |
| 3 | 1, then away tomorrow | Keep the original slot pending a new agreement |
| 4 | Maybe after lunch | Leave time null and ask a human to clarify |
| 5 | Request 10 AM | All three technicians occupied, retain 11 AM |
| 6 | Burning smell | Flag urgent, stop automatic dispatch |
| 7 | Total repair cost | No supported price, escalate |
| 8 | Do not call again | Mark C08 do-not-call and hold for manual review |
| 9 | Hindi confirmation | Confirm T3 at 14:00 |
| 10 | 2 | Cancel V10 and promote W01 into T1 at 15:00 |

The [saved output](offline_demo.json) contains transcripts, structured fields, reasons and slot assignments. W02 through W04 remain in order. The test suite separately exercises successful moves, retries, ambiguous times, model outages and the ten JSONL records.

## Persistence and verification

Use **disposable local databases only**. Copy `.env.example` to `.env` for the Compose defaults. Each demo replaces the dedicated PostgreSQL repair_mock dataset and upserts MongoDB repair_demo.call_logs by mock visit ID. Dates use Asia/Kolkata.

```sh
docker compose up -d --wait
python demo.py --db
python verify.py
docker compose down
```

[PostgreSQL schema](schema.sql) holds customers, technician IDs, original visits, waitlist priority, call attempts and final reservations. Foreign keys and a transaction keep related rows consistent. The final schedule has one row per visit and a unique technician/date/time constraint. The verifier attempts a conflicting insert inside a savepoint and requires a unique violation.

```sql
SET TIME ZONE 'Asia/Kolkata';
SELECT technician_id, slot, visit_id, status
FROM repair_mock.final_schedule
WHERE visit_date = CURRENT_DATE + 1
ORDER BY technician_id, slot;
```

MongoDB keeps the variable transcript, extracted fields, retrieval sources and decision together. The verifier checks the urgent document and all eight handoffs. A real deployment would add a run ID, retention controls and an outbox for replay. The demo makes two separate writes.

```js
use repair_demo
db.call_logs.findOne({_id: "V06"})
db.call_logs.find({human: true}, {_id: 1, reason: 1})
```

## Tracing

Hosted LangSmith links are pending. No synthetic URLs are presented as traces. Set LANGSMITH_TRACING=true, LANGSMITH_API_KEY and LANGSMITH_PROJECT in your local .env, then run `python trace_demo.py`. The first run confirms a valid visit. The second omits the visit payload to trigger a genuine graph failure. Filter the project by repair-confirmation-demo, open each root run and share only the two mock traces. A successful human handoff is a handled outcome, not a failed trace.

The model API and hosted tracing require separate credentials. The Actions job runs with neither. It exercises the real graph, deterministic extraction, PostgreSQL and MongoDB.

