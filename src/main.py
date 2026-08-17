import os
import json
import sqlite3
from typing import Optional, List
from fastapi import FastAPI, HTTPException, status, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from src.db.connection import get_connection, init_db
from src.services.decision import process_transaction
from src.services.audit import log_audit_event

app = FastAPI(
    title="Compliance & Transaction Risk Engine API",
    description="Deterministic rule-based decision and investigation engine for payment compliance",
    version="1.0.0"
)

# Enable CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ----------------- PYDANTIC SCHEMAS -----------------

class TransactionPayload(BaseModel):
    transaction_id: str = Field(..., description="Unique transaction ID")
    sender: str = Field(..., min_length=1, description="Sender full name")
    receiver: str = Field(..., min_length=1, description="Receiver full name")
    amount: float = Field(..., gt=0, description="Amount of the transfer (must be > 0)")
    currency: Optional[str] = Field("USD", description="Currency (default is USD)")
    source_country: str = Field(..., min_length=2, max_length=2, description="ISO 3166-1 alpha-2 source country code")
    destination_country: str = Field(..., min_length=2, max_length=2, description="ISO 3166-1 alpha-2 destination country code")
    customer_id: Optional[str] = Field(None, description="Unique customer ID (defaults to sender)")

    @field_validator("source_country", "destination_country")
    def validate_country_codes(cls, v):
        if not v.isalpha():
            raise ValueError("Country code must contain only letters")
        return v.upper()

class CaseUpdatePayload(BaseModel):
    status: Optional[str] = Field(None, description="Status: OPEN, UNDER_REVIEW, RESOLVED, ESCALATED")
    assigned_to: Optional[str] = Field(None, description="Name of the investigator assigned")
    notes: Optional[str] = Field(None, description="Notes to append")

class CaseNotePayload(BaseModel):
    notes: str = Field(..., min_length=1, description="Note content to append")

class AlertUpdatePayload(BaseModel):
    status: str = Field(..., description="Status: OPEN, CLOSED")

class RuleUpdatePayload(BaseModel):
    risk_points: int = Field(..., ge=0, le=100)
    is_active: bool
    description: Optional[str] = None

class CountryRiskPayload(BaseModel):
    country_code: str = Field(..., min_length=2, max_length=2)
    risk_score: int = Field(..., ge=0, le=100)

class WatchlistPayload(BaseModel):
    entity_name: str = Field(..., min_length=1)
    entity_type: str = Field("INDIVIDUAL", description="INDIVIDUAL or CORPORATION")

# ----------------- DB INIT -----------------

@app.on_event("startup")
def startup_event():
    """Initializes SQLite database on startup if not exists."""
    init_db()

# ----------------- CONTROLLERS -----------------

@app.post("/api/v1/transactions", status_code=status.HTTP_201_CREATED)
def submit_transaction(payload: TransactionPayload):
    """
    Submits a transaction to the decision engine.
    Runs full risk analysis: checks rules, watchlists, geo risk, and velocity.
    Supports idempotency by transaction_id.
    """
    try:
        data = payload.dict()
        result = process_transaction(data)
        return result
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An internal error occurred: {str(e)}"
        )

@app.get("/api/v1/transactions/{transaction_id}/assessment")
def get_assessment(transaction_id: str):
    """Retrieves the risk assessment details for a transaction."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT ra.transaction_id, ra.score, ra.decision, ra.risk_category, ra.triggered_rules, ra.created_at,
               t.sender, t.receiver, t.amount, t.currency, t.country_from, t.country_to, t.customer_id
        FROM risk_assessments ra
        JOIN transactions t ON t.transaction_id = ra.transaction_id
        WHERE ra.transaction_id = ?
    """, (transaction_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Assessment not found for transaction_id: {transaction_id}"
        )

    res = dict(row)
    res["triggered_rules"] = json.loads(res["triggered_rules"])
    return res

@app.get("/api/v1/transactions/{transaction_id}/audit-logs")
def get_audit_logs(transaction_id: str):
    """Retrieves all audit logs generated for a given transaction."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, transaction_id, event_type, timestamp, metadata 
        FROM audit_logs 
        WHERE transaction_id = ? 
        ORDER BY id ASC
    """, (transaction_id,))
    rows = cursor.fetchall()
    conn.close()

    results = []
    for row in rows:
        item = dict(row)
        item["metadata"] = json.loads(item["metadata"]) if item["metadata"] else None
        results.append(item)
    return results

