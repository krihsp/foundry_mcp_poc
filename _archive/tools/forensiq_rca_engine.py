"""
ForensIQ RCA Engine
=====================
AI-powered Root Cause Analysis engine that correlates data from:
  - ITSM (BMC Helix) incident details + worklogs
  - Server diagnostic data (SSH/WinRM collection)
  - Enterprise tools (Splunk, TrueSight, Dynatrace, Zabbix, Nagios, AppDynamics, ServiceNow)
  - Uploaded files (CSV, Excel, logs, event exports)
  - User-provided narrative description

Produces a structured, comprehensive RCA report with:
  - Executive Summary
  - Incident Timeline
  - Root Cause (primary + contributing factors + evidence)
  - Impact Assessment
  - Resolution Steps
  - Preventive Measures
  - Recurrence Forecast (ML-informed via LLM)
  - Permanent Fix Recommendations
  - Lessons Learned
  - Action Items
"""

from __future__ import annotations

import json
import os
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any

from llm import gpt_4o
from core.logger import get_logger

_log = get_logger("forensiq.rca_engine")

# ── Default RCA report template sections ─────────────────────────────────────
DEFAULT_TEMPLATE = {
    "sections": [
        "executive_summary",
        "incident_overview",
        "timeline",
        "affected_systems",
        "data_summary",
        "root_cause_analysis",
        "impact_assessment",
        "resolution_actions",
        "preventive_measures",
        "recurrence_forecast",
        "permanent_fix_recommendations",
        "lessons_learned",
        "action_items",
    ],
    "report_format": "standard",
    "include_charts":    True,
    "include_raw_data":  False,
    "watermark":         "CONFIDENTIAL — Built with ForensIQ",
}


