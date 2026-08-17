# Compliance & Transaction Risk Engine

## Overview

This project implements a **transaction decision system** for a payment company.  
Its sole purpose is to answer one question for every incoming transaction:

> **Should this transaction be allowed to move at all?**

The engine receives a transaction, evaluates it against explicit rules, watchlists, velocity signals, and geographic risk, computes a risk score, and returns one of three decisions:

| Decision   | Meaning                                      |
|------------|----------------------------------------------|
| `APPROVED` | Transaction may proceed                      |
| `REVIEW`   | Transaction requires human investigation     |
| `BLOCKED`  | Transaction is rejected                      |

This is **not** a machine-learning fraud model and **not** a real-time sanctions screening product.  
It is a deterministic, rule-based decision system with supporting operational workflows (alerts, cases, audit logs).

---

## Business Context

A payment company that can route money efficiently but cannot identify risky activity will not survive.  
Compliance, fraud detection, sanctions screening, and risk management are core parts of financial infrastructure.

Example input a customer might submit:

```json
{
  "sender_country": "US",
  "receiver_country": "NG",
  "amount": 15000,
  "currency": "USD"
}
```

The system must determine whether the transaction is normal, should be approved, should be reviewed, or should be blocked.

---

## Scope

### In Scope

- Transaction intake & validation
- Rule engine (explicit, deterministic rules)
- Risk scoring
- Watchlist screening (simulated)
- Velocity / frequency analysis
- Geographic risk scoring
- Decision engine
- Alert generation
- Case management & investigation workflow
- Audit logging
- Persistence of all decisions and events

### Out of Scope

- Real sanctions databases / government watchlists
- Real AML provider integrations
- Complex machine learning models
- Real-time external data feeds
- Full KYC / customer onboarding flows
- Payment execution / settlement (this engine only decides)

All external lists and risk data are **simulated** with hard-coded or configurable values.

---

## High-Level Architecture

```
Client
  │
  ▼
Transaction API
  │
  ├── Rule Engine
  ├── Risk Scoring Engine
  ├── Watchlist Engine
  ├── Decision Engine
  ├── Case Management
  └── Audit Logger
  │
  ▼
PostgreSQL
```

### Data Flow (Complete Workflow)

```
Transaction Arrives
        ↓
Validate Input
        ↓
Persist Transaction
        ↓
Run Rule Engine
        ↓
Run Watchlist Checks
        ↓
Run Geographic Checks
        ↓
Run Velocity Checks
        ↓
Calculate Risk Score
        ↓
Generate Decision
        ↓
Create Alert (if needed)
        ↓
Create Case (if needed)
        ↓
Store Audit Logs
        ↓
Return Result
```

Every step must be auditable.

---

## Core Concept

Every transaction **accumulates risk points**.  
Each check that fires adds points.  
The final score is mapped to a risk category and a decision.

Example accumulation:

| Check                  | Points |
|------------------------|--------|
| High Amount            | +30    |
| High-Risk Country      | +40    |
| Rapid Activity         | +20    |
| **Total**              | **90** |

---

## Component Specifications

### 1. Transaction Intake

**Responsibility**
- Accept and validate incoming transaction payloads
- Create a durable transaction record
- Trigger the full risk assessment pipeline

**Example Payload**

```json
{
  "transaction_id": "TX123",
  "sender": "Alice",
  "receiver": "Bob",
  "amount": 12000,
  "currency": "USD",
  "source_country": "US",
  "destination_country": "NG"
}
```

**Required Fields (minimum)**
- `transaction_id` (string, unique)
- `sender` (string)
- `receiver` (string)
- `amount` (number > 0)
- `source_country` (ISO 3166-1 alpha-2)
- `destination_country` (ISO 3166-1 alpha-2)

**Optional but recommended**
- `currency` (default `USD`)
- `customer_id` / `sender_id` (for velocity & new-customer rules)
- `created_at` (if not provided, system timestamp)

**Validation Rules**
- All required fields present
- `amount` > 0
- Country codes are valid 2-letter codes
- `transaction_id` is unique

**Output**
- Persisted transaction record
- Immediate hand-off to risk assessment

---

### 2. Rule Engine

The heart of the MVP. Rules are **explicit** and **deterministic**.

Each rule has:
- A name / identifier
- A condition
- Risk points to add when the condition is true
- Optional description

