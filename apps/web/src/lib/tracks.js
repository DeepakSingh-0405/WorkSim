export const VALID_SURFACE_MODES = ["minimalist"];

export const TRACKS = [
  {
    id: "swe",
    name: "Software Engineering",
    shortName: "SWE",
    role: "Backend / Full-Stack",
    accentHex: "#38bdf8",
    summary: "Investigate production incidents, patch services, verify tests, and align stakeholders.",
    tools: ["Monaco Editor", "Linux Terminal", "Log Tail", "Multi-Agent Slack"],
    uiFeel: "technical-3d",
    feelLabel: "Technical · Animated + 3D",
    rubric: [
      { dimension: "Root Cause Debugging", weight: 25 },
      { dimension: "Code Quality & Testing", weight: 25 },
      { dimension: "System Design Thinking", weight: 20 },
      { dimension: "Stakeholder Communication", weight: 20 },
      { dimension: "Incident Prioritization", weight: 10 },
    ],
    surface: {
      defaultMode: "minimalist",
      supportedModes: ["minimalist"],
      futureModes: ["animated", "3d"],
    },
  },
  {
    id: "ml",
    name: "Machine Learning",
    shortName: "ML",
    role: "ML Engineer / Data Scientist",
    accentHex: "#818cf8",
    summary: "Diagnose feature drift, compare experiment tradeoffs, and validate production readiness.",
    tools: ["Data Previewer", "Model Inspector", "Metric Drift Dashboard", "Slack"],
    uiFeel: "technical-3d",
    feelLabel: "Technical · Animated + 3D",
    rubric: [
      { dimension: "Model Selection & Tuning", weight: 25 },
      { dimension: "Data Analysis & Drift", weight: 20 },
      { dimension: "Experiment Design", weight: 20 },
      { dimension: "Results Communication", weight: 20 },
      { dimension: "Production Readiness", weight: 15 },
    ],
    surface: {
      defaultMode: "minimalist",
      supportedModes: ["minimalist"],
      futureModes: ["animated", "3d"],
    },
  },
  {
    id: "pm",
    name: "Product Management",
    shortName: "PM",
    role: "Technical / Growth PM",
    accentHex: "#f59e0b",
    summary: "Run cohort analytics, prioritize competing roadmap bets, and author crisp PRDs.",
    tools: ["PRD Editor", "Feature Kanban", "DuckDB Analytics Studio", "Slack"],
    uiFeel: "minimal-editorial",
    feelLabel: "Non-Technical · Minimal",
    rubric: [
      { dimension: "User Story Quality", weight: 25 },
      { dimension: "Problem Definition", weight: 20 },
      { dimension: "Prioritization Framework", weight: 20 },
      { dimension: "Stakeholder Alignment", weight: 20 },
      { dimension: "Metrics & Success Criteria", weight: 15 },
    ],
    surface: {
      defaultMode: "minimalist",
      supportedModes: ["minimalist"],
      futureModes: ["animated"],
    },
  },
  {
    id: "sales",
    name: "Sales & Business Development",
    shortName: "Sales",
    role: "Account Executive / BDR",
    accentHex: "#fb7185",
    summary: "Handle security and pricing objections, protect margins in CPQ, and advance deals.",
    tools: ["CRM Pipeline", "Email Composer", "CPQ Deal Calculator", "Notes"],
    uiFeel: "minimal-editorial",
    feelLabel: "Non-Technical · Minimal",
    rubric: [
      { dimension: "Objection Handling", weight: 25 },
      { dimension: "Prospecting & Discovery", weight: 20 },
      { dimension: "Solution Presentation", weight: 20 },
      { dimension: "Relationship Building", weight: 20 },
      { dimension: "Closing Technique", weight: 15 },
    ],
    surface: {
      defaultMode: "minimalist",
      supportedModes: ["minimalist"],
      futureModes: ["animated"],
    },
  },
  {
    id: "devops",
    name: "DevOps & SRE",
    shortName: "DevOps",
    role: "SRE / Infrastructure Engineer",
    accentHex: "#34d399",
    summary: "Triage simulated cluster outages, analyze telemetry, and write blameless post-mortems.",
    tools: ["SRE Diagnostic CLI", "Topology Telemetry", "Grafana Dashboard", "Runbooks"],
    uiFeel: "technical-3d",
    feelLabel: "Technical · Animated + 3D",
    rubric: [
      { dimension: "Infrastructure Diagnosis", weight: 25 },
      { dimension: "Incident Response", weight: 25 },
      { dimension: "Automation & Tooling", weight: 20 },
      { dimension: "Monitoring & Alerting", weight: 15 },
      { dimension: "Post-Mortem Documentation", weight: 15 },
    ],
    surface: {
      defaultMode: "minimalist",
      supportedModes: ["minimalist"],
      futureModes: ["animated", "3d"],
    },
  },
  {
    id: "fde",
    name: "Forward Deployed Engineering",
    shortName: "FDE",
    role: "Solutions Architect / FDE",
    accentHex: "#2dd4bf",
    summary: "Prototype live client adapters under constraints and translate architecture decisions.",
    tools: ["Hybrid Monaco Codebase", "Terminal", "Client Briefing Panel"],
    uiFeel: "technical-3d",
    feelLabel: "Technical · Animated + 3D",
    rubric: [
      { dimension: "Client Engineering", weight: 25 },
      { dimension: "Rapid Prototyping", weight: 20 },
      { dimension: "Technical Communication", weight: 20 },
      { dimension: "Solution Architecture", weight: 20 },
      { dimension: "Stakeholder Management", weight: 15 },
    ],
    surface: {
      defaultMode: "minimalist",
      supportedModes: ["minimalist"],
      futureModes: ["animated", "3d"],
    },
  },
];

export function getTrackById(trackId) {
  return TRACKS.find((track) => track.id === trackId) || null;
}

export function resolveSurfaceMode(trackId, requestedMode) {
  const track = getTrackById(trackId);
  if (requestedMode && track?.surface.supportedModes.includes(requestedMode)) {
    return requestedMode;
  }
  return track?.surface.defaultMode || "minimalist";
}
