import client from './client'

export interface CrawlJob {
  id: string
  source: number
  source_key: string
  source_name: string
  mode: 'full' | 'seed_keywords'
  seed_keywords: string[]
  max_pages: number
  page_size: number
  status: 'pending' | 'running' | 'done' | 'error'
  started_at: string | null
  finished_at: string | null
  queries_processed: number
  documents_created: number
  documents_updated: number
  current_status_note: string
  error_log: string
  created_at: string
  requested_by_email: string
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

export async function startCrawlJob(params: {
  source: number
  seed_keywords?: string[]
  max_pages: number
  page_size: number
}) {
  const res = await client.post<CrawlJob>('/ingestion/crawl-jobs/', params)
  return res.data
}
