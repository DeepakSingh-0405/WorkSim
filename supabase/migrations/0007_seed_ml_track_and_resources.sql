-- Chunk E1: Seed first Machine Learning (ML) scenario and 5 canonical ML Learning Hub resources
insert into public.scenarios (
  id,
  track,
  title,
  difficulty,
  summary,
  initial_codebase,
  initial_logs,
  sla_seconds,
  burn_rate_per_min,
  rubric_weights
)
values (
  '11111111-1111-4111-8111-111111111201',
  'ml',
  'Credit Risk Fraud Model Drift Incident',
  'intermediate',
  'Production fraud catch rate dropped while false negatives surged after a mobile SDK rollout changed telemetry distributions. Inspect dataset drift, select and calibrate a resilient model, define rollout guardrails, and coordinate in #ml-fraud-ops.',
  '{
    "task": {
      "channel": "#ml-fraud-ops",
      "objective": "Diagnose covariate shift in fraud-scorer-v2, select and calibrate the best replacement model, and define an offline/canary validation plan with strict rollback thresholds.",
      "acceptance_criteria": [
        "Inspect baseline vs production splits in Data Previewer and feature PSI/ECE in Metric Drift Dashboard.",
        "Configure experiment_plan.json with a calibrated model, decision threshold, temporal validation split, and PR-AUC focus.",
        "Configure production_readiness.json with canary rollout guardrails and share root-cause findings in #ml-fraud-ops."
      ]
    },
    "datasets": {
      "training_baseline": {
        "label": "Training Baseline (Q3 Holdout)",
        "rows": [
          {"txn_id": "t-101", "card_present_ratio": "0.82", "geo_velocity_kmh": 14, "device_age_days": 420, "amount_usd": 48.5, "fraud_label": 0},
          {"txn_id": "t-102", "card_present_ratio": "0.79", "geo_velocity_kmh": 620, "device_age_days": 3, "amount_usd": 890.0, "fraud_label": 1},
          {"txn_id": "t-103", "card_present_ratio": "0.85", "geo_velocity_kmh": 9, "device_age_days": 610, "amount_usd": 24.0, "fraud_label": 0},
          {"txn_id": "t-104", "card_present_ratio": "0.75", "geo_velocity_kmh": 540, "device_age_days": 5, "amount_usd": 640.0, "fraud_label": 1},
          {"txn_id": "t-105", "card_present_ratio": "0.81", "geo_velocity_kmh": 22, "device_age_days": 290, "amount_usd": 115.0, "fraud_label": 0}
        ]
      },
      "production_live": {
        "label": "Production Window (Last 24h)",
        "rows": [
          {"txn_id": "p-901", "card_present_ratio": "0.77", "geo_velocity_kmh": 410, "device_age_days": -1, "amount_usd": 720.0, "fraud_label": 1},
          {"txn_id": "p-902", "card_present_ratio": "0.80", "geo_velocity_kmh": 380, "device_age_days": -1, "amount_usd": 510.0, "fraud_label": 1},
          {"txn_id": "p-903", "card_present_ratio": "0.83", "geo_velocity_kmh": 190, "device_age_days": 12, "amount_usd": 92.0, "fraud_label": 0},
          {"txn_id": "p-904", "card_present_ratio": "0.76", "geo_velocity_kmh": 495, "device_age_days": -1, "amount_usd": 1140.0, "fraud_label": 1},
          {"txn_id": "p-905", "card_present_ratio": "0.84", "geo_velocity_kmh": 18, "device_age_days": 340, "amount_usd": 36.0, "fraud_label": 0}
        ]
      }
    },
    "candidate_models": [
      {
        "id": "fraud-scorer-v2-baseline",
        "name": "RandomForest Baseline (v2)",
        "pr_auc": 0.74,
        "recall_at_5fpr": 0.61,
        "brier_score": 0.19,
        "p99_latency_ms": 18,
        "shift_resilience": "Low — splits break on sentinel device_age_days=-1",
        "notes": "Current production model experiencing miscalibration after mobile SDK telemetry change."
      },
      {
        "id": "xgb-calibrated-isotonic",
        "name": "XGBoost + Isotonic Calibration",
        "pr_auc": 0.89,
        "recall_at_5fpr": 0.86,
        "brier_score": 0.06,
        "p99_latency_ms": 14,
        "shift_resilience": "High — handles missing/sentinel device age and calibrated probabilities",
        "notes": "Validated on out-of-time window with strong ranking and well-calibrated fraud risk scores."
      },
      {
        "id": "deep-mlp-uncalibrated",
        "name": "Deep Tabular MLP (Uncalibrated)",
        "pr_auc": 0.85,
        "recall_at_5fpr": 0.79,
        "brier_score": 0.16,
        "p99_latency_ms": 58,
        "shift_resilience": "Medium — high ECE variance and breaches 30ms p99 SLA",
        "notes": "Overconfident logits under geo_velocity covariate shift and exceeds checkout latency budget."
      }
    ],
    "drift_metrics": {
      "evaluation_window": "Last 24h vs Q3 Baseline",
      "baseline_pr_auc": 0.88,
      "current_pr_auc": 0.74,
      "baseline_ece": 0.03,
      "current_ece": 0.14,
      "features": [
        {"feature": "device_age_days", "psi": 0.48, "ks": 0.41, "status": "CRITICAL"},
        {"feature": "geo_velocity_kmh", "psi": 0.36, "ks": 0.33, "status": "CRITICAL"},
        {"feature": "amount_usd", "psi": 0.11, "ks": 0.12, "status": "WARNING"},
        {"feature": "card_present_ratio", "psi": 0.04, "ks": 0.05, "status": "OK"}
      ]
    },
    "files": {
      "experiment_plan.json": {
        "language": "json",
        "content": "{\n  \"selected_model\": \"fraud-scorer-v2-baseline\",\n  \"calibration_method\": \"none\",\n  \"decision_threshold\": 0.85,\n  \"validation_split\": \"random_shuffle\",\n  \"primary_metric\": \"accuracy\",\n  \"hypothesis\": \"\"\n}\n"
      },
      "production_readiness.json": {
        "language": "json",
        "content": "{\n  \"rollout_mode\": \"full_cutover\",\n  \"canary_percent\": 100,\n  \"rollback_psi_threshold\": 0.8,\n  \"max_p99_latency_ms\": 100,\n  \"shadow_logging\": false\n}\n"
      },
      "BRIEF.md": {
        "language": "markdown",
        "content": "# Incident Brief: Fraud Model Covariate Drift\n\n- **Service:** `fraud-scorer-v2`\n- **SLA:** 30 minutes | **Latency SLA:** p99 <= 30ms\n- **Channel:** `#ml-fraud-ops`\n- **Observation:** Mobile SDK v4.2 began emitting `device_age_days = -1` on fresh installs and altered IP geo-velocity calculation, causing baseline ECE to jump from `0.03` to `0.14`.\n"
      }
    },
    "timeline_events": [
      {
        "id": "evt-ml-psi",
        "at_seconds": 0,
        "severity": "critical",
        "title": "Drift Monitor Alert: device_age_days PSI = 0.48",
        "detail": "Covariate shift alert triggered on fraud-scorer-v2 live feature store."
      },
      {
        "id": "evt-ml-risk",
        "at_seconds": 120,
        "severity": "warning",
        "title": "Risk Ops Escalation: False Negatives Rising",
        "detail": "Chargeback queue grew 19% after uncalibrated scores drifted below 0.85 threshold."
      },
      {
        "id": "evt-ml-sre",
        "at_seconds": 300,
        "severity": "warning",
        "title": "Checkout Latency Budget Reminder",
        "detail": "Serving team requires canary rollout <= 25% traffic and p99 latency <= 30ms."
      }
    ]
  }'::jsonb,
  '[
    {
      "id": "ml-log-1",
      "timestamp": "2026-12-03T08:15:02Z",
      "level": "WARN",
      "service": "feature-drift-monitor",
      "message": "feature=device_age_days psi=0.48 ks=0.41 sentinel_minus_one_rate=0.60"
    },
    {
      "id": "ml-log-2",
      "timestamp": "2026-12-03T08:15:18Z",
      "level": "ERROR",
      "service": "fraud-scorer-v2",
      "message": "Calibration degradation pr_auc=0.74 ece=0.14 recall_at_5fpr=0.61"
    },
    {
      "id": "ml-log-3",
      "timestamp": "2026-12-03T08:15:40Z",
      "level": "INFO",
      "service": "model-registry",
      "message": "Candidate xgb-calibrated-isotonic benchmarked pr_auc=0.89 brier=0.06 p99_ms=14"
    }
  ]'::jsonb,
  1800,
  140.00,
  '{
    "Model Selection & Tuning": 25,
    "Data Analysis & Drift": 20,
    "Experiment Design": 20,
    "Results Communication": 20,
    "Production Readiness": 15
  }'::jsonb
)
on conflict (id) do nothing;