#### Seed Rules (Minimum Set)

| Rule Name              | Condition                                      | Risk Points |
|------------------------|------------------------------------------------|-------------|
| HIGH_AMOUNT            | `amount > 10000`                               | +30         |
| RAPID_TRANSFERS        | More than 5 transfers from same sender within 10 minutes | +25 |
| HIGH_RISK_COUNTRY      | Destination country is in high-risk list       | +40         |
| NEW_CUSTOMER_LARGE     | New customer (first transaction or account age < threshold) attempting large transfer (`amount > 5000`) | +20 |

**Implementation Notes**
- Rules should be stored in the `rules` table so they can be inspected and extended without code changes.
- The engine evaluates **all** applicable rules and sums the points.
- A rule either fires or does not; there is no partial scoring inside a single rule for the MVP.

---

### 3. Watchlist Screening

Financial institutions screen against lists of sanctioned or high-risk entities.

**Simulated Watchlist**

```python
WATCHLIST = [
    "John Doe",
    "Risky Corp",
    "Example Entity"
]
```

**Matching Logic (MVP)**
- Exact string match (case-insensitive) on `sender` **or** `receiver`.
- If a match is found → add **+100** risk points and force at least `REVIEW` (preferably automatic review / case creation).

**Future-proofing**
- Design the interface so a real watchlist provider could be swapped in later (same input/output contract).

---

### 4. Velocity Analysis

One of the most common fraud signals.

**Signals to Track (per sender)**
- Number of transactions in the last 10 minutes
- Number of transactions in the last 1 hour
- Number of transactions in the last 24 hours
- Total amount transferred in the last 24 hours

**Example Suspicious Pattern**

```
$100 → $150 → $200 → $100 → $5000
within 5 minutes
```

**MVP Rule**
- If more than 5 transfers from the same sender within a 10-minute window → +25 risk points (already listed in Rule Engine).

**Implementation Requirement**
- Efficient querying of recent transactions by `sender` (or `customer_id`) and `created_at`.
- Index on `(sender, created_at)` is mandatory for performance.

---

### 5. Geographic Risk

Assign a risk score to each country.

**Example Country Risk Map**

```json
{
  "US": 10,
  "UK": 10,
  "NG": 25,
  "XX": 70
}
```

**Scoring**
- Use the **destination country** risk score as the points added.
- Example: US → XX adds +70.

**Storage**
- Prefer a `country_risk` table or a configuration file that can be updated without redeploying code.

---

### 6. Risk Scoring Engine

**Responsibility**
- Aggregate all points from:
  - Rule Engine
  - Watchlist Screening
  - Geographic Risk
  - Velocity Analysis
- Produce a final integer `risk_score`

**Example**

| Source               | Points |
|----------------------|--------|
| High Amount          | 30     |
| High-Risk Country    | 40     |
| Rapid Activity       | 20     |
| **Total**            | **90** |

**Risk Categories**

| Score Range | Category |
|-------------|----------|
| 0 – 30      | LOW      |
| 31 – 60     | MEDIUM   |
| 61 – 100+   | HIGH     |

Note: Scores can exceed 100 if multiple high-impact rules fire (especially watchlist +100).

---

### 7. Decision Engine

Converts the numeric risk score into an action.

| Condition          | Decision  |
|--------------------|-----------|
| `risk_score < 30`  | `APPROVED`|
| `30 ≤ risk_score < 70` | `REVIEW` |
| `risk_score ≥ 70`  | `BLOCKED` |

**Special Override**
- Watchlist match should force at least `REVIEW` (and preferably create a case) even if the numeric score would otherwise be lower.

**Output Example**

```json
{
  "transaction_id": "TX123",
  "risk_score": 82,
  "risk_category": "HIGH",
  "decision": "BLOCKED",
  "triggered_rules": ["HIGH_AMOUNT", "HIGH_RISK_COUNTRY", "WATCHLIST_MATCH"],
  "alerts_created": ["HIGH_RISK_TRANSFER"],
  "case_id": "CASE-456"
}
```

---

### 8. Alert Engine

When risky activity is detected, create an alert.

**Example Alert**

```json
{
  "alert_type": "HIGH_RISK_TRANSFER",
  "transaction_id": "TX123",
  "status": "OPEN"
}
```