@app.get("/api/v1/stats")
def get_stats():
    """
    Returns summary statistics:
    - total_tx: count of all transactions
    - total_alerts: count of all active alerts
    - open_cases: count of all open / under review / escalated cases
    - blocked_tx: count of all blocked transactions
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) as cnt FROM transactions")
    total_tx = cursor.fetchone()["cnt"]
    
    cursor.execute("SELECT COUNT(*) as cnt FROM alerts WHERE status = 'OPEN'")
    total_alerts = cursor.fetchone()["cnt"]
    
    cursor.execute("SELECT COUNT(*) as cnt FROM cases WHERE status IN ('OPEN', 'UNDER_REVIEW', 'ESCALATED')")
    open_cases = cursor.fetchone()["cnt"]
    
    cursor.execute("SELECT COUNT(*) as cnt FROM risk_assessments WHERE decision = 'BLOCKED'")
    blocked_tx = cursor.fetchone()["cnt"]
    
    conn.close()
    
    return {
        "total_tx": total_tx,
        "total_alerts": total_alerts,
        "open_cases": open_cases,
        "blocked_tx": blocked_tx
    }

# ----------------- CASES -----------------

@app.get("/api/v1/cases")
def list_cases(status_filter: Optional[str] = None):
    """Lists all cases, optionally filtered by status."""
    conn = get_connection()
    cursor = conn.cursor()
    if status_filter:
        cursor.execute("""
            SELECT c.id, c.alert_id, c.transaction_id, c.status, c.assigned_to, c.opened_at, c.closed_at, c.notes,
                   t.sender, t.receiver, t.amount, t.currency, ra.score as risk_score
            FROM cases c
            JOIN transactions t ON t.transaction_id = c.transaction_id
            JOIN risk_assessments ra ON ra.transaction_id = c.transaction_id
            WHERE c.status = ?
            ORDER BY c.opened_at DESC
        """, (status_filter.upper(),))
    else:
        cursor.execute("""
            SELECT c.id, c.alert_id, c.transaction_id, c.status, c.assigned_to, c.opened_at, c.closed_at, c.notes,
                   t.sender, t.receiver, t.amount, t.currency, ra.score as risk_score
            FROM cases c
            JOIN transactions t ON t.transaction_id = c.transaction_id
            JOIN risk_assessments ra ON ra.transaction_id = c.transaction_id
            ORDER BY c.opened_at DESC
        """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.get("/api/v1/cases/{case_id}")
def get_case(case_id: int):
    """Retrieves details of a single case."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT c.id, c.alert_id, c.transaction_id, c.status, c.assigned_to, c.opened_at, c.closed_at, c.notes,
               t.sender, t.receiver, t.amount, t.currency, t.country_from, t.country_to,
               ra.score as risk_score, ra.risk_category, ra.triggered_rules
        FROM cases c
        JOIN transactions t ON t.transaction_id = c.transaction_id
        JOIN risk_assessments ra ON ra.transaction_id = c.transaction_id
        WHERE c.id = ?
    """, (case_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Case not found with ID: {case_id}"
        )

    res = dict(row)
    res["triggered_rules"] = json.loads(res["triggered_rules"])
    return res

@app.patch("/api/v1/cases/{case_id}")
def update_case(case_id: int, payload: CaseUpdatePayload):
    """
    Updates status, assignment, or notes of a case.
    Triggers an audit log.
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    # Verify case exists and get details
    cursor.execute("SELECT transaction_id, status, assigned_to, notes FROM cases WHERE id = ?", (case_id,))
    case_row = cursor.fetchone()
    if not case_row:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Case not found with ID: {case_id}"
        )
        
    transaction_id = case_row["transaction_id"]
    old_status = case_row["status"]
    old_assignee = case_row["assigned_to"]
    old_notes = case_row["notes"]

    updates = []
    params = []
    
    if payload.status is not None:
        new_status = payload.status.upper()
        if new_status not in ["OPEN", "UNDER_REVIEW", "RESOLVED", "ESCALATED"]:
            conn.close()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid status. Must be OPEN, UNDER_REVIEW, RESOLVED, or ESCALATED"
            )
        updates.append("status = ?")
        params.append(new_status)
        
        # If status changes to RESOLVED, set closed_at
        if new_status == "RESOLVED":
            updates.append("closed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')")
        elif old_status == "RESOLVED" and new_status != "RESOLVED":
            updates.append("closed_at = NULL")
            
    if payload.assigned_to is not None:
        updates.append("assigned_to = ?")
        params.append(payload.assigned_to if payload.assigned_to != "" else None)
        
    if payload.notes is not None:
        # Append to existing notes or replace
        updated_notes = (old_notes + "\n" + payload.notes) if old_notes else payload.notes
        updates.append("notes = ?")
        params.append(updated_notes)

    if not updates:
        conn.close()
        return {"message": "No changes requested"}

    params.append(case_id)
    query = f"UPDATE cases SET {', '.join(updates)} WHERE id = ?"
    cursor.execute(query, tuple(params))
    conn.commit()
    conn.close()

    # Log audit event for case status change
    audit_meta = {
        "case_id": case_id,
        "updates": payload.dict(exclude_none=True)
    }
    log_audit_event(transaction_id, "CASE_STATUS_CHANGED", audit_meta)
    
    return {"message": f"Case {case_id} updated successfully", "updated_fields": audit_meta["updates"]}

