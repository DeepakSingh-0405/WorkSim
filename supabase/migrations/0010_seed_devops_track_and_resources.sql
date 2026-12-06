-- Chunk E4: Seed DevOps / SRE scenario and 5 canonical DevOps Learning Hub resources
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
  '11111111-1111-4111-8111-111111111501',
  'devops',
  'K8s Checkout API OOMKill & Terraform Lock Outage',
  'intermediate',
  'Production checkout pods entered CrashLoopBackOff (exit code 137 OOMKilled) at 512Mi while a stale CI Terraform lock blocks deployment. Inspect Topology Telemetry and Grafana Dashboard, run simulated read-only diagnostics in the SRE CLI, follow Runbooks to define safe remediation + PromQL alerting, and author a blameless post-mortem.',
  '{
    "task": {
      "channel": "#sre-prod-sev1",
      "objective": "Diagnose the OOMKill (512Mi -> >=1024Mi) and stale Terraform state lock in the simulated cluster, define safe remediation & rollback automation in remediation_plan.json, author a blameless post-mortem in postmortem.json, and coordinate responders in #sre-prod-sev1.",
      "acceptance_criteria": [
        "Inspect Grafana Dashboard, Topology Telemetry, and Runbooks, and run SRE Diagnostic CLI checks (`kubectl get pods`, `terraform state list`).",
        "Configure remediation_plan.json with memory limit >= 1024Mi, safe Terraform lock verification/unlock action, CI pre-deploy rollback check, and PromQL memory alert rule.",
        "Complete blameless postmortem.json with root cause, timeline highlights, >=2 action items, and share mitigation updates in #sre-prod-sev1."
      ]
    },
    "topology": [
      {"id": "node-alb", "name": "ingress-alb-prod", "kind": "LoadBalancer", "status": "DEGRADED", "detail": "5xx upstream errors 34.2%; healthy targets 1/4"},
      {"id": "node-api", "name": "checkout-api-7d9f", "kind": "Kubernetes Deployment", "status": "CRITICAL", "detail": "CrashLoopBackOff (OOMKilled exit 137, 14 restarts, memory limit 512Mi)"},
      {"id": "node-tf", "name": "terraform-state-prod", "kind": "State Backend (Simulated)", "status": "LOCKED", "detail": "Lock ID: tf-lock-8891a held by aborted ci-runner-04 since 08:42Z"},
      {"id": "node-pg", "name": "postgres-orders-primary", "kind": "Database", "status": "HEALTHY", "detail": "Connections 38/200, replication lag 12ms"}
    ],
    "grafana_metrics": [
      {"id": "m-mem", "panel": "container_memory_working_set_bytes", "current": "512Mi / 512Mi (100%)", "baseline": "290Mi / 1024Mi", "pct": 100, "severity": "CRITICAL"},
      {"id": "m-5xx", "panel": "http_requests_5xx_rate", "current": "34.2%", "baseline": "0.1%", "pct": 68, "severity": "CRITICAL"},
      {"id": "m-p99", "panel": "http_request_duration_p99_ms", "current": "1840ms", "baseline": "95ms", "pct": 88, "severity": "WARNING"},
      {"id": "m-restarts", "panel": "kube_pod_container_status_restarts_total", "current": "14 restarts", "baseline": "0 restarts", "pct": 90, "severity": "CRITICAL"}
    ],
    "runbooks": [
      {
        "id": "RB-01",
        "title": "Mitigate Pod OOMKill & CrashLoopBackOff",
        "steps": [
          "Run `kubectl get pods` and `kubectl describe pod checkout-api-7d9f` in SRE Diagnostic CLI.",
          "Confirm Last State Terminated Reason: OOMKilled (Exit Code 137).",
          "Raise container memory limit from 512Mi to >= 1024Mi (e.g., 1024Mi or 1536Mi) and ensure HPA min replicas >= 3."
        ]
      },
      {
        "id": "RB-02",
        "title": "Safely Clear Stale Terraform State Lock",
        "steps": [
          "Run `terraform state list` and `terraform lock-info` in SRE Diagnostic CLI to confirm CI runner ci-runner-04 exited cleanly with no active apply.",
          "Unlock stale lock ID `tf-lock-8891a` only after verifying zero concurrent CI apply jobs.",
          "Add CI timeout cleanup and memory-pressure PromQL alert (>= 85% working_set / limit) to prevent silent recurrence."
        ]
      }
    ],
    "simulated_cli": {
      "kubectl get pods": "NAME                            READY   STATUS             RESTARTS   AGE\ncheckout-api-7d9f-abc12         0/1     CrashLoopBackOff   14         22m\ncheckout-api-7d9f-def34         1/1     Running            4          22m\ningress-proxy-99a1              1/1     Running            0          4d",
      "kubectl describe pod checkout-api-7d9f": "Pod: checkout-api-7d9f-abc12 (SIMULATED)\nLast State: Terminated\n  Reason: OOMKilled\n  Exit Code: 137\nLimits:\n  memory: 512Mi\nEvents:\n  Warning BackOff  Back-off restarting failed container checkout-api",
      "kubectl top pods": "NAME                    CPU(cores)   MEMORY(bytes)\ncheckout-api-7d9f-abc12 410m         511Mi\ncheckout-api-7d9f-def34 295m         489Mi",
      "terraform lock-info": "Simulated State Lock Info:\nLock ID: tf-lock-8891a\nWho: ci-runner-04 (job exited 18m ago - STALE)\nOperation: OperationTypeApply",
      "terraform state list": "aws_eks_cluster.prod\nkubernetes_deployment.checkout_api\naws_db_instance.orders_primary"
    },
    "files": {
      "remediation_plan.json": {
        "language": "json",
        "content": "{\n  \"root_cause_component\": \"unknown\",\n  \"oom_memory_limit_mi\": 512,\n  \"hpa_min_replicas\": 1,\n  \"terraform_lock_action\": \"wait\",\n  \"automation_guardrail\": \"\",\n  \"promql_alert_expr\": \"\",\n  \"alert_threshold_pct\": 99\n}\n"
      },
      "postmortem.json": {
        "language": "json",
        "content": "{\n  \"incident_summary\": \"\",\n  \"root_cause\": \"\",\n  \"blameless_tone_confirmed\": false,\n  \"mitigation_steps\": \"\",\n  \"action_items\": []\n}\n"
      }
    },
    "timeline_events": [
      {
        "id": "evt-devops-oom",
        "at_seconds": 0,
        "severity": "critical",
        "title": "PagerDuty SEV-1: checkout-api CrashLoopBackOff (OOMKilled)",
        "detail": "5xx error rate reached 34.2% as pods exceed 512Mi memory limit."
      },
      {
        "id": "evt-devops-lock",
        "at_seconds": 120,
        "severity": "warning",
        "title": "CI/CD Deploy Blocked by Terraform State Lock",
        "detail": "Hotfix pipeline blocked on stale lock tf-lock-8891a left by crashed ci-runner-04."
      },
      {
        "id": "evt-devops-obs",
        "at_seconds": 240,
        "severity": "warning",
        "title": "Observability Lead Request",
        "detail": "Ensure PromQL memory saturation alert fires at <= 85% before hard OOMKill occurs."
      }
    ]
  }'::jsonb,
  '[
    {
      "id": "devops-log-1",
      "timestamp": "2026-12-06T08:42:10Z",
      "level": "ERROR",
      "service": "kubelet-node-03",
      "message": "Memory cgroup out of memory: Kill process checkout-api pid 4128 score 998 limit=512Mi exit=137"
    },
    {
      "id": "devops-log-2",
      "timestamp": "2026-12-06T08:43:02Z",
      "level": "WARN",
      "service": "terraform-ci",
      "message": "Error acquiring state lock id=tf-lock-8891a holder=ci-runner-04 (job timed out)"
    },
    {
      "id": "devops-log-3",
      "timestamp": "2026-12-06T08:44:15Z",
      "level": "INFO",
      "service": "prometheus-eval",
      "message": "No alert configured for container_memory_working_set_bytes / kube_pod_container_resource_limits > 0.85"
    }
  ]'::jsonb,
  1800,
  160.00,
  '{
    "Infrastructure Diagnosis": 25,
    "Incident Response": 25,
    "Automation & Tooling": 20,
    "Monitoring & Alerting": 15,
    "Post-Mortem Documentation": 15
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
    '22222222-2222-4222-8222-222222222601',
    'devops',
    'Infrastructure Diagnosis',
    'Kubernetes OOMKill (Exit 137) & Resource Requests/Limits',
    'Kubernetes Docs: Resource Management for Pods and Containers',
    'https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/',
    'intermediate',
    12,
    'Explains how Linux cgroup limits trigger OOMKills (exit 137) when working set memory hits pod limits and how to size limits cleanly.',
    'Always correlate kubectl describe pod OOMKilled events with container_memory_working_set_bytes saturation before resizing limits.',
    '["Check exit code 137 and Last State Terminated: OOMKilled in kubectl describe.", "Right-size container memory limits with headroom above p99 working set.", "Verify healthy replica counts and readiness probes post-resize."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222602',
    'devops',
    'Incident Response',
    'SEV-1 Triage, Runbooks & Blast Radius Containment',
    'Google SRE Book: Managing Incidents & Runbook Execution',
    'https://sre.google/sre-book/managing-incidents/',
    'beginner',
    13,
    'Covers structured incident command, following verified runbooks, communicating status, and protecting production stability under SLA pressure.',
    'Verify simulated cluster state and follow documented runbook checks before unlocking Terraform locks or scaling workloads.',
    '["Follow documented runbook steps before destructive state actions.", "Coordinate clear status updates in the incident channel.", "Keep replica capacity redundant during recovery."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222603',
    'devops',
    'Automation & Tooling',
    'Terraform State Locking & CI Recovery Automation',
    'HashiCorp Terraform: State Locking & Safe Unlock Procedures',
    'https://developer.hashicorp.com/terraform/language/state/locking',
    'intermediate',
    10,
    'Explains when a state lock is stale after a crashed CI runner, how to inspect lock metadata safely, and CI/CD guardrails to prevent lock leaks.',
    'Never force-unlock state blindly; inspect lock owner/timestamp first and enforce CI job timeouts and lock-release hooks.',
    '["Inspect lock ID and holder status before unlocking stale state.", "Pair lock recovery with CI pipeline timeout & cleanup hooks.", "Automate pre-deploy smoke/canary verification."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222604',
    'devops',
    'Monitoring & Alerting',
    'Prometheus PromQL Memory Saturation Alerts',
    'Prometheus Best Practices: Alerting on Memory Saturation',
    'https://prometheus.io/docs/practices/alerting/',
    'intermediate',
    11,
    'Details writing symptom and saturation PromQL alerts for container_memory_working_set_bytes well before hard OOMKills occur.',
    'Alert on container_memory_working_set_bytes / limit >= 0.80-0.85 rather than waiting for 100% OOMKill crashes.',
    '["Alert on working_set ratio <= 85% to give responders lead time.", "Include 5xx rate and restart-rate alerts alongside memory.", "Route actionable alerts directly to runbooks."]'::jsonb,
    true
  ),
  (
    '22222222-2222-4222-8222-222222222605',
    'devops',
    'Post-Mortem Documentation',
    'Blameless Post-Mortems & Preventative Action Items',
    'Google SRE Workbook: Postmortem Culture & Action Tracking',
    'https://sre.google/sre-book/postmortem-culture/',
    'beginner',
    10,
    'Structured guide to writing blameless root-cause post-mortems with concrete owned follow-up engineering actions.',
    'Focus on systemic fixes (resource sizing, PromQL alerts, CI lock cleanup) with clear owners and dates instead of blaming individuals.',
    '["Document systemic technical root causes without blaming people.", "Capture concrete mitigation steps and measurable customer impact.", "List >=2 preventative action items with owners and due dates."]'::jsonb,
    true
  )
on conflict (id) do nothing;