**Common Alert Types (suggested)**
- `HIGH_RISK_TRANSFER`
- `WATCHLIST_MATCH`
- `VELOCITY_BREACH`
- `HIGH_AMOUNT`

Alerts are the bridge between the automated decision and the human investigation workflow.

---

### 9. Case Management

This component makes the system realistic for a financial institution.

**Lifecycle**

```
Alert
  ↓
Case
  ↓
Investigation
  ↓
Resolution
```

**Case Statuses**

| Status         | Meaning                          |
|----------------|----------------------------------|
| `OPEN`         | Newly created, not yet assigned  |
| `UNDER_REVIEW` | Analyst is investigating         |
| `RESOLVED`     | Investigation complete           |
| `ESCALATED`    | Requires senior review           |

**Minimum Case Fields**
- `id`
- `alert_id` (or direct `transaction_id`)
- `status`
- `assigned_to` (nullable)
- `opened_at`
- `closed_at` (nullable)
- Optional notes / resolution reason

**API Surface (minimum)**
- Create case (usually automatic when decision is `REVIEW` or `BLOCKED`)
- Assign case
- Update status
- Add investigation note
- Close / resolve case

---

### 10. Audit Logging

Mandatory in any financial system. Every significant event must be recorded immutably.

**Events to Log (minimum)**
- `TRANSACTION_RECEIVED`
- `RULE_TRIGGERED`
- `WATCHLIST_MATCH`
- `RISK_CALCULATED`
- `DECISION_MADE`
- `ALERT_CREATED`
- `CASE_CREATED`
- `CASE_STATUS_CHANGED`

**Example Log Entry**

```json
{
  "transaction_id": "TX123",
  "event_type": "RULE_TRIGGERED",
  "timestamp": "2026-08-17T01:08:00Z",
  "metadata": {
    "rule": "HIGH_AMOUNT",
    "points_added": 30
  }
}
```

Audit logs must never be updated or deleted in normal operation.

---

## Database Design

### `transactions`

| Column            | Type         | Notes                          |
|-------------------|--------------|--------------------------------|
| id                | UUID / TEXT  | Primary key (or use transaction_id) |
| transaction_id    | TEXT         | Unique business identifier     |
| sender            | TEXT         |                                |
| receiver          | TEXT         |                                |
| amount            | DECIMAL      |                                |
| currency          | TEXT         | Default 'USD'                  |
| country_from      | TEXT         | ISO alpha-2                    |
| country_to        | TEXT         | ISO alpha-2                    |
| customer_id       | TEXT         | Optional, for velocity         |
| created_at        | TIMESTAMPTZ  |                                |

### `rules`

| Column        | Type    | Notes                     |
|---------------|---------|---------------------------|
| id            | SERIAL  |                           |
| name          | TEXT    | Unique                    |
| risk_points   | INTEGER |                           |
| description   | TEXT    |                           |
| is_active     | BOOLEAN | Default true              |

### `risk_assessments`

| Column          | Type         | Notes                     |
|-----------------|--------------|---------------------------|
| id              | SERIAL       |                           |
| transaction_id  | TEXT         | FK                        |
| score           | INTEGER      |                           |
| decision        | TEXT         | APPROVED / REVIEW / BLOCKED |
| risk_category   | TEXT         | LOW / MEDIUM / HIGH       |
| triggered_rules | JSONB        | Array of rule names       |
| created_at      | TIMESTAMPTZ  |                           |

### `alerts`

| Column          | Type         | Notes                     |
|-----------------|--------------|---------------------------|
| id              | SERIAL       |                           |
| transaction_id  | TEXT         | FK                        |
| alert_type      | TEXT         |                           |
| status          | TEXT         | OPEN / CLOSED / ...       |
| created_at      | TIMESTAMPTZ  |                           |

### `cases`

| Column       | Type         | Notes                          |
|--------------|--------------|--------------------------------|
| id           | SERIAL / UUID|                                |
| alert_id     | INTEGER      | FK (or transaction_id)         |
| status       | TEXT         | OPEN / UNDER_REVIEW / RESOLVED / ESCALATED |
| assigned_to  | TEXT         | Nullable                       |
| opened_at    | TIMESTAMPTZ  |                                |
| closed_at    | TIMESTAMPTZ  | Nullable                       |
| notes        | TEXT         | Optional                       |

### `audit_logs`

