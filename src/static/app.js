(() => {
  "use strict";

  const DECISION_LABELS = {
    approve: "Approved",
    reject: "Rejected",
    needs_more_info: "Needs More Information",
  };

  const PRESETS = {
    "meal-approve": () => ({
      employee_id: "example-employee",
      grade: "G2",
      trip_purpose: "Synthetic site visit",
      travel_start: "2026-12-03",
      travel_end: "2026-12-03",
      submitted_at: "2026-12-05T12:00",
      prior_approval_ref: "",
      manager_note: "",
      bills: [{
        mode: "text",
        text: [
          "Vendor: Example Meal Counter",
          `Bill No: EX-${randomSuffix()}`,
          "Date: 03/12/2026",
          "Category: meal",
          "Item: Lunch  540.00",
          "Subtotal: 540.00",
          "Tax: 27.00",
          "Total: 567.00",
        ].join("\n"),
      }],
    }),
    "weekend-missing-note": () => ({
      employee_id: "example-employee",
      grade: "G2",
      trip_purpose: "Weekend client support",
      travel_start: "2026-12-05",
      travel_end: "2026-12-06",
      submitted_at: "2026-12-07T10:30",
      prior_approval_ref: "",
      manager_note: "",
      bills: [{
        mode: "text",
        text: [
          "Vendor: Saffron Leaf",
          `Bill No: WK-${randomSuffix()}`,
          "Date: 05/12/2026",
          "Category: meal",
          "Subtotal: 420.00",
          "Tax: 21.00",
          "Total: 441.00",
        ].join("\n"),
      }],
    }),
    "unregistered-emp": () => ({
      employee_id: "UNREGISTERED-999",
      grade: "G2",
      trip_purpose: "Field visit",
      travel_start: "2026-12-03",
      travel_end: "2026-12-03",
      submitted_at: "2026-12-04T11:00",
      prior_approval_ref: "",
      manager_note: "",
      bills: [{
        mode: "text",
        text: [
          "Vendor: Canopy Table",
          `Bill No: UNR-${randomSuffix()}`,
          "Date: 03/12/2026",
          "Category: meal",
          "Subtotal: 380.00",
          "Tax: 19.00",
          "Total: 399.00",
        ].join("\n"),
      }],
    }),
    "grade-cap-over": () => ({
      employee_id: "example-employee",
      grade: "G2",
      trip_purpose: "Client dinner",
      travel_start: "2026-12-03",
      travel_end: "2026-12-03",
      submitted_at: "2026-12-04T14:00",
      prior_approval_ref: "",
      manager_note: "",
      bills: [{
        mode: "text",
        text: [
          "Vendor: Blue Lotus Cafe",
          `Bill No: CAP-${randomSuffix()}`,
          "Date: 03/12/2026",
          "Category: meal",
          "GSTIN: 29SYNTH1234A1Z9",
          "Subtotal: 762.00",
          "Tax: 38.01",
          "Total: 800.01",
        ].join("\n"),
      }],
    }),
    "missing-gst": () => ({
      employee_id: "example-employee",
      grade: "G2",
      trip_purpose: "Overnight travel",
      travel_start: "2026-12-03",
      travel_end: "2026-12-04",
      submitted_at: "2026-12-05T09:15",
      prior_approval_ref: "",
      manager_note: "",
      bills: [{
        mode: "text",
        text: [
          "Vendor: Maple Arch Hotel",
          `Bill No: HTL-${randomSuffix()}`,
          "Date: 03/12/2026",
          "Category: hotel",
          "Nights: 1",
          "Subtotal: 2000.00",
          "Tax: 240.00",
          "Total: 2240.00",
        ].join("\n"),
      }],
    }),
  };

  let lastPayloadBundle = null;

  const $ = (sel) => document.querySelector(sel);
  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  };

  function randomSuffix() {
    return Math.random().toString(36).slice(2, 7).toUpperCase();
  }

  function generateClaimId() {
    const now = new Date();
    const stamp = now.toISOString().slice(0, 10).replace(/-/g, "");
    return `CLM-${stamp}-${randomSuffix()}`;
  }

  function formatLocalDatetimeOffset(localValue) {
    if (!localValue) return null;
    const dt = new Date(localValue);
    if (Number.isNaN(dt.getTime())) return null;
    const offsetMin = -dt.getTimezoneOffset();
    const sign = offsetMin >= 0 ? "+" : "-";
    const abs = Math.abs(offsetMin);
    const hh = String(Math.floor(abs / 60)).padStart(2, "0");
    const mm = String(abs % 60).padStart(2, "0");
    return `${localValue}:00${sign}${hh}:${mm}`;
  }

  function defaultLocalDatetime() {
    const now = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(now.getHours())}:${pad(now.getMinutes())}`;
  }

  function showAlert(message, type = "error") {
    const box = $("#global-alert");
    box.textContent = message;
    box.className = `alert ${type === "info" ? "alert-info" : ""}`;
    box.classList.remove("hidden");
  }

  function clearAlert() {
    const box = $("#global-alert");
    box.textContent = "";
    box.classList.add("hidden");
  }

  async function fetchJson(url, options) {
    const response = await fetch(url, options);
    const contentType = response.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await response.json() : await response.text();
    if (!response.ok) {
      const err = new Error(formatErrorDetail(response.status, data));
      err.status = response.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  function formatErrorDetail(status, data) {
    if (typeof data === "string" && data) return `HTTP ${status}: ${data}`;
    if (data && Array.isArray(data.detail)) {
      const parts = data.detail.map((item) => {
        const loc = Array.isArray(item.loc) ? item.loc.join(".") : "input";
        return `${loc}: ${item.msg}`;
      });
      return `Validation error (${status}): ${parts.join("; ")}`;
    }
    if (data && typeof data.detail === "string") return `HTTP ${status}: ${data.detail}`;
    return `Request failed with HTTP ${status}.`;
  }

  async function refreshBackendStatus() {
    const badge = $("#connection-badge");
    const text = $("#connection-text");
    badge.className = "conn-badge conn-checking";
    text.textContent = "Checking API…";
    try {
      const [health, version] = await Promise.all([fetchJson("/health"), fetchJson("/version")]);
      if (health.status === "ok") {
        badge.className = "conn-badge conn-ok";
        text.textContent = "Backend Connected";
      } else {
        badge.className = "conn-badge conn-err";
        text.textContent = "Degraded";
      }
      $("#meta-policy").textContent = `Policy v${version.policy_version}`;
      $("#meta-model").textContent = version.model_version || "—";
      $("#meta-sha").textContent = (version.commit_sha || "unknown").slice(0, 12);
    } catch (err) {
      badge.className = "conn-badge conn-err";
      text.textContent = "Backend Unavailable";
      $("#meta-policy").textContent = "Unavailable";
      $("#meta-model").textContent = "—";
      $("#meta-sha").textContent = "—";
      showAlert(`Backend connection failed: ${err.message}`);
    }
  }

  function addBillItem(initial = { mode: "text", text: "" }) {
    const container = $("#bills-container");
    if (container.children.length >= 10) {
      showAlert("Maximum of 10 bills per claim is supported.");
      return;
    }
    const fragment = $("#bill-template").content.cloneNode(true);
    const card = fragment.querySelector(".bill-item");
    const textBtn = card.querySelector('[data-mode="text"]');
    const pdfBtn = card.querySelector('[data-mode="pdf"]');
    const textPanel = card.querySelector(".bill-text-panel");
    const pdfPanel = card.querySelector(".bill-pdf-panel");
    const textarea = card.querySelector(".bill-textarea");
    const fileInput = card.querySelector(".bill-file-input");
    const fileStatus = card.querySelector(".file-status");
    const removeBtn = card.querySelector(".remove-bill-btn");

    const setMode = (mode) => {
      card.dataset.mode = mode;
      textBtn.classList.toggle("active", mode === "text");
      pdfBtn.classList.toggle("active", mode === "pdf");
      textPanel.classList.toggle("hidden", mode !== "text");
      pdfPanel.classList.toggle("hidden", mode !== "pdf");
    };

    textBtn.addEventListener("click", () => setMode("text"));
    pdfBtn.addEventListener("click", () => setMode("pdf"));

    fileInput.addEventListener("change", () => {
      const file = fileInput.files && fileInput.files[0];
      if (!file) {
        delete card.dataset.pdfBase64;
        fileStatus.textContent = "";
        return;
      }
      if (file.size > 5 * 1024 * 1024) {
        fileStatus.textContent = "File exceeds 5 MiB limit.";
        delete card.dataset.pdfBase64;
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        const result = String(reader.result || "");
        const comma = result.indexOf(",");
        card.dataset.pdfBase64 = comma >= 0 ? result.slice(comma + 1) : result;
        fileStatus.textContent = `Loaded ${file.name} (${Math.round(file.size / 1024)} KiB)`;
      };
      reader.onerror = () => {
        fileStatus.textContent = "Failed to read PDF file.";
        delete card.dataset.pdfBase64;
      };
      reader.readAsDataURL(file);
    });

    removeBtn.addEventListener("click", () => {
      if ($("#bills-container").children.length <= 1) {
        showAlert("At least one bill is required.");
        return;
      }
      card.remove();
      renumberBills();
    });

    textarea.value = initial.text || "";
    setMode(initial.mode || "text");
    container.appendChild(card);
    renumberBills();
  }

  function renumberBills() {
    const items = $("#bills-container").querySelectorAll(".bill-item");
    items.forEach((item, idx) => {
      item.querySelector(".bill-title").textContent = `Bill #${idx + 1}`;
      item.querySelector(".remove-bill-btn").disabled = items.length === 1;
    });
  }

  function collectFormPayload() {
    const claimId = $("#claim_id").value.trim();
    const employeeId = $("#employee_id").value.trim();
    const submittedRaw = $("#submitted_at").value;
    if (!claimId || !/^[A-Za-z0-9_.-]+$/.test(claimId)) {
      throw new Error("Claim ID is required and may only contain letters, digits, '.', '_' or '-'.");
    }
    if (!employeeId || !/^[A-Za-z0-9_.-]+$/.test(employeeId)) {
      throw new Error("Employee ID is required and may only contain letters, digits, '.', '_' or '-'.");
    }
    const submittedAt = formatLocalDatetimeOffset(submittedRaw);
    if (!submittedAt) {
      throw new Error("A valid submission timestamp is required.");
    }
    const travelStart = $("#travel_start").value || null;
    const travelEnd = $("#travel_end").value || null;

    const billCards = Array.from($("#bills-container").querySelectorAll(".bill-item"));
    if (billCards.length === 0) throw new Error("Add at least one bill.");
    const bills = billCards.map((card, index) => {
      if (card.dataset.mode === "pdf") {
        if (!card.dataset.pdfBase64) {
          throw new Error(`Bill #${index + 1}: select a PDF file or switch to Receipt Text.`);
        }
        return { pdf_base64: card.dataset.pdfBase64 };
      }
      const text = card.querySelector(".bill-textarea").value.trim();
      if (!text) {
        throw new Error(`Bill #${index + 1}: receipt text cannot be empty.`);
      }
      return { text };
    });

    const payload = {
      claim_id: claimId,
      employee_id: employeeId,
      grade: $("#grade").value || null,
      trip_purpose: $("#trip_purpose").value.trim() || null,
      travel_start: travelStart,
      travel_end: travelEnd,
      submitted_at: submittedAt,
      prior_approval_ref: $("#prior_approval_ref").value.trim() || null,
      manager_note: $("#manager_note").value.trim() || null,
      bills,
    };
    return payload;
  }

  function setSubmitting(loading) {
    $("#submit-btn").disabled = loading;
    $("#submit-spinner").classList.toggle("hidden", !loading);
    $("#submit-btn-text").textContent = loading ? "Analysing…" : "Analyse Claim";
  }

  function renderResults(decision, audit, explanation) {
    lastPayloadBundle = { decision, audit, explanation };
    $("#result-empty").classList.add("hidden");
    $("#result-content").classList.remove("hidden");
    $("#explain-btn").classList.remove("hidden");
    $("#download-json-btn").classList.remove("hidden");

    const banner = $("#decision-banner");
    banner.className = `decision-banner ${decision.decision}`;
    $("#res-decision-badge").textContent = DECISION_LABELS[decision.decision] || decision.decision;
    $("#res-claim-id").textContent = decision.claim_id;
    $("#res-rule-id").textContent = decision.rule_id;
    $("#res-policy-version").textContent = `v${decision.policy_version}`;
    $("#res-model-version").textContent = decision.model_version;
    $("#res-decided-at").textContent = decision.decided_at ? new Date(decision.decided_at).toLocaleString() : "";

    $("#res-reason").textContent = decision.reason;
    $("#res-policy-rule-label").textContent = decision.rule_id;
    $("#res-policy-text").textContent = decision.policy_text;
    $("#res-explanation-source").textContent = `source: ${(explanation && explanation.source) || "local"}`;
    $("#res-explanation").textContent = (explanation && explanation.explanation) || decision.explanation || "";

    // Employee validation summary derived solely from backend findings
    const empRow = $("#res-employee-status");
    empRow.innerHTML = "";
    const r14 = (decision.findings || []).filter((f) => f.rule_id === "R14");
    if (decision.policy_version < 2) {
      empRow.appendChild(el("span", "tag", "Employee register check applies in Policy v2"));
    } else if (r14.length === 0) {
      empRow.appendChild(el("span", "tag tag-ok", "Employee Register: Verified (R14 passed)"));
    } else {
      r14.forEach((f) => empRow.appendChild(el("span", "tag tag-warn", `Employee Register: ${f.reason}`)));
    }

    const findingsList = $("#res-findings");
    findingsList.innerHTML = "";
    (decision.findings || []).forEach((f) => {
      const li = el("li");
      const badge = el("span", `tag ${f.decision === "approve" ? "tag-ok" : f.decision === "reject" ? "tag-err" : "tag-warn"}`,
        `${f.rule_id} · ${DECISION_LABELS[f.decision] || f.decision}`);
      li.appendChild(badge);
      if (f.bill_ordinal) {
        li.appendChild(document.createTextNode(` (Bill #${f.bill_ordinal}) `));
      } else {
        li.appendChild(document.createTextNode(" "));
      }
      li.appendChild(document.createTextNode(f.reason));
      findingsList.appendChild(li);
    });

    // Extracted bills from audit payload
    const billsRoot = $("#res-bills");
    billsRoot.innerHTML = "";
    const extracted = (audit && audit.payload && audit.payload.bills) || [];
    if (extracted.length === 0) {
      billsRoot.appendChild(el("p", "hint", "No extracted bill details recorded."));
    } else {
      extracted.forEach((b, idx) => {
        const card = el("div", "extracted-card");
        const titleRow = el("div", "callout-head");
        titleRow.appendChild(el("strong", "", `Bill #${idx + 1}`));
        const flagText = (b.flags && b.flags.length) ? b.flags.join(", ") : "regex-only";
        titleRow.appendChild(el("span", "tag", flagText));
        card.appendChild(titleRow);

        const grid = el("div", "kv-grid");
        const fields = [
          ["Vendor", b.vendor || "Missing"],
          ["Bill Number", b.bill_number || "Missing"],
          ["Bill Date", b.bill_date || "Missing"],
          ["Amount (INR)", b.amount !== null && b.amount !== undefined ? `₹${b.amount}` : (b.ambiguous_total ? "Conflicting totals" : "Missing")],
          ["Category", b.category || "Unidentified"],
          ["GST Number", b.gst_number || "—"],
          ["Subtotal", b.subtotal !== null && b.subtotal !== undefined ? `₹${b.subtotal}` : "—"],
          ["Taxes", (b.taxes && b.taxes.length) ? b.taxes.map((t) => `₹${t}`).join(", ") : "—"],
          ["Extra", formatExtraFacts(b)],
        ];
        fields.forEach(([label, value]) => {
          const item = el("div");
          item.appendChild(el("div", "kv-label", label));
          item.appendChild(el("div", "kv-value", value));
          grid.appendChild(item);
        });
        card.appendChild(grid);
        billsRoot.appendChild(card);
      });
    }

    // Retrieved rules
    const citations = $("#res-citations");
    citations.innerHTML = "";
    const rules = decision.retrieved_rules || [];
    if (rules.length === 0) {
      citations.appendChild(el("li", "", "No policy clauses retrieved."));
    } else {
      rules.forEach((hit) => {
        const li = el("li");
        const head = el("div", "callout-head");
        head.appendChild(el("span", "mono", hit.rule_id));
        head.appendChild(el("span", "tag", `score: ${Number(hit.score).toFixed(4)}`));
        li.appendChild(head);
        li.appendChild(el("div", "", hit.body));
        citations.appendChild(li);
      });
    }

    // Audit metadata
    $("#res-audit-time").textContent = (audit && audit.created_at) ? new Date(audit.created_at).toLocaleString() : "—";
    const payload = (audit && audit.payload) || {};
    $("#res-citation-hit").textContent = String(Boolean(payload.citation_hit));
    $("#res-degraded").textContent = String(Boolean(payload.degraded));
    $("#res-search-terms").textContent = (payload.search_terms || []).join(", ") || "—";
  }

  function formatExtraFacts(b) {
    const parts = [];
    if (b.pickup) parts.push(`Pickup ${b.pickup}`);
    if (b.airport) parts.push("Airport");
    if (b.nights) parts.push(`${b.nights} night(s)`);
    if (b.train_class) parts.push(`Class ${b.train_class}`);
    if (b.prohibited_item) parts.push("Ineligible item flagged");
    return parts.join(" · ") || "—";
  }

  async function loadClaimDetails(claimId) {
    const [decision, audit, explanation] = await Promise.all([
      fetchJson(`/claims/${encodeURIComponent(claimId)}`),
      fetchJson(`/claims/${encodeURIComponent(claimId)}/audit`),
      fetchJson(`/claims/${encodeURIComponent(claimId)}/explanation`),
    ]);
    renderResults(decision, audit, explanation);
  }

  function applyPreset(key) {
    const builder = PRESETS[key];
    if (!builder) return;
    const sample = builder();
    clearAlert();
    $("#claim_id").value = generateClaimId();
    $("#employee_id").value = sample.employee_id;
    $("#grade").value = sample.grade;
    $("#trip_purpose").value = sample.trip_purpose;
    $("#travel_start").value = sample.travel_start;
    $("#travel_end").value = sample.travel_end;
    $("#submitted_at").value = sample.submitted_at;
    $("#prior_approval_ref").value = sample.prior_approval_ref;
    $("#manager_note").value = sample.manager_note;
    $("#bills-container").innerHTML = "";
    sample.bills.forEach((b) => addBillItem(b));
  }

  function resetForm() {
    clearAlert();
    $("#claim-form").reset();
    $("#claim_id").value = generateClaimId();
    $("#submitted_at").value = defaultLocalDatetime();
    $("#bills-container").innerHTML = "";
    addBillItem({ mode: "text", text: "" });
  }

  function switchView(viewId) {
    document.querySelectorAll(".nav-item[data-view]").forEach((btn) => {
      const active = btn.dataset.view === viewId;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-current", active ? "page" : "false");
    });
    $("#submit-view").classList.toggle("hidden", viewId !== "submit-view");
    $("#lookup-view").classList.toggle("hidden", viewId !== "lookup-view");
    if (viewId === "submit-view") {
      $("#submit-view").appendChild($(".result-card"));
    } else {
      $("#lookup-view").appendChild($(".result-card"));
    }
  }

  function init() {
    document.querySelectorAll(".nav-item[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

    $("#refresh-status-btn").addEventListener("click", refreshBackendStatus);
    $("#gen-id-btn").addEventListener("click", () => { $("#claim_id").value = generateClaimId(); });
    $("#add-bill-btn").addEventListener("click", () => addBillItem({ mode: "text", text: "" }));
    $("#load-sample-btn").addEventListener("click", () => applyPreset($("#sample-preset").value));
    $("#reset-btn").addEventListener("click", resetForm);

    $("#claim-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlert();
      let payload;
      try {
        payload = collectFormPayload();
      } catch (err) {
        showAlert(err.message);
        return;
      }
      setSubmitting(true);
      try {
        const decision = await fetchJson("/claims", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const [audit, explanation] = await Promise.all([
          fetchJson(`/claims/${encodeURIComponent(decision.claim_id)}/audit`),
          fetchJson(`/claims/${encodeURIComponent(decision.claim_id)}/explanation`),
        ]);
        renderResults(decision, audit, explanation);
      } catch (err) {
        showAlert(err.message);
      } finally {
        setSubmitting(false);
      }
    });

    $("#lookup-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      clearAlert();
      const id = $("#lookup-claim-id").value.trim();
      if (!id) {
        showAlert("Enter a Claim ID to look up.");
        return;
      }
      try {
        await loadClaimDetails(id);
      } catch (err) {
        showAlert(err.message);
      }
    });

    $("#explain-btn").addEventListener("click", async () => {
      if (!lastPayloadBundle) return;
      clearAlert();
      try {
        const explanation = await fetchJson(`/claims/${encodeURIComponent(lastPayloadBundle.decision.claim_id)}/explanation`);
        renderResults(lastPayloadBundle.decision, lastPayloadBundle.audit, explanation);
      } catch (err) {
        showAlert(err.message);
      }
    });

    $("#download-json-btn").addEventListener("click", () => {
      if (!lastPayloadBundle) return;
      const blob = new Blob([JSON.stringify(lastPayloadBundle, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${lastPayloadBundle.decision.claim_id}-result.json`;
      a.click();
      URL.revokeObjectURL(url);
    });

    resetForm();
    refreshBackendStatus();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
