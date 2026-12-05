export type Overview = {
  stats: { records: number; companies: number }
  coverage: { source: string; first_date: string; latest_date: string; records: number }[]
  alerts: number
  activity: { month: string; buy: number; sell: number; other: number; total: number }[]
  activity_latest_date: string | null
}

export type Baseline = {
  available_history_days?: number
  baseline_available?: boolean
  prior_365d_peak_buyers?: number
  comparison?: string
}

export type Priority = {
  score: number
  breakdown: { participation: number; historical_rarity: number; evidence_completeness: number }
  explanations: string[]
  disclaimer: string
}

export type Alert = {
  company_key: string
  company_name: string | null
  company_codes: Record<string, string>
  window_start: string
  window_end: string
  latest_disclosure_date: string | null
  latest_disclosure_time: string | null
  distinct_people: number
  purchase_rows: number
  net_shares: number
  purchase_value: string | null
  rule: string
  priority: Priority
  baseline: Baseline
  evidence_count: number
}

export type AlertDetail = Alert & {
  participants: { name: string; category: string; net_shares: number; buy_shares: number; sell_shares: number }[]
  evidence: {
    trade_date: string
    person_name: string
    side: string
    mode: string | null
    quantity: number
    value: string | null
    disclosure_date: string | null
    source: string
    filename: string
    source_row: number
    occurrences: { source: string; filename: string; source_row: number }[]
    filing_link: string | null
  }[]
  context: { event_date: string; event_type: string; summary: string; source_url: string | null; filename: string; source_row: number }[]
  market: { from_date: string; to_date: string; stock_return_pct: number; nifty50_return_pct: number | null; relative_return_pct: number | null } | null
}

export type Disclosure = {
  record_hash: string
  source: string
  company_code: string | null
  company: string | null
  person: string | null
  category: string | null
  side: string | null
  mode: string | null
  quantity: number | null
  value: string | null
  trade_date: string | null
  disclosure_date: string | null
  disclosure_time: string | null
  filename: string
  source_row: number
  provenance: { source: string; filename: string; source_row: number }[]
  filing_link: string | null
}

export type Alias = {
  source: string
  source_code: string
  company_key: string
  company_name: string
  link_method: string
  isin: string | null
}

export type Candidate = {
  pair_key: string
  left_source: string
  left_code: string
  left_name: string
  right_source: string
  right_code: string
  right_name: string
  normalized_name: string
}
