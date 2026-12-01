export type Items = Record<string, number>;

export interface PredictRequest {
  financial_features: Items;
  previous_year_features?: Items;
  supplied_ratios?: Items;
  mda_text: string;
}

export interface Factor {
  feature: string;
  label: string;
  value: number | null;
  standardised_value: number;
  contribution: number;
  direction: string;
}

export interface Signal {
  term: string;
  contribution: number;
  direction: string;
}

export interface Trace {
  financial_features_total: number;
  financial_features_imputed: number;
  financial_features_clipped: number;
  text_characters: number;
  vocabulary_size: number;
  vocabulary_terms_matched: number;
  previous_year_supplied: boolean;
  ratios_supplied: number;
}

export interface PredictResponse {
  financial_score: number;
  nlp_score: number;
  fusion_score: number;
  financial_percentile: number;
  nlp_percentile: number;
  fusion_percentile: number;
  score_type: string;
  risk_level: "Low" | "Medium" | "High";
  model_agreement: { label: string; percentile_gap: number; note: string };
  top_financial_factors: Factor[];
  top_text_signals: Signal[];
  text_contribution_to_fusion: number;
  trace: Trace;
  timing_ms: number;
  warnings: string[];
  limitations: string[];
  model_version: string;
}

export type CaseStatus = "open" | "in_review" | "closed";

export interface CaseSummary {
  id: number;
  title: string;
  company: string;
  status: CaseStatus;
  risk_level: PredictResponse["risk_level"];
  fusion_percentile: number;
  created_at: string;
  updated_at: string;
}

export interface SavedCase extends CaseSummary {
  notes: string;
  request: PredictRequest;
  snapshot: Pick<PredictResponse, "risk_level" | "fusion_score" | "fusion_percentile" | "financial_percentile" | "nlp_percentile" | "warnings" | "model_version"> & {
    fiscal_year: number | null;
    real: boolean;
    matched_example: boolean;
  };
  model_changed: boolean;
}

export type Period = "training" | "validation" | "test" | "late" | "after" | "outside";

export interface ProfileYear {
  period: Period;
  fiscal_year: number;
  status: string;
  note: string;
  facts: Record<"total_assets" | "sales" | "net_income" | "cash" | "long_term_debt" | "common_equity", number | null>;
  score: (Pick<PredictResponse, "fusion_score" | "fusion_percentile" | "financial_percentile" | "nlp_percentile" | "risk_level">) | null;
}

export interface CompanyProfile {
  id: string;
  name: string;
  scores_current: boolean;
  years: ProfileYear[];
}

export interface Preset {
  id: string;
  name: string;
  description: string;
  tags: string[];
  financial_features: Items;
  previous_year_features: Items;
  supplied_ratios?: Items;
  mda_text: string;
  real?: boolean;
  fiscal_year?: number;
}

export interface DemosResponse {
  real_note?: string;
  disclaimer: string;
  companies: Preset[];
}

export interface SystemInfo {
  api: { status: string; python: string; uptime_s: number; requests_served: number; last_predict_ms: number | null; model_load_s: number | null; error: string | null };
  model: {
    version: string;
    created_at: string | null;
    artifact_bytes: number | null;
    artifact_sha256: string;
    fit_set: { stage: string; rows: number; positives: number } | null;
    sklearn: string | null;
    financial_features: number;
    model_inputs: number;
    vocabulary_terms: number;
    fusion_form: string;
    equivalence_check_max_abs_diff: number | null;
  } | null;
  pipeline: { step: string; detail: string }[];
  research: Record<"test" | "late", { pr_auc: Record<string, number>; fusion_minus_financial: { delta: number; ci95: number[] } }> | null;
  notes: string[];
  components: { name: string; status: "ok" | "unavailable" | "not_connected" | "not_implemented"; detail: string }[];
  requests: {
    overall: Timing | null;
    routes: (Timing & { route: string })[];
    refused: number;
    server_errors: { at: string; method: string; route: string; status: number }[];
  };
  checked_at: string;
}

export interface Timing {
  count: number;
  median_ms: number;
  p95_ms: number;
  max_ms: number;
}

export interface RelBin {
  n: number;
  positives: number;
  mean_predicted: number;
  observed_rate: number;
  ci95: [number, number];
}

export interface ModelCalibration {
  brier: number;
  brier_ci95: number[];
  brier_skill_vs_train_prevalence: number;
  mean_predicted: number;
  observed_rate: number;
  reliability: RelBin[];
}

