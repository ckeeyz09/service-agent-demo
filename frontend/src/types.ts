export type Verdict = "pass" | "block" | "escalate" | "approval_required";

export interface Gate {
  gate: string;
  verdict: Verdict;
  rule: string;
  detail: string;
}

export interface RetrievalHit {
  chunk_id: string;
  doc_id: string;
  doc_title: string;
  doc_type: string;
  authority: number;
  authority_label: string;
  effective_date: string;
  status: string;
  heading: string;
  excerpt: string;
  score: number;
  lexical_score: number;
  citable: boolean;
  excluded_reason: string | null;
}

export interface TraceStep {
  kind: "resolve" | "query" | "retrieve" | "gate" | "action" | "handoff";
  label: string;
  detail: Record<string, unknown>;
  ms: number;
}

export interface Citation {
  doc_id: string;
  doc_title: string;
  heading: string;
  effective_date: string;
  authority_label: string;
}

export interface Turn {
  session_id: string;
  turn_id: string;
  utterance: string;
  reply: string;
  intent: string;
  disposition: "contained" | "escalated" | "approval_required" | "blocked";
  confidence: number;
  verification: string;
  trace: TraceStep[];
  gates: Gate[];
  citations: Citation[];
  next_steps: string[];
  handoff: Record<string, unknown> | null;
  composer: string;
  composer_fallback: boolean;
  latency_ms: number;
}

export interface Persona {
  id: string;
  name: string;
  context: string;
  proves: string;
  prompts: string[];
  authorized: boolean;
}

export interface ValueModel {
  in_scope_contacts_monthly: number;
  contained_monthly: number;
  deflection_value_monthly: number;
  handoff_efficiency_value_monthly: number;
  agent_run_cost_monthly: number;
  net_monthly: number;
  net_annualised: number;
  note: string;
}

export interface Kpis {
  empty: boolean;
  turns: number;
  sessions: number;
  containment_rate?: number;
  turn_containment_rate?: number;
  escalation_rate?: number;
  approval_rate?: number;
  grounded_answer_rate?: number | null;
  briefed_handoff_rate?: number | null;
  avg_latency_ms?: number;
  p90_latency_ms?: number;
  avg_turns_per_session?: number;
  policy_gate_blocks?: number;
  composer_defects_caught?: number;
  credit_issued_total?: number;
  credit_held_for_approval?: number;
  intent_mix?: Record<string, number>;
  disposition_mix?: Record<string, number>;
  assumptions: Record<string, number>;
  value: ValueModel;
}

export interface PortfolioItem {
  intent: string;
  volume_share: number;
  automation: "in" | "out" | "later";
  value: number;
  feasibility: number;
  rationale: string;
}

export interface KpiCommitment {
  kpi: string;
  baseline: string;
  target: string;
  design_link: string;
  instrument: string;
}

export interface CorpusDoc {
  doc_id: string;
  title: string;
  type: string;
  authority: number;
  effective_date: string;
  status: string;
}

export interface ScopePayload {
  portfolio: PortfolioItem[];
  kpi_tree: {
    north_star: { name: string; baseline: string; target: string; why: string };
    commit: KpiCommitment[];
    refuse_to_commit: { kpi: string; why: string }[];
  };
  tools: { name: string; description: string }[];
  corpus: CorpusDoc[];
}