@app.post("/api/v1/cases/{case_id}/notes")
def add_case_note(case_id: int, payload: CaseNotePayload):
    """
    Appends a note to the case history.
    Triggers an audit log.
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT transaction_id, notes FROM cases WHERE id = ?", (case_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Case not found with ID: {case_id}"
        )
        
    transaction_id = row["transaction_id"]
    old_notes = row["notes"]
    new_notes = (old_notes + "\n" + payload.notes) if old_notes else payload.notes
    
    cursor.execute("UPDATE cases SET notes = ? WHERE id = ?", (new_notes, case_id))
    conn.commit()
    conn.close()
    
    # Audit log
    log_audit_event(transaction_id, "CASE_NOTE_ADDED", {
        "case_id": case_id,
        "note": payload.notes
    })
    
    return {"message": "Note added to case successfully"}

# ----------------- ALERTS -----------------

@app.get("/api/v1/alerts")
def list_alerts(status_filter: Optional[str] = None):
    """Lists all alerts, optionally filtered by status."""
    conn = get_connection()
    cursor = conn.cursor()
    if status_filter:
        cursor.execute("""
            SELECT id, transaction_id, alert_type, status, created_at
            FROM alerts WHERE status = ?
            ORDER BY created_at DESC
        """, (status_filter.upper(),))
    else:
        cursor.execute("""
            SELECT id, transaction_id, alert_type, status, created_at
            FROM alerts
            ORDER BY created_at DESC
        """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.patch("/api/v1/alerts/{alert_id}")
def update_alert(alert_id: int, payload: AlertUpdatePayload):
    """
    Updates an alert's status (OPEN/CLOSED).
    Triggers an audit log.
    """
    new_status = payload.status.upper()
    if new_status not in ["OPEN", "CLOSED"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Status must be OPEN or CLOSED"
        )
        
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT transaction_id, alert_type, status FROM alerts WHERE id = ?", (alert_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Alert not found with ID: {alert_id}"
        )
        
    transaction_id = row["transaction_id"]
    
    cursor.execute("UPDATE alerts SET status = ? WHERE id = ?", (new_status, alert_id))
    conn.commit()
    conn.close()
    
    log_audit_event(transaction_id, "ALERT_STATUS_CHANGED", {
        "alert_id": alert_id,
        "alert_type": row["alert_type"],
        "old_status": row["status"],
        "new_status": new_status
    })
    
    return {"message": f"Alert {alert_id} status updated to {new_status}"}

# ----------------- CONFIGURATION ENDPOINTS -----------------

@app.get("/api/v1/rules")
def get_rules():
    """Retrieves all risk evaluation rules."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, risk_points, description, is_active FROM rules")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.patch("/api/v1/rules/{rule_name}")
