// Client-side Dashboard Logic for Compliance Risk Engine

document.addEventListener("DOMContentLoaded", () => {
    // Current application state
    const state = {
        activeTab: "tab-cases",
        selectedCaseId: null,
        lastTransactionId: null
    };

    // DOM Elements
    const tabButtons = document.querySelectorAll(".tab-btn");
    const tabContents = document.querySelectorAll(".tab-content");
    const simulatorForm = document.getElementById("simulator-form");
    const txIdInput = document.getElementById("tx-id");
    const btnGenTxId = document.getElementById("btn-gen-txid");
    const casesList = document.getElementById("cases-list");
    const alertsList = document.getElementById("alerts-list");
    const timelineList = document.getElementById("timeline-list");
    const timelineTxIdInput = document.getElementById("timeline-tx-id");
    const btnLoadTimeline = document.getElementById("btn-load-timeline");
    const btnRefreshAlerts = document.getElementById("btn-refresh-alerts");
    const caseStatusFilter = document.getElementById("case-status-filter");
    
    // Case Detail Elements
    const caseDetailPanel = document.getElementById("case-detail-panel");
    const btnCloseCaseDetail = document.getElementById("btn-close-case-detail");
    const cdId = document.getElementById("cd-id");
    const cdTxid = document.getElementById("cd-txid");
    const cdSender = document.getElementById("cd-sender");
    const cdReceiver = document.getElementById("cd-receiver");
    const cdAmount = document.getElementById("cd-amount");
    const cdScore = document.getElementById("cd-score");
    const cdCategory = document.getElementById("cd-category");
    const cdRoute = document.getElementById("cd-route");
    const cdOpened = document.getElementById("cd-opened");
    const cdClosed = document.getElementById("cd-closed");
    const cdRules = document.getElementById("cd-rules");
    const cdAssignee = document.getElementById("cd-assignee");
    const cdStatus = document.getElementById("cd-status");
    const cdNotes = document.getElementById("cd-notes");
    const cdNewNote = document.getElementById("cd-new-note");
    const btnSaveCaseChanges = document.getElementById("btn-save-case-changes");

    // Config Elements
    const configRulesTbody = document.getElementById("config-rules-tbody");
    const watchlistChips = document.getElementById("watchlist-chips");
    const watchlistForm = document.getElementById("config-watchlist-form");
    const countryForm = document.getElementById("config-country-form");
    const countryBadges = document.getElementById("country-badges");

    // Template Buttons
    const btnTmplNormal = document.getElementById("btn-tmpl-normal");
    const btnTmplHigh = document.getElementById("btn-tmpl-high");
    const btnTmplWatchlist = document.getElementById("btn-tmpl-watchlist");
    const btnTmplGeo = document.getElementById("btn-tmpl-geo");
    const btnTmplVelocity = document.getElementById("btn-tmpl-velocity");

    // Stats Elements
    const statTotalTx = document.getElementById("stat-total-tx");
    const statActiveAlerts = document.getElementById("stat-active-alerts");
    const statOpenCases = document.getElementById("stat-open-cases");
    const statBlockedRate = document.getElementById("stat-blocked-rate");

    // API Helpers
    const API_BASE = "/api/v1";

    const apiFetch = async (path, options = {}) => {
        try {
            const res = await fetch(`${API_BASE}${path}`, options);
            if (!res.ok) {
                const data = await res.json();
                throw new Error(data.detail || `HTTP error ${res.status}`);
            }
            return await res.json();
        } catch (err) {
            console.error(`API Error on ${path}:`, err);
            alert(`Error: ${err.message}`);
            throw err;
        }
    };

    // Generate random transaction ID
    const generateTxId = () => {
        const rand = Math.floor(100000 + Math.random() * 900000);
        return `TX-${rand}`;
    };

    const resetTxId = () => {
        txIdInput.value = generateTxId();
    };

    btnGenTxId.addEventListener("click", resetTxId);
    resetTxId();

    // ----------------- TAB NAVIGATION -----------------
    tabButtons.forEach(btn => {
        btn.addEventListener("click", () => {
            const targetTab = btn.getAttribute("data-tab");
            
            tabButtons.forEach(b => b.classList.remove("active"));
            tabContents.forEach(c => c.classList.remove("active"));

            btn.classList.add("active");
            document.getElementById(targetTab).classList.add("active");
            state.activeTab = targetTab;

            if (targetTab === "tab-cases") loadCases();
            if (targetTab === "tab-alerts") loadAlerts();
            if (targetTab === "tab-config") loadConfig();
        });
    });

    // ----------------- QUICK TEMPLATES -----------------
    btnTmplNormal.addEventListener("click", () => {
        resetTxId();
        document.getElementById("customer-id").value = "cust_" + Math.floor(Math.random() * 100);
        document.getElementById("sender-name").value = "Sarah Connor";
        document.getElementById("receiver-name").value = "John Connor";
        document.getElementById("tx-amount").value = "250.00";
        document.getElementById("source-country").value = "US";
        document.getElementById("dest-country").value = "UK";
    });

    btnTmplHigh.addEventListener("click", () => {
        resetTxId();
        document.getElementById("customer-id").value = "cust_vip_" + Math.floor(Math.random() * 10);
        document.getElementById("sender-name").value = "Bruce Wayne";
        document.getElementById("receiver-name").value = "Alfred Pennyworth";
        document.getElementById("tx-amount").value = "12500.00";
        document.getElementById("source-country").value = "US";
        document.getElementById("dest-country").value = "UK";
    });

    btnTmplWatchlist.addEventListener("click", () => {
        resetTxId();
        document.getElementById("customer-id").value = "cust_risky_9";
        document.getElementById("sender-name").value = "Risky Corp"; // Watchlist entity
        document.getElementById("receiver-name").value = "John Doe"; // Watchlist entity
        document.getElementById("tx-amount").value = "850.00";
        document.getElementById("source-country").value = "US";
        document.getElementById("dest-country").value = "NG";
    });

    btnTmplGeo.addEventListener("click", () => {
        resetTxId();
        document.getElementById("customer-id").value = "cust_geo_8";
        document.getElementById("sender-name").value = "Tony Stark";
        document.getElementById("receiver-name").value = "Peter Parker";
        document.getElementById("tx-amount").value = "450.00";
        document.getElementById("source-country").value = "US";
        document.getElementById("dest-country").value = "XX"; // High risk country
    });

    btnTmplVelocity.addEventListener("click", () => {
        resetTxId();
        document.getElementById("customer-id").value = "cust_spammer";
        document.getElementById("sender-name").value = "Flash Gordon";
        document.getElementById("receiver-name").value = "Dale Arden";
        document.getElementById("tx-amount").value = "15.00";
        document.getElementById("source-country").value = "US";
        document.getElementById("dest-country").value = "US";
    });

    // ----------------- TRANSACTION EVALUATION -----------------
    simulatorForm.addEventListener("submit", async (e) => {
        e.preventDefault();

        const payload = {
            transaction_id: txIdInput.value.trim(),
            sender: document.getElementById("sender-name").value.trim(),
            receiver: document.getElementById("receiver-name").value.trim(),
            amount: parseFloat(document.getElementById("tx-amount").value),
            currency: document.getElementById("tx-currency").value.trim(),
            source_country: document.getElementById("source-country").value.trim().toUpperCase(),
            destination_country: document.getElementById("dest-country").value.trim().toUpperCase(),
            customer_id: document.getElementById("customer-id").value.trim()
        };

        try {
            const btnSubmit = document.getElementById("btn-submit-tx");
            btnSubmit.disabled = true;
            btnSubmit.innerText = "Evaluating...";

            const res = await apiFetch("/transactions", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });

            state.lastTransactionId = res.transaction_id;
            displayResult(res);
            loadStats();
            
            // Auto reload current tab lists
            if (state.activeTab === "tab-cases") loadCases();
            if (state.activeTab === "tab-alerts") loadAlerts();
            
            // Auto-fill timeline search input
            timelineTxIdInput.value = res.transaction_id;

        } catch (err) {
            // Error alert handled by apiFetch
        } finally {
            const btnSubmit = document.getElementById("btn-submit-tx");
            btnSubmit.disabled = false;
            btnSubmit.innerText = "Evaluate Transaction";
        }
    });

    const displayResult = (res) => {
        const panel = document.getElementById("panel-result");
        panel.classList.remove("hidden");

        const decisionCard = document.getElementById("result-decision-container");
        const decisionText = document.getElementById("res-decision");
        const scoreText = document.getElementById("res-score");
        const categoryText = document.getElementById("res-category");
        const txIdText = document.getElementById("res-tx-id");
        const rulesDiv = document.getElementById("res-rules");
        const alertsDiv = document.getElementById("res-alerts");
        const caseDiv = document.getElementById("res-case-id");
        const cacheBadge = document.getElementById("res-reused");

        // Set decision styles
        decisionCard.className = "result-decision-card";
        if (res.decision === "APPROVED") {
            decisionCard.classList.add("decision-approved");
        } else if (res.decision === "REVIEW") {
            decisionCard.classList.add("decision-review");
        } else if (res.decision === "BLOCKED") {
            decisionCard.classList.add("decision-blocked");
        }

        decisionText.innerText = res.decision;
        scoreText.innerText = res.risk_score;
        categoryText.innerText = `${res.risk_category} RISK`;
        txIdText.innerText = res.transaction_id;

        // Cache usage indicator
        if (res.reused_existing) {
            cacheBadge.classList.remove("hidden");
        } else {
            cacheBadge.classList.add("hidden");
        }

        // Rules mapping
        rulesDiv.innerHTML = "";
        if (res.triggered_rules && res.triggered_rules.length > 0) {
            res.triggered_rules.forEach(rule => {
                const span = document.createElement("span");
                span.className = "rule-pill";
                span.innerText = rule;
                rulesDiv.appendChild(span);
            });
        } else {
            rulesDiv.innerHTML = '<span class="empty-text">None</span>';
        }

        // Alerts mapping
        alertsDiv.innerHTML = "";
        if (res.alerts_created && res.alerts_created.length > 0) {
            res.alerts_created.forEach(alt => {
                const span = document.createElement("span");
                span.className = "alert-pill";
                span.innerText = alt;
                alertsDiv.appendChild(span);
            });
        } else {
            alertsDiv.innerHTML = '<span class="empty-text">None</span>';
        }

        // Case assignment
        if (res.case_id) {
            document.getElementById("res-case-item").classList.remove("hidden");
            caseDiv.innerText = `Case #${res.case_id}`;
        } else {
            document.getElementById("res-case-item").classList.add("hidden");
        }

        // Scroll into view
        panel.scrollIntoView({ behavior: "smooth" });
    };

    // ----------------- AUDIT TIMELINE -----------------
    const loadTimeline = async (txId) => {
        if (!txId) return;
        timelineList.innerHTML = '<div class="loading">Fetching audit trail...</div>';
        
        try {
            const logs = await apiFetch(`/transactions/${txId}/audit-logs`);
            
            timelineList.innerHTML = "";
            if (logs.length === 0) {
                timelineList.innerHTML = `
                    <div class="timeline-empty-state">
                        <div class="timeline-empty-icon">❌</div>
                        <p>No audit logs found for Transaction ID: "${txId}"</p>
                    </div>`;
                return;
            }

            logs.forEach(log => {
                const div = document.createElement("div");
                div.className = "timeline-item";
                
                // Set specific timeline styles based on type
                if (log.event_type.includes("RULE")) div.classList.add("rule");
                else if (log.event_type.includes("WATCHLIST")) div.classList.add("watchlist");
                else if (log.event_type.includes("DECISION")) div.classList.add("decision");
                else if (log.event_type.includes("ALERT") || log.event_type.includes("CASE")) div.classList.add("alert");

                const timeStr = new Date(log.timestamp).toLocaleTimeString();
                const metaStr = log.metadata ? JSON.stringify(log.metadata, null, 2) : "";

                div.innerHTML = `
                    <div class="timeline-time">${timeStr}</div>
                    <div class="timeline-title">${log.event_type}</div>
                    ${metaStr ? `<pre class="timeline-meta">${metaStr}</pre>` : ""}
                `;
                timelineList.appendChild(div);
            });

        } catch (err) {
            timelineList.innerHTML = `<div class="loading text-danger">Failed to load timeline: ${err.message}</div>`;
        }
    };

    btnLoadTimeline.addEventListener("click", () => {
        loadTimeline(timelineTxIdInput.value.trim());
    });

    document.getElementById("btn-view-audit").addEventListener("click", () => {
        document.getElementById("tab-btn-timeline").click();
        timelineTxIdInput.value = state.lastTransactionId;
        loadTimeline(state.lastTransactionId);
    });

    // ----------------- STATS LOADING -----------------
    const loadStats = async () => {
        try {
            // Since we added custom endpoints, let's look up general summaries from DB.
            // We can fetch list of cases & alerts to count. Let's do it this way dynamically.
            const cases = await apiFetch("/cases");
            const alerts = await apiFetch("/alerts");
            
            // To get total transaction count, we can fetch all audit events of type TRANSACTION_RECEIVED
            // Or let's calculate based on unique tx IDs we find. For an MVP, we can count total cases & alerts
            // Let's call /api/v1/stats if we implement it. Let's implement it! Let's write the JS to call it.
            const stats = await apiFetch("/stats");
            
            statTotalTx.innerText = stats.total_tx;
            statActiveAlerts.innerText = stats.total_alerts;
            statOpenCases.innerText = stats.open_cases;
            
            const blockedPct = stats.total_tx > 0 ? ((stats.blocked_tx / stats.total_tx) * 100).toFixed(1) : "0.0";
            statBlockedRate.innerText = `${blockedPct}%`;

        } catch (err) {
            console.error("Failed to load stats", err);
        }
    };

    // ----------------- CASES LIST & DETAILS -----------------
    const loadCases = async () => {
        casesList.innerHTML = '<div class="loading">Loading cases...</div>';
        caseDetailPanel.classList.add("hidden");
        
        try {
            const filter = caseStatusFilter.value;
            const query = filter ? `?status_filter=${filter}` : "";
            const cases = await apiFetch(`/cases${query}`);

            casesList.innerHTML = "";
            if (cases.length === 0) {
                casesList.innerHTML = '<div class="timeline-empty-state"><p>No active cases match filter.</p></div>';
                return;
            }

            cases.forEach(c => {
                const card = document.createElement("div");
                card.className = "case-card";
                card.dataset.id = c.id;

                const amountFormatted = new Intl.NumberFormat('en-US', { style: 'currency', currency: c.currency || 'USD' }).format(c.amount);
                
                card.innerHTML = `
                    <div class="case-card-left">
                        <span class="case-card-title">Case #${c.id} - ${c.sender} &rarr; ${c.receiver}</span>
                        <span class="case-card-meta">Tx: ${c.transaction_id} | Amount: ${amountFormatted} | Opened: ${new Date(c.opened_at).toLocaleDateString()}</span>
                    </div>
                    <div class="case-card-right">
                        <span class="badge">Score: ${c.risk_score}</span>
                        <span class="status-pill status-${c.status.toLowerCase().replace('_', '-')}">${c.status}</span>
                    </div>
                `;

                card.addEventListener("click", () => {
                    showCaseDetail(c.id);
                });
                
                casesList.appendChild(card);
            });
        } catch (err) {
            casesList.innerHTML = `<div class="loading text-danger">Failed to load cases: ${err.message}</div>`;
        }
    };

    caseStatusFilter.addEventListener("change", loadCases);

    const showCaseDetail = async (caseId) => {
        state.selectedCaseId = caseId;
        caseDetailPanel.classList.remove("hidden");
        
        try {
            const c = await apiFetch(`/cases/${caseId}`);
            
            cdId.innerText = c.id;
            cdTxid.innerText = c.transaction_id;
            cdSender.innerText = c.sender;
            cdReceiver.innerText = c.receiver;
            cdAmount.innerText = new Intl.NumberFormat('en-US', { style: 'currency', currency: c.currency || 'USD' }).format(c.amount);
            
            cdScore.innerText = c.risk_score;
            cdScore.className = `badge ${c.risk_score >= 70 ? 'text-danger' : 'text-warning'}`;
            cdCategory.innerText = c.risk_category;
            cdRoute.innerText = `${c.country_from} &rarr; ${c.country_to}`;
            cdOpened.innerText = new Date(c.opened_at).toLocaleString();
            cdClosed.innerText = c.closed_at ? new Date(c.closed_at).toLocaleString() : "-";
            
            const rules = JSON.parse(c.triggered_rules || "[]");
            cdRules.innerHTML = rules.length > 0 ? rules.map(r => `<span class="rule-pill">${r.name}</span>`).join(" ") : "None";

            cdAssignee.value = c.assigned_to || "";
            cdStatus.value = c.status;
            cdNotes.innerText = c.notes || "No analyst investigation logs recorded yet.";
            cdNewNote.value = "";

            caseDetailPanel.scrollIntoView({ behavior: "smooth" });

        } catch (err) {
            caseDetailPanel.classList.add("hidden");
        }
    };

    btnCloseCaseDetail.addEventListener("click", () => {
        caseDetailPanel.classList.add("hidden");
        state.selectedCaseId = null;
    });

    btnSaveCaseChanges.addEventListener("click", async () => {
        if (!state.selectedCaseId) return;

        const payload = {
            status: cdStatus.value,
            assigned_to: cdAssignee.value.trim(),
            notes: cdNewNote.value.trim() !== "" ? cdNewNote.value.trim() : null
        };

        try {
            btnSaveCaseChanges.disabled = true;
            btnSaveCaseChanges.innerText = "Applying...";

            await apiFetch(`/cases/${state.selectedCaseId}`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });

            // Reload cases and refresh detail view
            await showCaseDetail(state.selectedCaseId);
            await loadCases();
            await loadStats();

        } catch (err) {
            // error alert handled
        } finally {
            btnSaveCaseChanges.disabled = false;
            btnSaveCaseChanges.innerText = "Apply Case Changes";
        }
    });

    // ----------------- ALERTS QUEUE -----------------
    const loadAlerts = async () => {
        alertsList.innerHTML = '<div class="loading">Loading alerts...</div>';
        
        try {
            const alerts = await apiFetch("/alerts");
            alertsList.innerHTML = "";

            if (alerts.length === 0) {
                alertsList.innerHTML = '<div class="timeline-empty-state"><p>No alerts in queue.</p></div>';
                return;
            }

            alerts.forEach(a => {
                const card = document.createElement("div");
                card.className = "alert-card";
                
                card.innerHTML = `
                    <div class="alert-card-left">
                        <span class="case-card-title text-warning">${a.alert_type}</span>
                        <span class="alert-card-meta">Transaction: ${a.transaction_id} | Created: ${new Date(a.created_at).toLocaleString()}</span>
                    </div>
                    <div class="alert-card-right">
                        <span class="status-pill ${a.status === 'OPEN' ? 'status-under-review' : 'status-resolved'}">${a.status}</span>
                        ${a.status === 'OPEN' ? `<button class="btn btn-sm btn-outline btn-close-alert" data-id="${a.id}">Resolve</button>` : ''}
                    </div>
                `;

                // Add resolve button handler
                const btnResolve = card.querySelector(".btn-close-alert");
                if (btnResolve) {
                    btnResolve.addEventListener("click", async (e) => {
                        e.stopPropagation();
                        await resolveAlert(a.id);
                    });
                }

                // Clicking the alert card redirects to timeline trace
                card.addEventListener("click", () => {
                    document.getElementById("tab-btn-timeline").click();
                    timelineTxIdInput.value = a.transaction_id;
                    loadTimeline(a.transaction_id);
                });

                alertsList.appendChild(card);
            });

        } catch (err) {
            alertsList.innerHTML = `<div class="loading text-danger">Failed to load alerts: ${err.message}</div>`;
        }
    };

    const resolveAlert = async (alertId) => {
        try {
            await apiFetch(`/alerts/${alertId}`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ status: "CLOSED" })
            });
            await loadAlerts();
            await loadStats();
        } catch (err) {
            // Handled
        }
    };

    btnRefreshAlerts.addEventListener("click", loadAlerts);

    // ----------------- CONFIGURATION TAB -----------------
    const loadConfig = async () => {
        loadConfigRules();
        loadWatchlist();
        loadCountryRisks();
    };

    const loadConfigRules = async () => {
        configRulesTbody.innerHTML = '<tr><td colspan="5">Loading rules...</td></tr>';
        
        try {
            const rules = await apiFetch("/rules");
            configRulesTbody.innerHTML = "";

            rules.forEach(r => {
                const tr = document.createElement("tr");
                tr.innerHTML = `
                    <td><strong>${r.name}</strong></td>
                    <td>
                        <input type="number" class="form-control input-sm rule-pts-input" data-name="${r.name}" value="${r.risk_points}" min="0" max="100" style="width: 80px;">
                    </td>
                    <td>${r.description || "-"}</td>
                    <td>
                        <span class="status-pill ${r.is_active ? 'status-resolved' : 'status-open'}">${r.is_active ? 'Active' : 'Disabled'}</span>
                    </td>
                    <td>
                        <button class="btn btn-sm btn-secondary btn-update-rule" data-name="${r.name}" data-active="${r.is_active}">Save Changes</button>
                        <button class="btn btn-sm btn-outline btn-toggle-rule" data-name="${r.name}" data-active="${r.is_active}">
                            ${r.is_active ? 'Disable' : 'Enable'}
                        </button>
                    </td>
                `;

                // Save changes handler
                tr.querySelector(".btn-update-rule").addEventListener("click", async (e) => {
                    const ruleName = e.target.getAttribute("data-name");
                    const is_active = e.target.getAttribute("data-active") === "1";
                    const risk_points = parseInt(tr.querySelector(".rule-pts-input").value);
                    await updateRuleConfig(ruleName, risk_points, is_active);
                });

                // Toggle active state handler
                tr.querySelector(".btn-toggle-rule").addEventListener("click", async (e) => {
                    const ruleName = e.target.getAttribute("data-name");
                    const was_active = e.target.getAttribute("data-active") === "1";
                    const risk_points = parseInt(tr.querySelector(".rule-pts-input").value);
                    await updateRuleConfig(ruleName, risk_points, !was_active);
                });

                configRulesTbody.appendChild(tr);
            });

        } catch (err) {
            configRulesTbody.innerHTML = '<tr><td colspan="5" class="text-danger">Failed to load rules registry.</td></tr>';
        }
    };

    const updateRuleConfig = async (ruleName, riskPoints, isActive) => {
        try {
            await apiFetch(`/rules/${ruleName}`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    risk_points: riskPoints,
                    is_active: isActive
                })
            });
            await loadConfigRules();
        } catch (err) {
            // Handled
        }
    };

    const loadWatchlist = async () => {
        watchlistChips.innerHTML = "Loading...";
        
        try {
            const list = await apiFetch("/watchlist");
            watchlistChips.innerHTML = "";

            if (list.length === 0) {
                watchlistChips.innerHTML = '<span class="empty-text">Watchlist is empty.</span>';
                return;
            }

            list.forEach(w => {
                const chip = document.createElement("div");
                chip.className = "chip";
                chip.innerHTML = `
                    <span><strong>${w.entity_name}</strong> (${w.entity_type})</span>
                    <button class="chip-btn-remove" data-id="${w.id}">&times;</button>
                `;

                chip.querySelector(".chip-btn-remove").addEventListener("click", async (e) => {
                    const id = e.target.getAttribute("data-id");
                    if (confirm(`Remove '${w.entity_name}' from screening watchlist?`)) {
                        await deleteWatchlistEntity(id);
                    }
                });

                watchlistChips.appendChild(chip);
            });

        } catch (err) {
            watchlistChips.innerHTML = '<span class="text-danger">Failed to load watchlist.</span>';
        }
    };

    watchlistForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const inputName = document.getElementById("wl-name");
        const selectType = document.getElementById("wl-type");

        const payload = {
            entity_name: inputName.value.trim(),
            entity_type: selectType.value
        };

        try {
            await apiFetch("/watchlist", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            inputName.value = "";
            await loadWatchlist();
        } catch (err) {
            // Handled
        }
    });

    const deleteWatchlistEntity = async (entityId) => {
        try {
            await apiFetch(`/watchlist/${entityId}`, { method: "DELETE" });
            await loadWatchlist();
        } catch (err) {
            // Handled
        }
    };

    const loadCountryRisks = async () => {
        countryBadges.innerHTML = "Loading...";
        
        try {
            const countries = await apiFetch("/country-risk");
            countryBadges.innerHTML = "";

            if (countries.length === 0) {
                countryBadges.innerHTML = '<span class="empty-text">No geographic configurations found.</span>';
                return;
            }

            countries.forEach(c => {
                const badge = document.createElement("div");
                badge.className = "country-badge";
                
                // Color formatting based on risk
                let colorClass = "text-success";
                if (c.risk_score >= 60) colorClass = "text-danger";
                else if (c.risk_score >= 25) colorClass = "text-warning";

                badge.innerHTML = `
                    <span><strong>${c.country_code}</strong>: <span class="${colorClass}">${c.risk_score} pts</span></span>
                `;
                countryBadges.appendChild(badge);
            });

        } catch (err) {
            countryBadges.innerHTML = '<span class="text-danger">Failed to load country risks.</span>';
        }
    };

    countryForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const inputCode = document.getElementById("country-code");
        const inputScore = document.getElementById("country-score");

        const payload = {
            country_code: inputCode.value.trim().toUpperCase(),
            risk_score: parseInt(inputScore.value)
        };

        try {
            await apiFetch("/country-risk", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            inputCode.value = "";
            inputScore.value = "";
            await loadCountryRisks();
        } catch (err) {
            // Handled
        }
    });

    // ----------------- INITIALIZATION -----------------
    loadStats();
    loadCases();

    // Auto reload stats and updates every 10 seconds to keep UI alive
    setInterval(() => {
        loadStats();
        if (state.activeTab === "tab-cases" && !state.selectedCaseId) loadCases();
        if (state.activeTab === "tab-alerts") loadAlerts();
    }, 10000);
});
