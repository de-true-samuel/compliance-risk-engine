import json
from src.db.connection import get_connection
from src.services.watchlist import screen_watchlist
from src.services.geo import get_country_risk_score
from src.services.velocity import check_velocity
from src.services.rules import evaluate_rules
from src.services.audit import log_audit_event

def process_transaction(tx_payload: dict) -> dict:
    """
    Orchestrates the entire transaction risk assessment process.
    Supports idempotency: returns existing assessment if transaction_id has been evaluated.
    Uses a single database transaction to prevent locking and ensure atomicity.
    """
    transaction_id = tx_payload["transaction_id"]

    # 1. Open single connection for the duration of processing
    conn = get_connection()
    
    try:
        # We run the entire evaluation inside a transaction block
        with conn:
            cursor = conn.cursor()
            
            # Idempotency Check
            cursor.execute("""
                SELECT ra.score, ra.decision, ra.risk_category, ra.triggered_rules, c.id as case_id
                FROM risk_assessments ra
                LEFT JOIN cases c ON c.transaction_id = ra.transaction_id
                WHERE ra.transaction_id = ?
            """, (transaction_id,))
            existing_ra = cursor.fetchone()
            
            if existing_ra:
                # Return existing decision payload
                rules_list = json.loads(existing_ra["triggered_rules"])
                rule_names = [r["name"] for r in rules_list]
                
                # Gather alert types
                cursor.execute("SELECT alert_type FROM alerts WHERE transaction_id = ?", (transaction_id,))
                alerts = [r["alert_type"] for r in cursor.fetchall()]

                return {
                    "transaction_id": transaction_id,
                    "risk_score": existing_ra["score"],
                    "risk_category": existing_ra["risk_category"],
                    "decision": existing_ra["decision"],
                    "triggered_rules": rule_names,
                    "alerts_created": alerts,
                    "case_id": existing_ra["case_id"],
                    "reused_existing": True
                }

            # 2. Persist the transaction first
            cursor.execute("""
                INSERT INTO transactions (id, transaction_id, sender, receiver, amount, currency, country_from, country_to, customer_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                transaction_id, # as id
                transaction_id, # as business id
                tx_payload["sender"],
                tx_payload["receiver"],
                tx_payload["amount"],
                tx_payload.get("currency", "USD"),
                tx_payload["source_country"],
                tx_payload["destination_country"],
                tx_payload.get("customer_id", tx_payload["sender"])
            ))

            # Log initial receipt of transaction
            log_audit_event(transaction_id, "TRANSACTION_RECEIVED", tx_payload, conn=conn)

            # 3. Gather Risk Components (using the open connection conn)
            # Watchlist screening
            watchlist_result = screen_watchlist(tx_payload["sender"], tx_payload["receiver"], conn=conn)
            if watchlist_result["matched"]:
                log_audit_event(transaction_id, "WATCHLIST_MATCH", watchlist_result, conn=conn)

            # Geographic Risk
            country_score = get_country_risk_score(tx_payload["destination_country"], conn=conn)
            log_audit_event(transaction_id, "GEOGRAPHIC_RISK_CHECKED", {
                "destination_country": tx_payload["destination_country"],
                "risk_score": country_score
            }, conn=conn)

            # Velocity Checks
            velocity_result = check_velocity(tx_payload.get("customer_id", tx_payload["sender"]), transaction_id, conn=conn)
            log_audit_event(transaction_id, "VELOCITY_CHECKED", velocity_result, conn=conn)

            # 4. Evaluate Rules Engine
            rules_result = evaluate_rules(tx_payload, velocity_result, country_score, conn=conn)
            triggered_rules = rules_result["triggered_rules"]
            for r in triggered_rules:
                log_audit_event(transaction_id, "RULE_TRIGGERED", {
                    "rule": r["name"],
                    "points_added": r["points"],
                    "description": r["description"]
                }, conn=conn)

            # 5. Aggregate Risk Score
            total_score = rules_result["rule_points"] + watchlist_result["points"] + country_score
            
            log_audit_event(transaction_id, "RISK_CALCULATED", {
                "rule_points": rules_result["rule_points"],
                "watchlist_points": watchlist_result["points"],
                "country_score": country_score,
                "total_score": total_score
            }, conn=conn)

            # Determine Risk Category
            if total_score <= 30:
                risk_category = "LOW"
            elif total_score <= 60:
                risk_category = "MEDIUM"
            else:
                risk_category = "HIGH"

            # Determine Decision
            if total_score < 30:
                decision = "APPROVED"
            elif total_score < 70:
                decision = "REVIEW"
            else:
                decision = "BLOCKED"

            # Watchlist Override: force at least REVIEW
            if watchlist_result["matched"] and decision == "APPROVED":
                decision = "REVIEW"
                log_audit_event(transaction_id, "DECISION_OVERRIDDEN", {
                    "original_decision": "APPROVED",
                    "new_decision": "REVIEW",
                    "reason": "Watchlist Match Override"
                }, conn=conn)

            log_audit_event(transaction_id, "DECISION_MADE", {
                "score": total_score,
                "category": risk_category,
                "decision": decision
            }, conn=conn)

            # 6. Save Risk Assessment to Database
            cursor.execute("""
                INSERT INTO risk_assessments (transaction_id, score, decision, risk_category, triggered_rules)
                VALUES (?, ?, ?, ?, ?)
            """, (
                transaction_id,
                total_score,
                decision,
                risk_category,
                json.dumps(triggered_rules)
            ))

            # 7. Operational Actions (Alerts & Cases)
            alerts_created = []
            case_id = None
            
            if decision in ["REVIEW", "BLOCKED"]:
                alert_types = []
                if watchlist_result["matched"]:
                    alert_types.append("WATCHLIST_MATCH")
                if any(r["name"] == "HIGH_AMOUNT" for r in triggered_rules):
                    alert_types.append("HIGH_AMOUNT")
                if any(r["name"] == "RAPID_TRANSFERS" for r in triggered_rules):
                    alert_types.append("VELOCITY_BREACH")
                if country_score >= 25:
                    alert_types.append("HIGH_RISK_TRANSFER")
                    
                if not alert_types:
                    alert_types.append("HIGH_RISK_TRANSFER")

                primary_alert_id = None
                for alert_type in alert_types:
                    cursor.execute("""
                        INSERT INTO alerts (transaction_id, alert_type, status)
                        VALUES (?, ?, 'OPEN')
                    """, (transaction_id, alert_type))
                    alert_row_id = cursor.lastrowid
                    if primary_alert_id is None:
                        primary_alert_id = alert_row_id
                    
                    alerts_created.append(alert_type)
                    log_audit_event(transaction_id, "ALERT_CREATED", {
                        "alert_id": alert_row_id,
                        "alert_type": alert_type
                    }, conn=conn)

                cursor.execute("""
                    INSERT INTO cases (alert_id, transaction_id, status, notes)
                    VALUES (?, ?, 'OPEN', ?)
                """, (
                    primary_alert_id,
                    transaction_id,
                    f"Case generated automatically for transaction {transaction_id} with decision {decision}."
                ))
                case_id = cursor.lastrowid
                
                log_audit_event(transaction_id, "CASE_CREATED", {
                    "case_id": case_id,
                    "status": "OPEN"
                }, conn=conn)

            rule_names = [r["name"] for r in triggered_rules]
            return {
                "transaction_id": transaction_id,
                "risk_score": total_score,
                "risk_category": risk_category,
                "decision": decision,
                "triggered_rules": rule_names,
                "alerts_created": alerts_created,
                "case_id": case_id
            }
            
    except Exception as e:
        # With block automatically rolls back on exception, but we make sure to close the conn
        raise e
    finally:
        # Always close connection at the very end
        conn.close()
