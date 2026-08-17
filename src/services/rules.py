from src.db.connection import get_connection

def evaluate_rules(tx: dict, velocity: dict, country_score: int, conn = None) -> dict:
    """
    Evaluates all active rules against the transaction and context.
    Returns a dict containing:
    - triggered_rules: list of rules that fired (name, description, points)
    - rule_points: sum of points from triggered rules
    """
    should_close = False
    if conn is None:
        conn = get_connection()
        should_close = True
        
    cursor = conn.cursor()
    cursor.execute("SELECT name, risk_points, description FROM rules WHERE is_active = 1")
    active_rules = {row["name"]: dict(row) for row in cursor.fetchall()}
    
    if should_close:
        conn.close()

    triggered = []
    rule_points = 0

    # Rule 1: HIGH_AMOUNT (amount > 10000)
    if "HIGH_AMOUNT" in active_rules:
        rule_def = active_rules["HIGH_AMOUNT"]
        if tx["amount"] > 10000:
            triggered.append({
                "name": "HIGH_AMOUNT",
                "description": rule_def["description"],
                "points": rule_def["risk_points"]
            })
            rule_points += rule_def["risk_points"]

    # Rule 2: RAPID_TRANSFERS (velocity_10m >= 5)
    if "RAPID_TRANSFERS" in active_rules:
        rule_def = active_rules["RAPID_TRANSFERS"]
        if velocity["tx_10m"] >= 5:
            triggered.append({
                "name": "RAPID_TRANSFERS",
                "description": rule_def["description"],
                "points": rule_def["risk_points"]
            })
            rule_points += rule_def["risk_points"]

    # Rule 3: HIGH_RISK_COUNTRY (destination country score >= 25)
    if "HIGH_RISK_COUNTRY" in active_rules:
        rule_def = active_rules["HIGH_RISK_COUNTRY"]
        if country_score >= 25:
            triggered.append({
                "name": "HIGH_RISK_COUNTRY",
                "description": f"Destination country {tx['destination_country']} has risk score {country_score} (>= 25)",
                "points": rule_def["risk_points"]
            })
            rule_points += rule_def["risk_points"]

    # Rule 4: NEW_CUSTOMER_LARGE (new customer and amount > 5000)
    if "NEW_CUSTOMER_LARGE" in active_rules:
        rule_def = active_rules["NEW_CUSTOMER_LARGE"]
        if velocity["is_new_customer"] and tx["amount"] > 5000:
            triggered.append({
                "name": "NEW_CUSTOMER_LARGE",
                "description": rule_def["description"],
                "points": rule_def["risk_points"]
            })
            rule_points += rule_def["risk_points"]

    return {
        "triggered_rules": triggered,
        "rule_points": rule_points
    }