| Column         | Type         | Notes                     |
|----------------|--------------|---------------------------|
| id             | BIGSERIAL    |                           |
| transaction_id | TEXT         |                           |
| event_type     | TEXT         |                           |
| timestamp      | TIMESTAMPTZ  |                           |
| metadata       | JSONB        | Flexible payload          |

### Suggested Additional Tables

- `country_risk` (`country_code`, `risk_score`)
- `watchlist` (`entity_name`, `entity_type`, `is_active`)

---

## API Surface (Suggested)

### Transaction Decision

```
POST /api/v1/transactions
```

**Request body**: transaction payload (see Component 1)

**Response**: full decision object (see Decision Engine output)

### Retrieve Assessment

```
GET /api/v1/transactions/{transaction_id}/assessment
```

### Case Management

```
GET    /api/v1/cases
GET    /api/v1/cases/{case_id}
PATCH  /api/v1/cases/{case_id}          # status, assignment, notes
POST   /api/v1/cases/{case_id}/notes
```

### Alerts

```
GET /api/v1/alerts
PATCH /api/v1/alerts/{alert_id}
```

### Audit

```
GET /api/v1/transactions/{transaction_id}/audit-logs
```

All endpoints that mutate state must themselves generate audit log entries.

---

## Decision Thresholds (Authoritative)

These values are the source of truth for the MVP:

| Threshold                  | Value |
|----------------------------|-------|
| High amount                | > 10 000 |
| Rapid transfers            | > 5 in 10 minutes |
| New customer large amount  | > 5 000 |
| Watchlist match            | +100 points + force REVIEW |
| APPROVE                    | score < 30 |
| REVIEW                     | 30 ≤ score < 70 |
| BLOCK                      | score ≥ 70 |

Any change to these thresholds should be treated as a configuration change and logged.

---

## Non-Functional Requirements

### Auditability
- Every decision must be fully reconstructible from audit logs + risk_assessment record.
- Audit logs are append-only.

### Idempotency
- Submitting the same `transaction_id` twice must not create duplicate assessments (return the existing one or reject).

### Performance
- Velocity checks must use indexed queries.
- Typical end-to-end decision latency target for MVP: < 500 ms under normal load.

### Extensibility
- Adding a new rule should require only a database insert (or config change) + corresponding evaluation logic, not a full redesign.
- Watchlist and country-risk data should be externalisable.

### Security (MVP level)
- Input validation against injection
- No sensitive customer data logged beyond what is necessary for the decision
- Basic authentication / API key for the decision endpoint is recommended

---

## What This Project Demonstrates

Unlike typical student fintech projects that only implement:

```
Send Payment → Receive Payment → Store Payment
```

this system demonstrates understanding of:

- Risk accumulation models
- Compliance thinking
- Operational controls (alerts + cases)
- Decision systems
- Auditability requirements of regulated financial infrastructure

These are core concerns inside real payment companies.

---

## Implementation Guidance (Clearing Ambiguity)

1. **Start with the database schema** and seed the initial rules + country risk + watchlist.
2. **Build the Transaction Intake** endpoint with strict validation.
3. **Implement the Rule Engine** as a pure function that takes a transaction + context (recent velocity, customer age, etc.) and returns a list of triggered rules + total points.
4. **Layer the other checks** (watchlist, geo, velocity) on top of the same scoring pipeline.
5. **Decision Engine** is a pure mapping from score → decision (with the watchlist override).
6. **Always write audit logs** at every stage — even if the rest of the system is still incomplete.
7. **Case creation** should be automatic for `REVIEW` and `BLOCKED` decisions.
8. Keep the system **deterministic**: given the same transaction and the same historical data, the decision must always be identical.

---

## Glossary

| Term                | Definition |
|---------------------|----------|
| Risk Score          | Integer sum of all risk points accumulated by a transaction |
| Decision            | Final action: APPROVED, REVIEW, or BLOCKED |
| Alert               | Automated notification of risky activity |
| Case                | Human-investigable work item linked to one or more alerts |
| Velocity            | Frequency and volume of transactions in a time window |
| Watchlist           | Simulated list of high-risk or sanctioned entities |
| Audit Log           | Immutable record of every significant system event |

---

*Document version: 1.0*  
*Based on the original project specification for the Compliance & Transaction Risk Engine.*  
*All thresholds, rule points, and decision boundaries above are authoritative for the MVP.*
