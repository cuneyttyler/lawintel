import { ref } from 'vue'

import { streamSearch, type SearchOutcome, type SearchParams, type SearchStage } from '@/api/documents'

const EMPTY: SearchOutcome = {
  results: [], count: 0, page: 1, numPages: 1,
  fallback: false, liveSearch: false, liveAdded: 0, semantic: false, moreAvailable: false,
}

// Preserves the last search and its results per screen (`decision` / `legislation`)
// so navigating back from a document detail page restores them without re-querying.
const lastSearchCache = new Map<string, { params: SearchParams; outcome: SearchOutcome }>()

/** Search state shared by Karar Arama and Mevzuat Arama. `buildParams`
 * returns the view's current query and filters; this adds the page and the
 * "also search live" option and runs the request. */
export function useDocumentSearch(
  buildParams: () => SearchParams,
  cacheKey?: string,
) {
  const cached = cacheKey ? lastSearchCache.get(cacheKey) : undefined
  const outcome = ref<SearchOutcome>(cached ? { ...cached.outcome } : { ...EMPTY })
  const loading = ref(false)
  const searched = ref(!!cached)
  const stage = ref<SearchStage | null>(null)
  const error = ref('')
  // The free allowance of searches is used up: the page offers a subscription.
  const limitReached = ref(false)
  // Requests can overlap (a filter changed while one is in flight); only
  // the latest one may write its results.
  let latest = 0

  async function run(options: { page?: number; live?: boolean } = {}) {
    const ticket = ++latest
    const params = buildParams()
    loading.value = true
    searched.value = true
    stage.value = null
    error.value = ''
    limitReached.value = false
    await streamSearch(
      { ...params, page: options.page ?? 1, live: options.live ?? false },
      {
        onProgress(s) {
          if (ticket === latest) stage.value = s
        },
        onResults(o) {
          if (ticket === latest) {
            outcome.value = o
            if (cacheKey) lastSearchCache.set(cacheKey, { params, outcome: o })
          }
        },
        onError(message, info) {
          if (ticket === latest) {
            error.value = message
            limitReached.value = !!info?.subscribe
            outcome.value = { ...EMPTY }
          }
        },
      },
    )
    if (ticket === latest) {
      loading.value = false
      stage.value = null
    }
  }

  return {
    outcome, loading, searched, stage, error, limitReached,
    cachedParams: cached?.params,
    /** A new search: first page, local index first. */
    search: () => run(),
    goToPage: (page: number) => run({ page, live: outcome.value.liveSearch }),
    /** The same query again, this time also asking the government sites. */
    searchLive: () => run({ live: true }),
  }
}