def update_rule(rule_name: str, payload: RuleUpdatePayload):
    """
    Updates configuration of a rule (active state, points, description).
    Triggers a system audit log.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, risk_points, is_active FROM rules WHERE name = ?", (rule_name.upper(),))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Rule not found: {rule_name}"
        )
        
    updates = ["risk_points = ?", "is_active = ?"]
    params = [payload.risk_points, 1 if payload.is_active else 0]
    
    if payload.description is not None:
        updates.append("description = ?")
        params.append(payload.description)
        
    params.append(rule_name.upper())
    cursor.execute(f"UPDATE rules SET {', '.join(updates)} WHERE name = ?", tuple(params))
    conn.commit()
    conn.close()
    
    # Audit log this rule change (linked to SYSTEM transaction_id: 'SYSTEM')
    log_audit_event("SYSTEM", "RULE_CONFIG_CHANGED", {
        "rule_name": rule_name.upper(),
        "risk_points": payload.risk_points,
        "is_active": payload.is_active,
        "description": payload.description
    })
    
    return {"message": f"Rule {rule_name} updated successfully"}

@app.get("/api/v1/country-risk")
def list_country_risk():
    """Retrieves all registered countries and their risk score."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT country_code, risk_score FROM country_risk ORDER BY risk_score DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.post("/api/v1/country-risk")
def upsert_country_risk(payload: CountryRiskPayload):
    """
    Creates or updates the risk score for a country code.
    Triggers a system audit log.
    """
    country_code = payload.country_code.upper()
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO country_risk (country_code, risk_score) VALUES (?, ?)", 
                   (country_code, payload.risk_score))
    conn.commit()
    conn.close()
    
    log_audit_event("SYSTEM", "COUNTRY_RISK_CHANGED", {
        "country_code": country_code,
        "risk_score": payload.risk_score
    })
    
    return {"message": f"Country risk for {country_code} updated to {payload.risk_score}"}

@app.get("/api/v1/watchlist")
def list_watchlist():
    """Lists all watchlist entities."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, entity_name, entity_type, is_active FROM watchlist")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.post("/api/v1/watchlist")
def add_watchlist_entity(payload: WatchlistPayload):
    """
    Adds an entity to the screening watchlist.
    Triggers a system audit log.
    """
    entity_name = payload.entity_name.strip()
    entity_type = payload.entity_type.upper()
    if entity_type not in ["INDIVIDUAL", "CORPORATION"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Entity type must be INDIVIDUAL or CORPORATION"
        )
        
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO watchlist (entity_name, entity_type, is_active) VALUES (?, ?, 1)",
                       (entity_name, entity_type))
        entity_id = cursor.lastrowid
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Entity '{entity_name}' already exists on watchlist."
        )
        
    conn.close()
    
    log_audit_event("SYSTEM", "WATCHLIST_ENTITY_ADDED", {
        "entity_id": entity_id,
        "entity_name": entity_name,
        "entity_type": entity_type
    })
    
    return {"message": f"Entity '{entity_name}' added to watchlist", "id": entity_id}

@app.delete("/api/v1/watchlist/{entity_id}")
def delete_watchlist_entity(entity_id: int):
    """
    Removes an entity from the watchlist by ID.
    Triggers a system audit log.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT entity_name, entity_type FROM watchlist WHERE id = ?", (entity_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Watchlist entity not found with ID: {entity_id}"
        )
        
    entity_name = row["entity_name"]
    entity_type = row["entity_type"]
    
    cursor.execute("DELETE FROM watchlist WHERE id = ?", (entity_id,))
    conn.commit()
    conn.close()
    
    log_audit_event("SYSTEM", "WATCHLIST_ENTITY_REMOVED", {
        "entity_id": entity_id,
        "entity_name": entity_name,
        "entity_type": entity_type
    })
    
    return {"message": f"Entity '{entity_name}' removed from watchlist"}

# Serve dashboard static files
app.mount("/static", StaticFiles(directory="public"), name="static")

@app.get("/")
def serve_dashboard():
    """Serves the dashboard index.html."""
    return FileResponse("public/index.html")
