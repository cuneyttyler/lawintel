export interface User {
  id: string
  email: string
  username: string
  first_name: string
  last_name: string
  tier: 'free' | 'pro' | 'enterprise'
  default_response_mode: 'plain' | 'professional'
  organization: string | null
  is_staff: boolean
  email_verified: boolean
}

export interface UsageItem {
  kind: string
  label: string
  period?: 'daily' | 'monthly'
  used: number
  /** null: no limit on this plan. */
  limit: number | null
}

export interface Usage {
  plan: User['tier']
  period_start: string
  renews_on: string
  items: UsageItem[]
}

export interface PlanCatalogue {
  kinds: { kind: string; label: string; period?: 'daily' | 'monthly' }[]
  plans: { key: string; limits: Record<string, number | null> }[]
}

export interface Country {
  code: string
  name: string
  locale: string
}

export interface Source {
  id: number
  key: string
  name: string
  country: Country
  source_type: string
  base_url: string
  last_synced_at: string | null
  is_active: boolean
}

export type DocType = 'decision' | 'legislation'

export interface DocumentListItem {
  id: string
  title: string
  doc_type: DocType
  source_name: string
  source_key: string
  country: string
  court_chamber: string
  decision_date: string | null
  esas_no: string
  karar_no: string
  norm_type: string
  snippet: string
  duplicate_count: number
}

export interface LegislationArticle {
  id: string
  article_no: string
  text: string
}

export interface CitationLinkOut {
  id: string
  to_document: string | null
  to_document_title: string | null
  to_article: string | null
  to_article_ref: string | null
  citation_text: string
}

/** LLM tarafından kararın metninden çıkarılmış, tıklanabilir bir atıf. */
export interface DocumentReference {
  /** Metinde geçen birebir ifade. */
  text: string
  /** 'decision' | 'legislation' */
  type: 'decision' | 'legislation'
  /** Arama sayfasına götürücek kısa sorgu. */
  query: string
}

/** A document's AI-written summary. `summary_generated_at` is null until one has been made. */
export interface DocumentSummary {
  summary: string
  dispute_subject: string
  outcome: string
  summary_generated_at: string | null
  /** References in the summary that were not found in the document itself. */
  summary_flags: string[]
}

/** Read from the document's own text when it was stored, by rule; keys only where found. */
export interface DocumentFacts {
  esas_no?: string
  karar_no?: string
  decision_date?: string
  filing_date?: string
  case_type?: string
  court?: string
  outcome?: string
  remedy?: string
  cited_laws?: { number: string; name: string }[]
  cited_articles?: string[]
  cited_decisions?: { esas_no: string; karar_no: string }[]
  law_number?: string
  adopted_on?: string
  gazette_date?: string
  gazette_number?: string
  /** The source's listing values, where they disagreed with the text. */
  listing?: { esas_no: string; karar_no: string; decision_date: string }
  /** What the source's API states outright (AYM). */
  source?: {
    decision_type?: string
    outcome?: string
    application_date?: string
    gazette_date?: string
    gazette_number?: string | number
    subject?: string
  }
}

export interface DocumentDetail extends DocumentListItem, DocumentSummary {
  url: string
  facts: DocumentFacts
  /** e.g. "listing_esas_no", "no_date". */
  quality_issues: string[]
  full_text: string
  /** 'KESİNLEŞTİ' / 'KESİNLEŞMEDİ' where the source reports it, as of when the decision was fetched. */
  finality: string
  fetched_at: string
  articles: LegislationArticle[]
  citations_out: CitationLinkOut[]
}

export interface Paginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
  fallback?: boolean
  deep_search?: boolean
}

/** One part of a source that was sent to the model, labelled as the answer cites it. */
export interface CitationPassage {
  /** "2.1": source 2, passage 1. */
  label: string
  /** Character offsets into the document's full text. */
  start: number
  end: number
  text: string
}

export interface Citation {
  index: number
  document_id: string
  title: string
  source: string
  /** 'decision' | 'legislation' | 'case_document' (a synced UYAP document, which has no page of its own). */
  doc_type?: string
  url: string
  ref: string
  snippet: string
  /** Absent on answers stored before passage-level citations existed. */
  passages?: CitationPassage[]
}

export interface VerificationIssue {
  type: 'unknown_marker' | 'unverified_case_number' | 'unverified_law_number' | 'unverified_article' | 'no_citations'
  text: string
  detail: string
}

