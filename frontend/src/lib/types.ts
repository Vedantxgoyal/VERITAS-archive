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
}
