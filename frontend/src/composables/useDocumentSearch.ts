import { ref } from 'vue'

import { streamSearch, type SearchOutcome, type SearchParams, type SearchStage } from '@/api/documents'

const EMPTY: SearchOutcome = {
  results: [], count: 0, page: 1, numPages: 1,
  fallback: false, liveSearch: false, liveAdded: 0, semantic: false, moreAvailable: false,
}

/** Search state shared by Karar Arama and Mevzuat Arama. `buildParams`
 * returns the view's current query and filters; this adds the page and the
 * "also search live" option and runs the request. */
export function useDocumentSearch(buildParams: () => SearchParams) {
  const outcome = ref<SearchOutcome>({ ...EMPTY })
  const loading = ref(false)
  const searched = ref(false)
  const stage = ref<SearchStage | null>(null)
  const error = ref('')
  // Requests can overlap (a filter changed while one is in flight); only
  // the latest one may write its results.
  let latest = 0

  async function run(options: { page?: number; live?: boolean } = {}) {
    const ticket = ++latest
    loading.value = true
    searched.value = true
    stage.value = null
    error.value = ''
    await streamSearch(
      { ...buildParams(), page: options.page ?? 1, live: options.live ?? false },
      {
        onProgress(s) {
          if (ticket === latest) stage.value = s
        },
        onResults(o) {
          if (ticket === latest) outcome.value = o
        },
        onError(message) {
          if (ticket === latest) {
            error.value = message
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
    outcome, loading, searched, stage, error,
    /** A new search: first page, local index first. */
    search: () => run(),
    goToPage: (page: number) => run({ page, live: outcome.value.liveSearch }),
    /** The same query again, this time also asking the government sites. */
    searchLive: () => run({ live: true }),
  }
}
