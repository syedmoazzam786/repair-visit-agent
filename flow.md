# Repair dispatch flow

```mermaid
flowchart TD
  A[Booking data and mock call] --> B[Calling agent: save response]
  B --> C{Confirm or reschedule?}
  C -->|Yes| D[Detail agent: structured JSON and FAQ retrieval]
  C -->|No| E[Decision agent]
  D --> E
  E --> F{Human needed?}
  F -->|Yes| G[Human review queue: hold slot]
  F -->|No| H[Confirm, cancel or move visit]
  G --> I[Persist response and decision]
  H --> I
  I --> J[Batch scheduler: fill released slots from waitlist]
  J --> K[Final PostgreSQL schedule and MongoDB logs]
```