/** The result of checking an answer's references against its sources. Empty for answers that make no claims. */
export interface Verification {
  status?: 'ok' | 'issues'
  issues?: VerificationIssue[]
  cited?: string[]
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations: Citation[]
  verification?: Verification
  /** The answer stopped early and only the part that had arrived was kept. */
  incomplete?: boolean
  /** Client-side only: why this answer failed, for the request that just ran. */
  error?: string
  created_at: string
}

export interface ChatSession {
  id: string
  title: string
  scope_document: string | null
  scope_matter: string | null
  scope_upload: string | null
  created_at: string
  updated_at: string
}

export interface ChatSessionDetail extends ChatSession {
  messages: ChatMessage[]
}

// --- Practice management (product.md §8) ---

export type MatterStage = 'on_inceleme' | 'dilekce_hazirligi' | 'durusma_bekleniyor' | 'karar' | 'kapanis'

export interface Matter {
  id: string
  title: string
  stage: MatterStage
  case_file: string | null
  client_name: string
  notes: string
  created_at: string
  updated_at: string
}

export interface MatterLink {
  id: string
  matter: string
  document: string | null
  document_detail: DocumentListItem | null
  chat_session: string | null
  created_at: string
}

export interface MatterDetail extends Matter {
  links: MatterLink[]
}

export interface Folder {
  id: string
  name: string
  parent: string | null
  shared_with_org: boolean
  item_count: number
  created_at: string
}

export interface LibraryItem {
  id: string
  folder: string | null
  document: string
  document_detail: DocumentListItem
  note: string
  tags: string[]
  created_at: string
}

export interface DeadlineRule {
  key: string
  name: string
  base_event: string
  offset_days: number
  description: string
}

export type DeadlineStatus = 'pending' | 'done' | 'dismissed'
export type DeadlineSource = 'auto' | 'rule' | 'manual'

export interface Deadline {
  id: string
  matter: string | null
  title: string
  due_date: string
  rule: string | null
  rule_detail: DeadlineRule | null
  source: DeadlineSource
  reminder_offsets: number[]
  status: DeadlineStatus
  created_at: string
}

/** One of the user's own uploaded documents. */
export interface Upload {
  id: string
  title: string
  original_name: string
  size: number
  matter: string | null
  /** 'ok', 'empty' (no text layer, e.g. a scan) or 'failed' (could not be read). */
  text_status: 'ok' | 'empty' | 'failed'
  analyzed_at: string | null
  created_at: string
}

export interface UploadDetail extends Upload {
  full_text: string
  summary: string
  chronology: { date: string; event: string }[]
}

/** A petition being written. */
export interface Draft {
  id: string
  title: string
  matter: string | null
  template: string | null
  values: Record<string, string>
  body: string
  created_at: string
  updated_at: string
}

export interface PrecedentSuggestion extends DocumentListItem {
  /** How to cite this decision in a petition. */
  citation_line: string
}

export interface DraftedSection {
  text: string
  verification: Verification
  sources: { document_id: string; title: string; ref: string; source: string }[]
}

export interface PetitionTemplate {
  key: string
  title: string
  category: string
  body_template: string
  merge_fields: string[]
}

export interface NispiVekaletUcretiResult {
  dava_degeri: number
  total_fee: number
  breakdown: { from: number; to: number; rate_percent: number; fee: number }[]
}

export interface YasalFaizResult {
  principal: number
  annual_rate_percent: number
  days: number
  interest: number
  total: number
}

export interface IcraHarciResult {
  tutar: number
  rate_percent: number
  harc: number
}

// --- UYAP bridge (product.md §7) ---

export interface UyapBridgeDevice {
  id: string
  name: string
  created_at: string
  /** Last time the extension reached us at all. */
  last_sync_at: string | null
  /** Last time a sync stored data without error. */
  last_success_at: string | null
  /** What went wrong most recently; empty once a sync has succeeded again. */
  last_error: string
  last_error_at: string | null
  revoked_at: string | null
  /** How many UYAP dosyalar are synced for this account. */
  synced_case_files: number
}

export interface UyapBridgeDeviceCreated extends UyapBridgeDevice {
  token: string
}

export interface CaseHearing {
  id: string
  hearing_date: string
  note: string
  source: string
}

export interface CaseDocumentSync {
  id: string
  uyap_evrak_id: string
  title: string
  fetched_at: string
  /** False when the document was synced without readable text. */
  has_text: boolean
}

export interface CaseFile {
  id: string
  uyap_dosya_no: string
  mahkeme: string
  dosya_turu: string
  taraflar: { rol: string; ad: string }[]
  last_synced_at: string
  hearings: CaseHearing[]
  /** Safahat: the procedural history, newest first. */
  events: { id: string; event_date: string | null; description: string }[]
  synced_documents: CaseDocumentSync[]
}
