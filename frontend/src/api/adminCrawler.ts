import client from './client'

export type CrawlMode = 'full' | 'seed_keywords' | 'date_range'
export type CrawlStatus = 'pending' | 'running' | 'paused' | 'done' | 'cancelled' | 'error'

export interface CrawlJob {
  id: string
  source: number
  source_key: string
  source_name: string
  /** backfill: started by a person, walks back through history and ends. daily: the scheduler's, twice a day. */
  kind: 'backfill' | 'daily'
  mode: CrawlMode
  seed_keywords: string[]
  max_pages: number
  page_size: number
  date_from: string | null
  date_to: string | null
  /** Mevzuat full crawl: the norm types being walked; empty = all. */
  norm_type_codes: string[]
  stop_at_known: boolean
  refresh_existing: boolean
  status: CrawlStatus
  started_at: string | null
  finished_at: string | null
  progress: { units_done: number; units_total: number } | null
  queries_processed: number
  documents_created: number
  documents_updated: number
  documents_skipped: number
  documents_failed: number
  consecutive_failures: number
  current_status_note: string
  error_log: string
  created_at: string
  requested_by_email: string
}

export interface SourceCoverage {
  id: number
  key: string
  name: string
  source_type: string
  crawl_modes: CrawlMode[]
  /** Mevzuat norm types selectable for a full crawl; empty for other sources. */
  norm_type_choices: NormTypeChoice[]
  documents: number
  without_embedding: number
  earliest_decision: string | null
  latest_decision: string | null
  chambers: number
  /** Documents whose own text contradicted the source's listing (the text was used). */
  listing_mismatches: number
  /** Decisions with no date in the listing or the text. */
  without_date: number
  last_document_added: string | null
  last_synced_at: string | null
  last_completed_crawl: string | null
  /** The unfinished backfill, if any: it blocks starting another one. */
  active_job: string | null
  /** The unfinished daily job, if any. */
  daily_job: string | null
  last_daily_run: string | null
  /** The most recent daily job, whatever became of it. */
  latest_daily: { status: CrawlStatus; created_at: string; documents_created: number } | null
  /** The daily update reads this source by date (otherwise from the top of its listing). */
  daily_by_date: boolean
  failed_jobs: number
}

export interface NormTypeChoice {
  code: string
  label: string
}

export interface DailyPlan {
  times: string[]
  lookback_days: number
  known_pages: number
  thorough_day: string
}

export interface Coverage {
  daily: DailyPlan
  total_documents: number
  total_without_embedding: number
  sources: SourceCoverage[]
}

export async function listCrawlJobs() {
  const res = await client.get<{ results: CrawlJob[] } | CrawlJob[]>('/ingestion/crawl-jobs/')
  const data = res.data
  return Array.isArray(data) ? data : data.results
}

export async function getDefaultKeywords() {
  const res = await client.get<{ keywords: string[] }>('/ingestion/crawl-jobs/default_keywords/')
  return res.data.keywords
}

export interface MissedSearch {
  query: string
  count: number
  last_seen: string
}

/** Queries users ran that the index had nothing for, most frequent first. */
export async function getMissedSearches() {
  const res = await client.get<{ searches: MissedSearch[] }>('/ingestion/crawl-jobs/missed_searches/')
  return res.data.searches
}

export async function getCoverage() {
  const res = await client.get<Coverage>('/ingestion/coverage/')
  return res.data
}

export async function startCrawlJob(params: {
  source: number
  mode: CrawlMode
  seed_keywords?: string[]
  max_pages?: number
  page_size: number
  date_from?: string
  date_to?: string
  refresh_existing?: boolean
  /** Mevzuat full crawl: which norm types to walk. Empty/omitted = all. */
  norm_type_codes?: string[]
}) {
  const res = await client.post<CrawlJob>('/ingestion/crawl-jobs/', params)
  return res.data
}

export async function controlCrawlJob(id: string, action: 'pause' | 'resume' | 'cancel') {
  const res = await client.post<CrawlJob>(`/ingestion/crawl-jobs/${id}/${action}/`)
  return res.data
}

/** The source's daily update now, instead of at the next scheduled time. */
export async function runDailyNow(source: number) {
  const res = await client.post<CrawlJob>('/ingestion/crawl-jobs/run_daily/', { source })
  return res.data
}