insert into public.learning_resources (
  id,
  track,
  dimension,
  topic,
  title,
  source_url,
  difficulty,
  estimated_reading_minutes,
  summary,
  snippet,
  takeaways,
  is_canonical
)
values
  (
    '22222222-2222-4222-8222-222222222301',
    'ml',
    'Model Selection & Tuning',
    'Probability Calibration & Thresholding',
    'scikit-learn: Probability Calibration Guide',
    'https://scikit-learn.org/stable/modules/calibration.html',
    'intermediate',
    14,
    'Explains isotonic vs sigmoid calibration, Brier score evaluation, and setting decision thresholds on calibrated risk probabilities.',
    'Use isotonic or sigmoid calibration and verify low Brier score before tuning operating thresholds on imbalanced classifiers.',
    '["Compare PR-AUC and Brier score together rather than raw accuracy.", "Apply isotonic calibration when sufficient validation samples exist.", "Align decision thresholds with calibrated risk probabilities."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222302',
    'ml',
    'Data Analysis & Drift',
    'Covariate Shift & PSI/KS Monitoring',
    'Evidently AI: Data Drift & PSI Reference',
    'https://docs.evidentlyai.com/metrics/all-metrics#data-drift',
    'beginner',
    12,
    'Covers interpreting Population Stability Index (PSI) and Kolmogorov-Smirnov (KS) statistics to isolate shifting production features.',
    'PSI > 0.25 indicates critical distribution shift requiring retraining or pipeline inspection.',
    '["Check sentinel or missing-value spikes first when PSI crosses 0.25.", "Compare baseline holdout samples side-by-side with live inference windows.", "Correlate feature drift with calibration ECE degradation."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222303',
    'ml',
    'Experiment Design',
    'Temporal Splits & Leakage Prevention',
    'Google Rules of Machine Learning: Evaluation & Splits',
    'https://developers.google.com/machine-learning/guides/rules-of-ml',
    'intermediate',
    15,
    'Details why random shuffles leak future fraud patterns and why temporal out-of-time validation splits with PR-AUC are essential.',
    'Always evaluate time-evolving fraud models on an out-of-time temporal split using PR-AUC instead of accuracy.',
    '["Use temporal/out-of-time splits rather than random row shuffling.", "Evaluate imbalanced fraud classifiers using PR-AUC and Recall@FPR.", "Write an explicit testable hypothesis linking feature drift to model selection."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222304',
    'ml',
    'Results Communication',
    'Model Risk & Stakeholder Briefs',
    'Model Cards for Model Reporting',
    'https://arxiv.org/abs/1810.03993',
    'beginner',
    10,
    'Structured reporting pattern for communicating performance gaps, calibration metrics, caveats, and mitigation rollout steps.',
    'State the shifting feature root cause, offline benchmark metrics, and bounded canary plan clearly for risk and engineering stakeholders.',
    '["Quantify baseline vs drifted PR-AUC and ECE clearly.", "Explain why competing candidates were rejected (e.g. latency or miscalibration).", "Communicate canary scope and rollback triggers to Risk Ops."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222305',
    'ml',
    'Production Readiness',
    'Canary Rollouts & Automated Rollback',
    'SRE Workbook: Canary Releases for ML Services',
    'https://sre.google/workbook/canarying-releases/',
    'intermediate',
    12,
    'Covers staged canary traffic slices, shadow scoring, latency budgets, and automated metric-driven rollback thresholds.',
    'Deploy calibrated model updates behind a <= 25% canary with shadow logging, p99 latency bounds, and strict PSI rollback triggers.',
    '["Avoid 100% immediate cutovers during active distribution drift.", "Enforce strict p99 latency budgets alongside model quality metrics.", "Enable shadow logging and automated PSI rollback thresholds."]'::jsonb,
    true
  )
on conflict (id) do nothing;