export interface BandRow {
  band: string;
  rows: number;
  positives: number;
  prevalence: number;
  share_flagged: number;
  positives_caught: number;
  roc_auc_financial: number | null;
  roc_auc_nlp: number | null;
  roc_auc_fusion: number | null;
}

export interface YearRow {
  fyear: number;
  rows: number;
  positives: number;
  prevalence: number;
  pr_auc_financial: number | null;
  pr_auc_nlp: number | null;
  pr_auc_fusion: number | null;
  roc_auc_financial: number | null;
  roc_auc_nlp: number | null;
  roc_auc_fusion: number | null;
}

export interface PeriodEvidence {
  rows: number;
  positives: number;
  prevalence: number;
  reference_brier_train_prevalence: number;
  train_prevalence: number;
  models: Record<"financial" | "nlp" | "fusion", ModelCalibration>;
  gain: { fractions: number[]; random: number[]; models: Record<"financial" | "nlp" | "fusion", number[]> };
  capture_at_5pct: {
    positives: number;
    both_financial_and_text: number;
    financial_only: number;
    text_only: number;
    neither: number;
    fusion: { tp: number; fp: number; fn: number; flagged: number };
  };
  by_size: BandRow[];
  by_text_length: BandRow[];
  by_year: YearRow[];
  disagreement: { share_of_rows: number; prevalence_when_disagree: number | null; prevalence_when_agree: number; positives_in_disagreement: number };
  top_ranked: { rank: number; gvkey: number; fyear: number; known_case: boolean; fusion_percentile: number }[];
}

export interface Evidence {
  scored_anything: boolean;
  probability_definition: string;
  brier_reference: string;
  periods: Record<"test" | "late", PeriodEvidence>;
  unavailable: string[];
  caveats: string[];
}

export interface Passage {
  index: number;
  start: number;
  end: number;
  text: string;
  contribution: number;
  contribution_with_generic_terms: number;
  terms: { term: string; contribution: number; count: number }[];
  highlights: [number, number][];
}

export interface Investigation {
  source: {
    company: string;
    description: string;
    fiscal_year: number | null;
    filing: { cik: number; filename: string; section: string } | null;
    text_characters: number;
    text_sha256: string;
  };
  reasons: { groups: { group: string; contribution: number; share_of_movement: number }[]; intercept: number; fusion_score: number; note: string };
  factors: DetailFactor[];
  passages: { passages_total: number; raising: Passage[]; lowering: Passage[]; term_total: number; generic_total: number; generic_rule: string; method: string };
  peers: {
    available: boolean;
    reason: string | null;
    fiscal_year: number | null;
    peers: number;
    definition: string;
    features: { feature: string; label: string; value: number; peer_median: number | null; percentile: number | null; peers_with_value: number; peers_missing: number }[];
  };
}

export interface InvestigateResponse {
  result: PredictResponse;
  investigation: Investigation;
}

export interface DetailFactor {
  feature: string;
  label: string;
  group: string;
  category: string;
  contribution: number;
  value: number | null;
  standardised_value: number;
  training_median: number | null;
  training_low: number | null;
  training_high: number | null;
  estimated: boolean;
  clipped: boolean;
}

export interface CompanyRow {
  id: string;
  name: string;
  real: boolean;
  fiscal_year: number | null;
  description: string;
  tags: string[];
  cik: number | null;
  total_assets: number | null;
  risk_level: PredictResponse["risk_level"] | null;
  fusion_percentile: number | null;
  financial_percentile: number | null;
  nlp_percentile: number | null;
  unscored_reason: string | null;
}

export interface CompanyInvestigation extends InvestigateResponse {
  company: CompanyRow;
  request: PredictRequest;
}

export type LevelCounts = Record<"Low" | "Medium" | "High" | "Unscored", number>;

export interface Overview {
  model: { loaded: boolean; version: string | null };
  companies: { total: number; real: number; fictional: number };
  distribution: Record<"real" | "fictional", LevelCounts> | null;
  profiles:
    | { available: false }
    | { available: true; companies: number; firm_years: number; scored: number; in_sample: number; unused: number; withheld: number; scores_current: boolean };
  cases: { total: number; open: number; in_review: number; closed: number; high_active: number; recent: (CaseSummary & { fiscal_year: number | null })[] };
}

export interface TermHit {
  term: string;
  contribution: number;
  generic: boolean;
  /** [start, end] positions in the whole text, counted in characters (code points) */
  spans: [number, number][];
}