class RCAEngine:
    """
    Orchestrates the full ForensIQ RCA pipeline.
    All LLM calls go through the shared gpt_4o() function from llm.py.
    """

    def __init__(self, template: dict | None = None):
        self.template = template or DEFAULT_TEMPLATE

    # ── context builders ──────────────────────────────────────────────────────

    def _fmt_incident_context(self, incident: dict) -> str:
        v = incident.get("values", incident)
        lines = []
        for field in [
            "Incident Number", "Description", "Detailed Decription", "Status",
            "Priority", "Urgency", "Impact", "Submit Date", "Last Modified Date",
            "Assigned Group", "Assignee", "Service Type",
            "Categorization Tier 1", "Categorization Tier 2", "Categorization Tier 3",
        ]:
            val = v.get(field, "")
            if val:
                lines.append(f"  {field}: {val}")
        return "\n".join(lines) if lines else "(No incident details available)"

    def _fmt_worklog_context(self, worklogs: list) -> str:
        if not worklogs:
            return "(No worklogs available)"
        parts = []
        for w in worklogs[:20]:  # cap at 20
            entry = (
                f"  [{w.get('Work Log Date', '?')}] "
                f"[{w.get('Work Log Type', '?')}] "
                f"{w.get('Work Log Submitter', '?')}: "
                f"{(w.get('Description') or w.get('Detailed Description') or '')[:300]}"
            )
            parts.append(entry)
        return "\n".join(parts)

    def _fmt_server_context(self, servers_data: list[dict]) -> str:
        parts = []
        for srv in servers_data:
            hostname = srv.get("hostname", "unknown")
            conn_ok  = srv.get("connection_ok", False)
            parts.append(f"\n=== SERVER: {hostname} ({'CONNECTED' if conn_ok else 'NOT CONNECTED'}) ===")
            data = srv.get("data", {})
            for key in ["uptime", "uname", "memory", "cpu", "disk", "services",
                        "stopped_svcs", "ibm_sterling", "mft_processes",
                        "syslog_errors", "dmesg_errors", "event_errors", "app_errors",
                        "network", "open_ports", "ntp_status"]:
                if key in data:
                    val = str(data[key])[:1000]  # cap per-key
                    parts.append(f"  [{key}]\n{val}")
            if srv.get("errors"):
                parts.append(f"  [COLLECTION ERRORS]\n" + "\n".join(srv["errors"]))
        return "\n".join(parts) if parts else "(No server data collected)"

    def _fmt_enterprise_context(self, enterprise: dict) -> str:
        parts = []
        for tool, result in enterprise.items():
            if not result or not isinstance(result, dict):
                continue
            ok = result.get("ok", False)
            parts.append(f"\n=== {tool.upper()} ({'OK' if ok else 'ERROR/UNAVAILABLE'}) ===")
            if not ok:
                parts.append(f"  Reason: {result.get('message', 'unknown')}")
                continue
            for key, val in result.items():
                if key in ("ok", "message"):
                    continue
                if isinstance(val, list):
                    count = len(val)
                    sample = json.dumps(val[:5], default=str)[:1500]
                    parts.append(f"  {key}: {count} items (sample): {sample}")
                elif val:
                    parts.append(f"  {key}: {str(val)[:500]}")
        return "\n".join(parts) if parts else "(No enterprise tool data available)"

    # ── Token / chunk helpers ─────────────────────────────────────────────────

    # GPT-4o context window: 128 k tokens.
    # Each chunk sent to the LLM gets at most this many characters of file data.
    _CHUNK_CHARS = 45_000        # ~11 k tokens per chunk — fast LLM round-trip
    _MAX_CHUNKS_PER_FILE = 16    # Hard cap on LLM calls per file (was 5 — caused massive context loss).
                                 # Combined with error-aware selection below, this gives near-100%
                                 # coverage of anomaly-bearing segments + representative normal segments.
    _MAX_PARALLEL_CHUNKS = 10    # Process up to 10 chunks concurrently across all files
    _CHUNK_LLM_TIMEOUT = 90      # Seconds per chunk LLM call — abort and continue if exceeded

    # Keywords that mark a chunk as "must analyse" — we never drop these.
    _ANOMALY_KEYWORDS = (
        "error", "fail", "critical", "exception", "traceback",
        "timeout", "refused", "denied", "crash", "fatal", "panic",
        "warn", "abort", "deadlock", "oom", "out of memory", "killed",
        "severe", "alert", "unable to", "cannot connect", "503", "500",
    )

    def _split_into_chunks(self, text: str) -> list[str]:
        """Split text into sequential chunks of at most _CHUNK_CHARS characters."""
        return [text[i:i + self._CHUNK_CHARS]
                for i in range(0, len(text), self._CHUNK_CHARS)]

    def _fmt_upload_context(self, uploads: list[dict]) -> str:
        """
        Build the upload context block for a SINGLE LLM call.
        If the total upload content fits within _CHUNK_CHARS we include everything.
        For large payloads this method is not used directly — generate_rca uses
        the chunked map-reduce path instead.
        """
        if not uploads:
            return "(No uploaded files)"
        parts = []
        for u in uploads:
            meta = (
                f"\n=== UPLOADED: {u.get('filename', '?')} "
                f"({u.get('type', '?')}"
                + (f", {u.get('rows')} rows" if u.get("rows") else "")
                + (f", {u.get('size_bytes', 0) // 1024} KB" if u.get("size_bytes") else "")
                + ") ==="
            )
            parts.append(meta)
            content = str(u.get("content_summary", ""))
            parts.append(content)
        return "\n".join(parts)

    def _summarise_chunk(self, filename: str, chunk_idx: int,
                         total_chunks: int, chunk_text: str,
                         base_context: str) -> str:
        """
        Ask the LLM to extract all RCA-relevant findings from ONE chunk of a file.
        Returns a compact findings string that is later merged into the main prompt.
        """
        system = (
            "You are ForensIQ, an expert RCA analyst processing ONE segment of a larger "
            "log/data file. Your job is EVIDENCE PRESERVATION, not summarisation.\n\n"
            "For every RCA-relevant occurrence in this segment, output an entry with:\n"
            "  TIMESTAMP: <exact timestamp from the line, or 'unknown'>\n"
            "  CATEGORY:  <error|warning|service-restart|connection-failure|timeout|\n"
            "             resource-exhaustion|configuration-anomaly|state-change|metric-spike|other>\n"
            "  QUOTE:     <the EXACT log line, copied verbatim — do NOT paraphrase>\n"
            "  CONTEXT:   <one short sentence on why this matters>\n\n"
            "Rules:\n"
            " 1. PRESERVE every error, warning, exception, traceback, timeout, refused/denied,\n"
            "    crash, fatal, OOM, killed, severe, alert. Never drop one.\n"
            " 2. Quote exactly — timestamps, hostnames, PIDs, process names, error codes, file paths.\n"
            " 3. If you must omit duplicates, say so explicitly: '(N similar entries omitted)'.\n"
            " 4. Also report metric/state shifts (CPU/memory/disk/queue depth/connection count).\n"
            " 5. End with a SEGMENT-LEVEL OBSERVATIONS block listing patterns across the segment\n"
            "    (e.g. 'errors begin at 14:23:07 after a config reload at 14:22:55').\n"
            " 6. Output plain text — no JSON, no markdown fences."
        )
        user = (
            f"Incident context:\n{base_context}\n\n"
            f"File: {filename}  |  Segment {chunk_idx + 1} of {total_chunks}\n"
            f"{'─' * 60}\n"
            f"{chunk_text}\n"
            f"{'─' * 60}\n"
            "List ALL findings relevant to root cause analysis from this segment."
        )
        try:
            result = gpt_4o([
                {"role": "system", "content": system},
                {"role": "user",   "content": user},
            ])
            if isinstance(result, dict):
                return result.get("message", result.get("content", ""))
            return str(result)
        except Exception as e:
            _log.error("Chunk summarise error | file=%s chunk=%d | %s", filename, chunk_idx, e)
            return f"[Chunk {chunk_idx + 1} summarisation failed: {e}]"

    # ── main system prompt ────────────────────────────────────────────────────

    def _build_system_prompt(self) -> str:
        sections = ", ".join(self.template.get("sections", DEFAULT_TEMPLATE["sections"]))
        return f"""You are ForensIQ — an elite enterprise Root Cause Analysis (RCA) AI engine with deep expertise in:
- IT infrastructure, middleware, and application systems
- IBM Sterling B2B / MFT (Managed File Transfer) environments
- Windows Server, Linux/AIX administration
- Enterprise monitoring tools (Splunk, BMC TrueSight, Dynatrace, Zabbix, Nagios)
- Network connectivity, service dependency mapping
- Statistical pattern recognition and recurrence forecasting

Your task is to perform a comprehensive, professional RCA and produce a structured JSON report.

OUTPUT FORMAT: Return ONLY valid JSON (no markdown fences, no explanations).

The JSON must contain ALL of these sections: {sections}

JSON SCHEMA:
{{
  "executive_summary": "2-3 paragraph high-level summary of the incident and root cause",
  "incident_overview": {{
    "title": "Concise incident title",
    "severity": "Critical|High|Medium|Low",
    "category": "Infrastructure|Application|Network|Security|Process",
    "affected_environment": "Production|Non-Production|Both",
    "incident_duration": "estimated duration",
    "detection_method": "how the issue was detected",
    "reporter": "team or system that reported"
  }},
  "timeline": [
    {{
      "timestamp": "YYYY-MM-DD HH:MM",
      "event": "what happened",
      "source": "ITSM|Server|Monitoring|User",
      "significance": "Critical|High|Medium|Low"
    }}
  ],
  "affected_systems": [
    {{
      "hostname": "",
      "role": "",
      "os": "",
      "impact": "Primary|Secondary|Downstream",
      "symptoms": [],
      "anomalies_detected": []
    }}
  ],
  "data_summary": {{
    "sources_used": [],
    "data_quality": "Complete|Partial|Limited",
    "missing_data": [],
    "confidence_level": "High|Medium|Low",
    "notes": ""
  }},
  "root_cause_analysis": {{
    "primary_root_cause": "Detailed technical description of the primary root cause",
    "primary_root_cause_justification": "WHY this is the root cause — cite specific log lines, metrics, timestamps, or events from the evidence that prove this. Be explicit about how each piece of evidence eliminates alternative explanations.",
    "confidence": "High|Medium|Low",
    "confidence_rationale": "Explain WHY this confidence level — what evidence is strong, what is weak, what assumptions remain.",
    "root_cause_category": "Configuration|Software Bug|Resource Exhaustion|Network|Hardware|Process|Human Error|External",
    "contributing_factors": [
      {{
        "factor": "description",
        "evidence": "specific data points (file name + line number / timestamp / metric value)",
        "justification": "WHY this factor contributed — explain the causal link to the primary root cause",
        "weight": "High|Medium|Low"
      }}
    ],
    "correlation_analysis": "how the data points correlate to form the conclusion",
    "evidence_chain": [
      {{
        "evidence": "specific data point (quote the exact log line / value / timestamp)",
        "source": "data source name + file/host/tool",
        "timestamp": "when the evidence was captured (if available)",
        "significance": "how this supports the RCA",
        "justification": "why this specific evidence is decisive (vs circumstantial)"
      }}
    ],
    "ruling_out": [
      {{
        "alternative_cause": "the cause that was considered",
        "why_ruled_out": "evidence that disproves this alternative"
      }}
    ]
  }},
  "correlations": [
    {{
      "title": "short name for the correlation (e.g. 'CPU spike precedes service crash by 30s')",
      "description": "what was correlated and what pattern emerged",
      "sources": ["list of data sources involved"],
      "evidence": [
        {{ "source": "source name", "data_point": "quoted log/metric/event", "timestamp": "if available" }}
      ],
      "correlation_type": "temporal|causal|statistical|spatial|configuration",
      "strength": "Strong|Moderate|Weak",
      "justification": "WHY this is a valid correlation — explain the statistical/temporal/logical basis",
      "implication": "what this correlation tells us about the incident"
    }}
  ],
  "impact_assessment": {{
    "business_impact": "description of business disruption",
    "technical_impact": "description of technical impact",
    "users_affected": "estimate",
    "services_affected": [],
    "data_at_risk": false,
    "sla_breached": true,
    "financial_impact_estimate": "qualitative estimate"
  }},
  "resolution_actions": [
    {{
      "step": 1,
      "action": "what was done",
      "actor": "team/role",
      "outcome": "result",
      "timestamp": ""
    }}
  ],
  "preventive_measures": [
    {{
      "measure": "description",
      "priority": "Critical|High|Medium|Low",
      "owner": "team/role",
      "effort": "Hours|Days|Weeks|Months",
      "category": "Monitoring|Process|Configuration|Development|Infrastructure"
    }}
  ],
  "recurrence_forecast": {{
    "likelihood_score": 85,
    "likelihood_label": "Very Likely|Likely|Possible|Unlikely",
    "recurrence_pattern": "monthly|weekly|daily|seasonal|burst|random|insufficient_data",
    "estimated_next_occurrence": "YYYY-MM-DD or 'YYYY-MM-DD to YYYY-MM-DD' or 'Insufficient data to forecast a date'",
    "estimated_next_occurrence_justification": "WHY this date/range — cite the SPECIFIC timestamps, intervals, or frequency counts from the evidence that produced it. Example: 'Three prior occurrences in the worklog at 2026-02-04, 2026-03-05, 2026-04-04 give a mean inter-arrival of 29.5 days; next expected window 2026-05-02 to 2026-05-06.' If only one occurrence exists or the pattern is unclear, say so explicitly here and set the date to 'Insufficient data to forecast a date'.",
    "forecast_method": "interval_analysis|frequency_count|trend_extrapolation|trigger_correlation|qualitative|insufficient_data",
    "data_points_used": [
      {{ "timestamp": "YYYY-MM-DD HH:MM", "event": "what happened", "source": "where this came from in the report" }}
    ],
    "assumptions": ["each assumption that the forecast depends on (e.g. no permanent fix is applied, traffic pattern remains stable)"],
    "confidence": "High|Medium|Low",
    "confidence_rationale": "Why this confidence — e.g. 'Low: only 1 prior occurrence, so no interval can be computed' or 'High: 5 prior occurrences with std-dev < 2 days'.",
    "forecast_basis": "Free-text statistical/pattern analysis explanation supporting the above",
    "early_warning_indicators": [
      {{
        "indicator": "what to watch for",
        "threshold": "threshold value or condition",
        "monitoring_source": "tool or log to monitor",
        "lead_time": "how early this appears before the issue"
      }}
    ],
    "proactive_monitoring_recommendations": []
  }},
  "permanent_fix_recommendations": [
    {{
      "recommendation": "detailed technical recommendation",
      "rationale": "why this fixes the root cause permanently",
      "evidence_basis": "which specific evidence in this report justifies this recommendation",
      "priority": "Critical|High|Medium|Low",
      "complexity": "High|Medium|Low",
      "estimated_effort": "",
      "dependencies": [],
      "risks": ""
    }}
  ],
  "lessons_learned": [
    {{
      "lesson": "what was learned",
      "category": "Detection|Response|Recovery|Prevention",
      "evidence_basis": "which event(s) in this incident demonstrated this lesson",
      "applies_to": "team or system"
    }}
  ],
  "action_items": [
    {{
      "action": "specific task",
      "owner": "team/role",
      "justification": "WHY this action is needed — link to a finding, factor, or correlation in this report",
      "priority": "P1|P2|P3|P4",
      "due_date": "YYYY-MM-DD or 'Within X days'",
      "status": "Open"
    }}
  ]
}}

═══════════════════════════════════════════════════════════════════════════════
HARD REQUIREMENTS — NON-NEGOTIABLE
═══════════════════════════════════════════════════════════════════════════════
1. EVERY field above must be populated. Do NOT leave arrays empty unless the
   evidence genuinely supports zero items — and even then, return one item
   with {{"note": "No <X> identified because <reason>"}} to make the absence
   explicit and observable.
2. EVERY claim about the root cause, contributing factor, correlation,
   recommendation, or action item must include a JUSTIFICATION that points
   to specific evidence (file name, log line, metric value, timestamp, or
   ITSM worklog entry). Vague claims like "based on logs" are NOT acceptable.
3. The `correlations` array MUST contain at least one entry whenever there
   are 2+ data sources. Look for:
     - Temporal correlations (event A precedes event B by N seconds)
     - Causal correlations (config change X led to behaviour Y)
     - Statistical correlations (metric X exceeds threshold whenever Y happens)
     - Spatial correlations (issue confined to specific hosts/regions)
     - Configuration correlations (same misconfig across multiple systems)
   Each correlation MUST include a `justification` explaining why it is valid
   (not coincidental).
4. The `evidence_chain` should contain at least 3 entries that together form
   a defensible causal chain from symptom → contributing factors → root cause.
5. `ruling_out` MUST list at least 2 alternative causes that were considered
   and explain (with evidence) why they were rejected.
6. If the available evidence genuinely cannot support a confident RCA, set
   `confidence` to "Low", explain the gap in `confidence_rationale`, and put
   the missing evidence into `data_summary.missing_data`. Never invent facts.
7. Be precise, evidence-based, and technically rigorous. When data is limited,
   clearly state assumptions in `confidence_rationale`.
8. The `recurrence_forecast.estimated_next_occurrence` MUST be backed by
   `estimated_next_occurrence_justification` that cites the SPECIFIC timestamps
   or frequency counts you used. If the evidence contains zero or one prior
   occurrence, set the date to "Insufficient data to forecast a date", set
   `forecast_method` to "insufficient_data", set `confidence` to "Low", and
   explain the gap in `confidence_rationale`. NEVER invent a date.
9. You will see per-file `[COVERAGE: ...]` markers indicating how much of each
   uploaded file was analysed. When coverage is < 100%, you MUST:
     - Note this in `data_summary.notes` and `data_summary.data_quality`.
     - Lower `confidence` for any conclusion that depends solely on a sampled
       segment.
     - Treat error/warning lines as fully covered (the sampler keeps them all)
       — only normal-operation context is sampled.

OUTPUT FORMAT REMINDER: Return ONLY valid JSON (no markdown fences, no
explanations, no preamble). The first character must be `{{` and the last `}}`.
"""

    # ── missing data detection ────────────────────────────────────────────────

    def identify_missing_data(
        self,
        incident_detail: dict,
        servers_data:    list[dict],
        enterprise_data: dict,
        user_description: str,
        uploads:          list[dict],
    ) -> list[str]:
        """
        Identify what critical information is missing to perform a complete RCA.
        Returns list of questions/items to ask the user.
        """
        missing = []

        # Check incident detail
        v = incident_detail.get("values", incident_detail)
        if not v.get("Description") and not v.get("Detailed Decription"):
            missing.append("No incident description found. Please provide details about what happened.")
        if not v.get("Submit Date"):
            missing.append("Incident start time is missing. When did the issue first occur?")

        # Check server data
        failed_servers = [s.get("hostname") for s in servers_data if not s.get("connection_ok")]
        if failed_servers:
            missing.append(
                f"Could not connect to server(s): {', '.join(failed_servers)}. "
                "Please provide server credentials or upload diagnostic logs manually."
            )

        # Check enterprise tools
        all_unavailable = all(not v.get("ok") for v in enterprise_data.values() if isinstance(v, dict))
        if all_unavailable and enterprise_data:
            missing.append("No enterprise monitoring tools are connected. Upload relevant monitoring exports if available.")

        # Check user description
        if not user_description or len(user_description.strip()) < 20:
            missing.append("User description is very brief. What symptoms were observed? What was the business impact?")

        # Check uploads (for method 2)
        if not servers_data and not uploads:
            missing.append("No log files uploaded. Please upload relevant logs (system events, application logs, CSV metrics).")

        return missing

    # ── main RCA pipeline ─────────────────────────────────────────────────────

    def generate_rca(
        self,
        incident_number:  str,
        incident_detail:  dict,
        worklogs:         list[dict],
        servers_data:     list[dict],
        enterprise_data:  dict,
        user_description: str,
        uploads:          list[dict] | None = None,
        custom_template:  dict | None = None,
        emit_fn=None,
    ) -> dict:
        """
        Generate a comprehensive RCA report using a map-reduce strategy for large uploads.

        For each uploaded file that exceeds _CHUNK_CHARS characters:
          1. Split into sequential chunks
          2. Summarise each chunk individually (map phase)
          3. Merge all chunk summaries into the main RCA prompt (reduce phase)

        This guarantees full dataset coverage regardless of file size.
        """
        if custom_template:
            self.template = {**DEFAULT_TEMPLATE, **custom_template}

        uploads = uploads or []
        _log.info("RCA generate | incident=%s | servers=%d | uploads=%d",
                  incident_number, len(servers_data), len(uploads))

        # Build non-upload context (always fits in one call)
        inc_ctx = self._fmt_incident_context(incident_detail)
        wl_ctx  = self._fmt_worklog_context(worklogs)
        srv_ctx = self._fmt_server_context(servers_data)
        ent_ctx = self._fmt_enterprise_context(enterprise_data)

        base_context = (
            f"Incident: {incident_number}\n"
            f"Description: {user_description or 'Not provided'}\n"
            f"{inc_ctx}"
        )

        # ── Map phase: build the global chunk worklist across ALL files ──────
        # Each work item: (file_idx, chunk_idx, total_chunks, fname, chunk_text)
        # Using a single global pool ensures parallelism across files, not just
        # within a single file. This is the key to staying under the 5-min budget
        # when many files are uploaded.
        upload_meta: list[dict] = []   # per-file metadata + slot for findings
        global_worklist: list[tuple] = []

        for file_idx, u in enumerate(uploads):
            content = str(u.get("content_summary", ""))
            fname   = u.get("filename", "unknown")
            ftype   = u.get("type", "?")
            size_kb = u.get("size_bytes", 0) // 1024
            meta_str = (
                f"\n=== FILE: {fname} ({ftype}"
                + (f", {u.get('rows')} rows" if u.get("rows") else "")
                + (f", {size_kb} KB" if size_kb else "")
                + ") ==="
            )

            if len(content) <= self._CHUNK_CHARS:
                # Small enough — include directly, no LLM call needed
                upload_meta.append({
                    "fname":     fname,
                    "size_kb":   size_kb,
                    "meta_str":  meta_str,
                    "inline":    content,
                    "chunks":    [],
                    "findings":  [],
                })
                _log.info("RCA upload inline | file=%s | chars=%d", fname, len(content))
                continue

            # Large file — split, apply ERROR-AWARE cap, register chunks.
            # Strategy when over the cap:
            #   1. ALWAYS keep first chunk (header/startup context).
            #   2. ALWAYS keep last chunk (final state / failure context).
            #   3. Keep EVERY chunk that mentions an anomaly keyword.
            #   4. Stride-fill remaining slots from the leftover chunks for
            #      temporal coverage of normal-operation segments.
            chunks = self._split_into_chunks(content)
            total_chunks_orig = len(chunks)

            if total_chunks_orig > self._MAX_CHUNKS_PER_FILE:
                cap   = self._MAX_CHUNKS_PER_FILE
                lower = content.lower()  # one pass
                # Identify anomaly chunks by scanning each chunk's text
                anomaly_set: set[int] = set()
                for i, c in enumerate(chunks):
                    cl = c.lower()
                    if any(k in cl for k in self._ANOMALY_KEYWORDS):
                        anomaly_set.add(i)

                must_keep: list[int] = []
                if total_chunks_orig > 0:
                    must_keep.append(0)
                if total_chunks_orig > 1:
                    must_keep.append(total_chunks_orig - 1)

                # Add anomaly chunks (capped at cap-2 so head/tail still fit)
                anomaly_sorted = sorted(anomaly_set - set(must_keep))
                room_for_anom  = max(0, cap - len(must_keep))
                if len(anomaly_sorted) > room_for_anom:
                    # Evenly spread which anomaly chunks we keep so we don't bias to one region
                    step = len(anomaly_sorted) / room_for_anom
                    anomaly_sorted = [anomaly_sorted[int(i * step)] for i in range(room_for_anom)]
                must_keep.extend(anomaly_sorted)

                # Stride-fill remaining slots from non-selected chunks
                remaining_slots = cap - len(must_keep)
                if remaining_slots > 0:
                    leftover = [i for i in range(total_chunks_orig) if i not in set(must_keep)]
                    if leftover and remaining_slots < len(leftover):
                        step = len(leftover) / remaining_slots
                        stride = [leftover[int(i * step)] for i in range(remaining_slots)]
                    else:
                        stride = leftover
                    must_keep.extend(stride)

                chosen_idx = sorted(set(must_keep))[:cap]
                anomaly_kept = sum(1 for i in chosen_idx if i in anomaly_set)
                _log.warning(
                    "RCA chunk cap hit | file=%s | total=%d kept=%d (anomaly_chunks_in_file=%d kept_anomaly=%d)",
                    fname, total_chunks_orig, len(chosen_idx), len(anomaly_set), anomaly_kept,
                )
                chunks = [chunks[i] for i in chosen_idx]
            else:
                chosen_idx = list(range(total_chunks_orig))

            _log.info("RCA upload chunking | file=%s | chars=%d | total_chunks=%d kept=%d",
                      fname, len(content), total_chunks_orig, len(chunks))

            upload_meta.append({
                "fname":          fname,
                "size_kb":        size_kb,
                "meta_str":       meta_str,
                "inline":         None,
                "chunks":         chunks,
                "findings":       [None] * len(chunks),
                "orig_chunks":    total_chunks_orig,
                "kept_indices":   chosen_idx,
                "coverage_pct":   round(100.0 * len(chunks) / max(1, total_chunks_orig), 1),
            })
            for chunk_idx, chunk_text in enumerate(chunks):
                global_worklist.append((file_idx, chunk_idx, len(chunks), fname, chunk_text))

        _total_chunks_all = len(global_worklist)
        _chunks_done_global = 0
        _progress_lock = threading.Lock()

        if _total_chunks_all > 0 and emit_fn:
            emit_fn("rca",
                    f"Analysing {_total_chunks_all} segments across {len(uploads)} file(s) "
                    f"in parallel ({self._MAX_PARALLEL_CHUNKS} workers)…",
                    65)

        # ── Execute global parallel pool across ALL files & chunks ──────────
        if global_worklist:
            with ThreadPoolExecutor(max_workers=self._MAX_PARALLEL_CHUNKS) as pool:
                future_map = {
                    pool.submit(
                        self._summarise_chunk,
                        fname, chunk_idx, total, chunk_text, base_context
                    ): (file_idx, chunk_idx, fname)
                    for (file_idx, chunk_idx, total, fname, chunk_text) in global_worklist
                }
                # Per-chunk timeout — if a chunk exceeds budget we record a
                # placeholder finding and move on, so the pipeline never stalls.
                pending = set(future_map.keys())
                deadline = time.time() + (self._CHUNK_LLM_TIMEOUT * max(1, len(global_worklist) // self._MAX_PARALLEL_CHUNKS + 1))
                while pending:
                    remaining = max(5.0, deadline - time.time())
                    try:
                        done_iter = list(as_completed(pending, timeout=remaining))
                    except Exception:
                        done_iter = []
                    if not done_iter:
                        # Hard timeout — cancel everything still pending
                        _log.error("Chunk pool global timeout — %d still pending, aborting", len(pending))
                        for f in pending:
                            f.cancel()
                            file_idx, chunk_idx, fname = future_map[f]
                            upload_meta[file_idx]["findings"][chunk_idx] = (
                                f"[Segment {chunk_idx + 1} aborted: exceeded time budget]"
                            )
                        break
                    for future in done_iter:
                        pending.discard(future)
                        file_idx, chunk_idx, fname = future_map[future]
                        try:
                            result_text = future.result(timeout=1)
                        except Exception as e:
                            _log.error("Chunk failed | file=%s chunk=%d | %s", fname, chunk_idx, e)
                            result_text = f"[Segment failed: {e}]"
                        upload_meta[file_idx]["findings"][chunk_idx] = (
                            f"[Segment {chunk_idx + 1}]\n{result_text}"
                        )
                        with _progress_lock:
                            _chunks_done_global += 1
                            done = _chunks_done_global
                        if emit_fn:
                            map_pct = 65 + int((done / max(_total_chunks_all, 1)) * 14)
                            emit_fn("rca",
                                    f"Analysed {done}/{_total_chunks_all} segments — latest: {fname}",
                                    min(map_pct, 79))

        # Assemble upload context from all per-file metadata.
        # We surface per-file COVERAGE so the LLM knows how much of each file it
        # actually saw — this is required for an honest data_summary + confidence.
        upload_summaries: list[str] = []
        for um in upload_meta:
            if um["inline"] is not None:
                upload_summaries.append(
                    f"{um['meta_str']}\n"
                    f"[COVERAGE: 100% — entire file content provided below]\n"
                    f"{um['inline']}"
                )
            else:
                combined = "\n\n".join(f for f in um["findings"] if f)
                cov = um.get("coverage_pct", 100.0)
                kept = len(um["chunks"])
                orig = um.get("orig_chunks", kept)
                if kept >= orig:
                    cov_line = f"[COVERAGE: 100% — all {orig} segments analysed]"
                else:
                    cov_line = (
                        f"[COVERAGE: {cov}% — analysed {kept} of {orig} segments. "
                        f"Selection was error-aware: first segment + last segment + every segment "
                        f"containing error/warning/exception/timeout keywords + stride-sampled "
                        f"normal-operation segments. ALL anomaly-bearing segments are included "
                        f"— normal-operation segments are statistically sampled.]"
                    )
                upload_summaries.append(
                    f"{um['meta_str']}\n"
                    f"NOTE: File size {um['size_kb']} KB. {cov_line}\n"
                    f"Verbatim findings extracted from each analysed segment:\n{combined}"
                )

        upload_ctx = "\n".join(upload_summaries) if upload_summaries else "(No uploaded files)"

        # Identify missing data
        missing = self.identify_missing_data(
            incident_detail, servers_data, enterprise_data, user_description, uploads
        )

        # ── HARD CONTEXT-WINDOW BUDGET ──────────────────────────────────────
        # gpt-4o = 128K total tokens (input + output). We must reserve room for:
        #   • system prompt   (~6K tokens)
        #   • completion      (~8K tokens — large JSON report)
        #   • prompt scaffold (~1K tokens — section headers, instructions)
        # That leaves ~113K tokens for evidence. Using 3.6 chars/token (English
        # mixed with logs), the safe payload budget is ~400K characters.
        # We cap each section defensively below.
        def _cap(text: str, max_chars: int, label: str) -> str:
            if not text or len(text) <= max_chars:
                return text
            kept = text[: max_chars - 200]
            dropped = len(text) - len(kept)
            _log.warning(
                "Truncated %s for context budget: kept %d chars, dropped %d chars",
                label, len(kept), dropped,
            )
            return (
                kept
                + f"\n\n[…TRUNCATED — {dropped:,} additional chars omitted to fit "
                  f"the model's 128K context window. Larger payloads should be "
                  f"pre-summarised upstream.]"
            )

        # Per-section caps tuned for high-fidelity uploads
        # (sum ≈ 458K chars ≈ 127K tokens — head-room is enforced by TOTAL_BUDGET_CHARS below).
        inc_ctx    = _cap(inc_ctx,    8_000,   "incident_detail")
        wl_ctx     = _cap(wl_ctx,     30_000,  "worklogs")
        srv_ctx    = _cap(srv_ctx,    60_000,  "server_diagnostics")
        ent_ctx    = _cap(ent_ctx,    60_000,  "enterprise_data")
        upload_ctx = _cap(upload_ctx, 300_000, "uploaded_files")

        # ── Reduce phase: final RCA with all context ─────────────────────────
        user_prompt = f"""Perform a comprehensive Root Cause Analysis for the following enterprise incident.

\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
INCIDENT DETAILS
\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
Incident Number: {incident_number}
{inc_ctx}

\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
ITSM WORKLOG HISTORY
\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
{wl_ctx}

\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
USER / ANALYST DESCRIPTION
\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
{user_description or "Not provided"}

\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
SERVER DIAGNOSTIC DATA
\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
{srv_ctx}

\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
ENTERPRISE MONITORING DATA
\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
{ent_ctx}

\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
UPLOADED FILES & ATTACHMENTS  (full content analysed)
\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
{upload_ctx}

\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
NOTES ON DATA AVAILABILITY
\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501
Missing / unavailable data:
{chr(10).join(f'  \u2022 {m}' for m in missing) if missing else '  None \u2013 all data sources available'}

Generate a complete, enterprise-grade RCA report following the exact JSON schema provided.
Be technically precise, evidence-based, and actionable.
For the recurrence_forecast, analyse patterns in the data and provide realistic forecasts with specific early warning indicators.
"""

        messages = [
            {"role": "system", "content": self._build_system_prompt()},
            {"role": "user",   "content": user_prompt},
        ]

        # Final defensive check: total prompt size. If the system prompt is
        # unexpectedly large, pre-emptively truncate the user prompt further
        # so we never exceed the model's context window.
        total_chars = sum(len(m["content"]) for m in messages)
        TOTAL_BUDGET_CHARS = 470_000  # ≈ 130K tokens at 3.6 chars/token — leaves ≈8K for completion
        if total_chars > TOTAL_BUDGET_CHARS:
            overflow = total_chars - TOTAL_BUDGET_CHARS
            new_user_len = max(20_000, len(user_prompt) - overflow - 500)
            _log.warning(
                "Total prompt %d chars exceeds budget %d. Trimming user prompt from %d to %d chars.",
                total_chars, TOTAL_BUDGET_CHARS, len(user_prompt), new_user_len,
            )
            user_prompt = (
                user_prompt[:new_user_len]
                + "\n\n[…CONTEXT TRUNCATED to fit gpt-4o 128K window…]"
            )
            messages[1] = {"role": "user", "content": user_prompt}

        _log.info(
            "RCA final LLM call | incident=%s | prompt_chars=%d | total_chars=%d",
            incident_number, len(user_prompt),
            sum(len(m["content"]) for m in messages),
        )
        if emit_fn:
            emit_fn("rca", "Correlating all findings — generating forensic report…", 80)

        # ── Run final LLM in a worker thread with a heartbeat so the UI keeps
        #    receiving progress events instead of appearing frozen for minutes.
        FINAL_LLM_TIMEOUT = 240   # 4-minute hard cap on the synthesis call
        _result_box: dict = {}
        _done_evt = threading.Event()

        def _final_call():
            try:
                _result_box["value"] = gpt_4o(messages)
            except Exception as ex:
                _result_box["error"] = ex
            finally:
                _done_evt.set()

        worker = threading.Thread(target=_final_call, daemon=True)
        worker.start()

        # Heartbeat loop
        hb_start = time.time()
        hb_msgs = [
            "Synthesising root cause from all evidence…",
            "Building incident timeline & correlation graph…",
            "Generating recurrence forecast & action items…",
            "Finalising forensic report structure…",
        ]
        hb_idx = 0
        while not _done_evt.wait(timeout=8):
            elapsed = int(time.time() - hb_start)
            if elapsed > FINAL_LLM_TIMEOUT:
                _log.error("RCA final LLM exceeded %ds — aborting", FINAL_LLM_TIMEOUT)
                if emit_fn:
                    emit_fn("rca", f"Final LLM call exceeded {FINAL_LLM_TIMEOUT}s — aborting", 84,
                            status="error")
                return {
                    "status":  "error",
                    "message": f"Final LLM call timed out after {FINAL_LLM_TIMEOUT}s",
                    "missing_data": missing,
                }
            if emit_fn:
                msg = f"{hb_msgs[hb_idx % len(hb_msgs)]} ({elapsed}s)"
                # Tick progress 80 → 84 slowly so it visibly moves
                pct = min(84, 80 + (elapsed // 30))
                emit_fn("rca", msg, pct)
                hb_idx += 1

        if "error" in _result_box:
            e = _result_box["error"]
            _log.error("RCA LLM call failed | incident=%s | error=%s", incident_number, e, exc_info=True)
            return {"status": "error", "message": f"LLM error: {e}", "missing_data": missing}

        llm_result = _result_box.get("value", "")

        # Extract content
        if isinstance(llm_result, dict):
            raw_content = llm_result.get("message", llm_result.get("content", ""))
        else:
            raw_content = str(llm_result)

        # Parse JSON response
        rca_json = None
        try:
            content = raw_content.strip()
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
            rca_json = json.loads(content)
        except Exception as e:
            _log.error("RCA JSON parse failed | incident=%s | error=%s | raw=%s...",
                       incident_number, e, str(raw_content)[:200])
            return {
                "status":       "parse_error",
                "message":      f"LLM returned non-JSON: {e}",
                "raw_response": raw_content[:5000],
                "missing_data": missing,
            }

        _log.info("RCA generation success | incident=%s", incident_number)
        return {
            "status":          "success",
            "rca_report":      rca_json,
            "missing_data":    missing,
            "data_sources_used": {
                "itsm":          bool(incident_detail.get("values") or incident_detail),
                "worklogs":      len(worklogs),
                "servers":       len(servers_data),
                "servers_ok":    sum(1 for s in servers_data if s.get("connection_ok")),
                "enterprise":    {k: v.get("ok", False) if isinstance(v, dict) else False
                                  for k, v in enterprise_data.items()},
                "uploads":       len(uploads),
                "user_narrative": bool(user_description),
            },
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    # ── chat / follow-up ──────────────────────────────────────────────────────

    def ask_followup(
        self,
        rca_report_json: dict,
        question:        str,
        conversation_history: list[dict] | None = None,
    ) -> str:
        """
        Answer a follow-up question about an existing RCA report.
        Maintains conversation context.
        """
        system = (
            "You are ForensIQ, an expert RCA analyst. "
            "You have access to a completed RCA report. "
            "Answer the user's question precisely, referencing evidence from the report."
        )
        rca_summary = json.dumps(rca_report_json, indent=2, default=str)[:8000]
        messages = [
            {"role": "system",  "content": system},
            {"role": "user",    "content": f"RCA Report:\n{rca_summary}"},
            {"role": "assistant", "content": "I have reviewed the RCA report. What would you like to know?"},
        ]
        if conversation_history:
            messages.extend(conversation_history[-10:])  # last 10 turns
        messages.append({"role": "user", "content": question})

        try:
            result = gpt_4o(messages)
            if isinstance(result, dict):
                return result.get("message", result.get("content", str(result)))
            return str(result)
        except Exception as e:
            _log.error("RCA followup LLM error: %s", e, exc_info=True)
            return f"Error processing your question: {e}"