/** A passage is the slice start..end of the text; highlights are relative to its start. */
export type IndexedPassage = Omit<Passage, "text">;

export interface PassageIndex {
  text: string;
  source: Investigation["source"];
  passages: IndexedPassage[];
  terms: TermHit[];
  generic_rule: string;
  method: string;
  units: string;
}

export interface PeerStats {
  percentile: number;
  p10: number;
  p25: number;
  median: number;
  p75: number;
  p90: number;
  with_value: number;
  missing: number;
}

export interface CompareValue {
  value: number | null;
  estimated: boolean;
  clipped: boolean;
  peer: PeerStats | null;
}

export interface CompareCompany extends CompanyRow {
  values: Record<string, CompareValue>;
  peers: Pick<Investigation["peers"], "available" | "reason" | "fiscal_year" | "peers" | "definition">;
  history: ProfileYear[] | null;
}

export interface Comparison {
  companies: CompareCompany[];
  features: { feature: string; label: string; category: string }[];
  notes: string[];
}

export interface CaseEvidence {
  id: number;
  case_id: number;
  start: number;
  end: number;
  quote: string;
  text_sha256: string;
  note: string;
  created_at: string;
}

export interface CaseEvent {
  id: number;
  kind: string;
  detail: string;
  at: string;
}

export type SplitName = "validation" | "test" | "late";

export interface ModelEntry {
  id: string;
  name: string;
  metrics: Record<string, number | null>;
  intervals: Record<string, [number, number]>;
}

export interface SplitResult {
  split: SplitName;
  role: string;
  rows: number;
  positives: number;
  prevalence: number;
  models: ModelEntry[];
  comparisons: { metric: string; model: string; baseline: string; delta: number; ci95: [number, number] }[];
}

export interface Count {
  rows: number;
  positives: number;
  purged_positives?: number;
}

export interface ModelResults {
  populations: {
    id: string;
    name: string;
    training: { metrics: null; note: string; fit_sets: Record<"tuning" | "final", Count> | null };
    splits: SplitResult[];
  }[];
  chosen: { model: string; kind: string; settings: Record<string, unknown>; fit_rows: number; fit_positives: number; scored_at: string }[];
  compared: {
    title: string;
    rows: number;
    positives: number;
    rule: string;
    options: { name: string; pr_auc: number; chosen: boolean }[];
    difference: { label: string; delta: number; ci95: [number, number] } | null;
  }[];
  size_control: { split: "validation"; caveat: string; rows: number; positives: number; models: ModelEntry[] } | null;
  power: { positives: number; firms: number; minimum_detectable: { correlation: number; pr_auc: number; relative_gain: number }[] } | null;
  llm: { model: string; seconds_per_document: number; documents: number } | null;
  unavailable: string[];
}

export interface DatasetFacts {
  version: {
    name: string;
    created_at: string;
    sources: Record<string, string>;
    attrition: { step: string; rows: number; positives: number }[];
    positives_by_year: { fiscal_year: number; positives: number }[];
  } | null;
  splits: {
    name: string;
    created_at: string;
    periods: Record<string, [number, number]>;
    excluded: string;
    purge: string;
    counts: Record<string, Record<string, Count>>;
    protocol: { file: string; version: string; sha256: string };
    file_sha256: string;
  } | null;
  leakage_tests: { summary: { passed: number; failed: number; skipped: number }; tests: { name: string; outcome: string; reason: string | null }[] } | null;
  issues: { recorded: string; items: string[] }[];
  v2: { status: string; gate: { set: string; events: number; minimum: number; met: boolean }[] } | null;
  unavailable: string[];
}

export interface FoundPassage {
  index: number;
  start: number;
  end: number;
  text: string;
  score: number;
  coverage: number;
  matched: string[];
  /** positions relative to the passage, counted in characters (code points) */
  highlights: [number, number][];
  sentence: [number, number];
}

export interface AskResult {
  question: string;
  answerable: boolean;
  reason: string | null;
  terms: { word: string; found_in: number }[];
  passages: FoundPassage[];
  passages_total: number;
  method: string;
  source: Investigation["source"];
}

export interface AskEvaluation {
  run_at: string;
  verified_by: string | null;
  current: boolean;
  summary: {
    answerable: { questions: number; complete: number; partial: number; missed: number; wrongly_declined: number; first_passage_relevant: number };
    unanswerable: { questions: number; correctly_declined: number };
    judgement: { questions: number; correctly_declined: number };
  };
}
