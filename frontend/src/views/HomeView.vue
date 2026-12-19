<template>
  <div class="home-view">

    <h1 class="sr-only">Audyt WCAG 2.1 AA</h1>

    <section v-if="isDesktop" class="panel" aria-labelledby="audit-title">
      <div class="panel__head">
        <h2 id="audit-title" class="panel__title">Audyt folderu lub adresów</h2>
        <Button :loading="isAuditRunning" @click="handleChooseFolder">
          Wybierz folder…
        </Button>
      </div>

      <form class="url-form" @submit.prevent="handleAuditUrls">
        <label for="audit-urls">{{ crawlSite ? 'Adres startowy serwisu' : 'Adresy stron (jeden w wierszu, najwyżej 100)' }}</label>
        <textarea
          id="audit-urls"
          v-model="urlText"
          rows="3"
          placeholder="https://www.przyklad.pl/"
          spellcheck="false"
          aria-describedby="audit-urls-help"
        />
        <p id="audit-urls-help" class="url-form__help">
          Strony otwiera Microsoft Edge w trybie bez okna; adresy lokalne i sieci prywatnej są blokowane.
        </p>
        <label class="check">
          <input v-model="crawlSite" type="checkbox" />
          Cały serwis od tego adresu (mapa strony i linki; do 100 stron, głębokość 3, 1 strona na sekundę)
        </label>
        <label v-if="crawlSite" class="check">
          <input v-model="ownerConsent" type="checkbox" />
          Mam zgodę właściciela serwisu — pomiń ograniczenia robots.txt (zostanie odnotowane w raporcie)
        </label>
        <div class="url-form__actions">
          <Button type="submit" variant="secondary" :loading="isAuditRunning" :disabled="!urlText.trim()">
            {{ crawlSite ? 'Zbadaj serwis' : 'Zbadaj adresy' }}
          </Button>
          <Button v-if="isAuditRunning" variant="danger" :disabled="cancelling" @click="handleCancel">
            Przerwij i zapisz
          </Button>
        </div>
      </form>

      <div v-if="auditOutputDir" class="notice notice--success" role="status">
        <div class="notice__body">
          Zapisano w <span class="notice__path">{{ auditOutputDir }}</span>
        </div>
        <Button variant="secondary" size="sm" @click="openOutputDir">Otwórz folder</Button>
      </div>
      <div v-if="auditError" class="notice notice--error" role="alert">
        <div class="notice__body">
          Nie udało się zapisać wyniku: {{ auditError }}
        </div>
      </div>
      <div v-if="folderError" class="notice notice--error" role="alert">
        <div class="notice__body">{{ folderError }}</div>
      </div>

      <template v-if="entries.length">
        <p class="sr-only" role="status" aria-live="polite">{{ announcement }}</p>
        <div class="progress">
          <div class="progress__text">
            <span v-if="isAuditRunning && doneCount < entries.length">
              Analiza stron: {{ doneCount }} z {{ entries.length }}
            </span>
            <span v-else-if="isAuditRunning">Zapisywanie raportu zbiorczego…</span>
            <span v-else>Przeanalizowano {{ doneCount }} z {{ entries.length }} stron</span>
          </div>
          <progress class="progress__bar" :value="doneCount" :max="entries.length" aria-hidden="true" />
        </div>

        <dl class="stats" aria-label="Podsumowanie audytu">
          <div class="stats__item">
            <dt>Strony</dt>
            <dd>{{ completed.length }}<span v-if="failedCount" class="stats__note"> (+{{ failedCount }} z błędem)</span></dd>
          </div>
          <div class="stats__item">
            <dt>Błędy krytyczne</dt>
            <dd :class="{ 'stats__value--bad': totals.critical > 0 }">{{ totals.critical }}</dd>
          </div>
          <div class="stats__item">
            <dt>Błędy poważne</dt>
            <dd :class="{ 'stats__value--warn': totals.major > 0 }">{{ totals.major }}</dd>
          </div>
        </dl>

        <div class="table-wrap">
          <table class="results">
            <caption class="sr-only">Wyniki analizy stron z bieżącego audytu</caption>
            <thead>
              <tr>
                <th scope="col">Plik lub adres</th>
                <th scope="col" class="num">Kryteria z naruszeniami</th>
                <th scope="col" class="num">Krytyczne</th>
                <th scope="col" class="num">Poważne</th>
                <th scope="col" class="num">Drobne</th>
                <th scope="col">Status</th>
                <th scope="col"><span class="sr-only">Akcje</span></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="entry in entries" :key="entry.analysis_id">
                <th scope="row" class="results__file" :title="entry.engine ? `${entry.filename}\nSilnik: ${entry.engine}` : entry.filename">{{ entry.filename }}</th>
                <template v-if="entry.status === 'completed' && entry.summary">
                  <td class="num">{{ entry.summary.failed_criteria }} z {{ entry.summary.total_criteria }}</td>
                  <td class="num" :class="{ 'cell--bad': entry.summary.critical_errors }">{{ entry.summary.critical_errors }}</td>
                  <td class="num" :class="{ 'cell--warn': entry.summary.major_errors }">{{ entry.summary.major_errors }}</td>
                  <td class="num">{{ entry.summary.minor_errors }}</td>
                  <td><span class="status status--ok">Gotowe</span></td>
                  <td class="results__action">
                    <router-link
                      :to="{ name: 'analysis' }"
                      class="results__link"
                      @click="goToReport(entry.analysis_id)"
                    >
                      Raport<span class="sr-only">: {{ entry.filename }}</span>
                    </router-link>
                  </td>
                </template>
                <template v-else>
                  <td class="num" colspan="4" aria-hidden="true">—</td>
                  <td>
                    <span v-if="entry.status === 'error'" class="status status--error" :title="entry.error_detail">
                      Błąd{{ entry.error_detail ? `: ${entry.error_detail}` : '' }}
                    </span>
                    <span v-else class="status status--pending">W toku…</span>
                  </td>
                  <td />
                </template>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
    </section>

    <section class="panel" aria-labelledby="single-title">
      <h2 id="single-title" class="panel__title">Pojedyncze pliki</h2>
      <div class="uploader-wrapper">
        <FileUploader
          title="Pliki MHTML do analizy"
          :multiple="true"
          :max-files="40"
          :simulate-progress="false"
          @upload-start="handleUploadStart"
        />
      </div>
    </section>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAnalysisStore } from '@/stores/analysisStore'
import FileUploader from '@/components/forms/FileUploader.vue'
import Button from '@/components/ui/Button.vue'

const router        = useRouter()
const analysisStore = useAnalysisStore()

/* ---------------- Audyt folderu ---------------- */

const entries        = computed(() => analysisStore.preloadedAnalyses)
const isAuditRunning = computed(() => analysisStore.isPollingPreloaded)
const auditOutputDir = computed(() => analysisStore.auditOutputDir)
const auditError     = computed(() => analysisStore.auditError)
const folderError    = ref(null)

const completed   = computed(() => entries.value.filter(e => e.status === 'completed' && e.summary))
const doneCount   = computed(() => entries.value.filter(e => e.status !== 'pending').length)
const failedCount = computed(() => entries.value.filter(e => e.status === 'error').length)

const totals = computed(() => completed.value.reduce(
  (acc, e) => ({
    critical: acc.critical + (e.summary.critical_errors || 0),
    major:    acc.major + (e.summary.major_errors || 0),
  }),
  { critical: 0, major: 0 }
))


/* Okno desktopowe (pywebview) — API wstrzykiwane asynchronicznie */
const isDesktop = ref(!!window.pywebview)
const onPywebviewReady = () => { isDesktop.value = true }
onMounted(() => window.addEventListener('pywebviewready', onPywebviewReady))
onUnmounted(() => window.removeEventListener('pywebviewready', onPywebviewReady))

const handleChooseFolder = async () => {
  folderError.value = null
  const path = await window.pywebview.api.choose_folder()
  if (!path) return  // użytkownik anulował
  try {
    await analysisStore.auditFolder(path)
  } catch (err) {
    folderError.value = err.message
  }
}

const urlText      = ref('')
const crawlSite    = ref(false)
const ownerConsent = ref(false)
const cancelling   = ref(false)

const handleAuditUrls = async () => {
  folderError.value = null
  const urls = urlText.value.split(/\s+/).filter(Boolean)
  try {
    if (crawlSite.value) await analysisStore.auditSite(urls[0], ownerConsent.value)
    else await analysisStore.auditUrls(urls)
  } catch (err) {
    folderError.value = err.message
  }
}

const handleCancel = async () => {
  cancelling.value = true
  try {
    await analysisStore.cancelAudit()
  } catch (err) {
    folderError.value = err.message
  } finally {
    cancelling.value = false
  }
}

/* Czytnik ekranu: komunikat co 10 stron i na końcu, nie przy każdej stronie */
const announcement = computed(() => {
  if (!entries.value.length) return ''
  if (!isAuditRunning.value) return `Audyt zakończony: przeanalizowano ${doneCount.value} z ${entries.value.length} stron.`
  const tens = Math.floor(doneCount.value / 10) * 10
  return tens ? `Przeanalizowano ${tens} stron.` : 'Audyt trwa.'
})

const openOutputDir = () => window.pywebview.api.open_folder(auditOutputDir.value)

const goToReport = (analysisId) => {
  const report = analysisStore.analyses.find(a => a.analysis_id === analysisId)
  if (report) analysisStore.setCurrentAnalysis(report)
}

/* ---------------- Pojedyncze pliki ---------------- */

const handleUploadStart = async (files) => {
  const fileArray = Array.isArray(files) ? files : [files]
  await router.push('/analysis')
  if (fileArray.length === 1) {
    analysisStore.uploadAndAnalyze(fileArray[0])
  } else {
    analysisStore.uploadAndAnalyzeBatch(fileArray)
  }
}
</script>

<style scoped>
.home-view {
  max-width: 1100px;
  margin: 0 auto;
  padding: var(--spacing-xl) var(--spacing-lg) var(--spacing-2xl);
  display: flex;
  flex-direction: column;
  gap: var(--spacing-lg);
}

/* ---------- Panel ---------- */
.panel {
  background: var(--color-background);
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
  padding: var(--spacing-lg);
  display: flex;
  flex-direction: column;
  gap: var(--spacing-md);
}

.panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--spacing-lg);
}

.url-form {
  display: grid;
  gap: var(--spacing-xs);
  justify-items: start;
  margin-top: var(--spacing-md);
}

.url-form textarea { font-family: var(--font-family-mono); }

.url-form .check {
  display: flex;
  gap: var(--spacing-xs);
  align-items: center;
  margin: 0;
  font-weight: normal;
}

.url-form__actions {
  display: flex;
  gap: var(--spacing-sm);
}

.url-form__help {
  margin: 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.panel__title {
  margin: 0;
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

/* ---------- Komunikaty ---------- */
.notice {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--spacing-md);
  padding: var(--spacing-sm) var(--spacing-md);
  border: 1px solid;
  border-left-width: 4px;
  border-radius: var(--radius-sm);
  font-size: var(--font-size-sm);
}

.notice--success { background: var(--color-success-light); border-color: var(--color-success); color: var(--color-text-primary); }
.notice--error   { background: var(--color-error-light);   border-color: var(--color-error);   color: var(--color-text-primary); }

.notice__path {
  font-family: var(--font-family-mono);
  word-break: break-all;
}

/* ---------- Postęp ---------- */
.progress {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-xs);
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.progress__bar {
  width: 100%;
  height: 6px;
  appearance: none;
  border: none;
  border-radius: var(--radius-full);
  background: var(--color-background-alt);
  overflow: hidden;
}
.progress__bar::-webkit-progress-bar   { background: var(--color-background-alt); }
.progress__bar::-webkit-progress-value { background: var(--color-primary); transition: width var(--transition-normal); }

/* ---------- Statystyki ---------- */
.stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin: 0;
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
}

.stats__item {
  padding: var(--spacing-sm) var(--spacing-md);
}
.stats__item + .stats__item { border-left: 1px solid var(--color-border-light); }

.stats dt {
  font-size: var(--font-size-xs);
  color: var(--color-text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.stats dd {
  margin: var(--spacing-xs) 0 0;
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  font-variant-numeric: tabular-nums;
}

.stats__note { font-size: var(--font-size-sm); font-weight: var(--font-weight-normal); color: var(--color-text-secondary); }
.stats__value--bad  { color: var(--color-error) !important; }
.stats__value--warn { color: var(--color-warning) !important; }

/* ---------- Tabela wyników ---------- */
.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
}

.results {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--font-size-sm);
}

.results th,
.results td {
  padding: var(--spacing-sm) var(--spacing-md);
  text-align: left;
  border-bottom: 1px solid var(--color-border-light);
  white-space: nowrap;
}

.results thead th {
  position: sticky;
  top: 0;
  background: var(--color-background-alt);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.results tbody tr:last-child th,
.results tbody tr:last-child td { border-bottom: none; }
.results tbody tr:hover { background: var(--color-background-alt); }

.results .num {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.results__file {
  background: transparent; /* globalny styl th koloruje nagłówki wierszy */
  max-width: 420px;
  overflow: hidden;
  text-overflow: ellipsis;
  font-weight: var(--font-weight-normal);
  color: var(--color-text-primary);
}

.cell--bad  { color: var(--color-error);   font-weight: var(--font-weight-semibold); }
.cell--warn { color: var(--color-warning); font-weight: var(--font-weight-semibold); }

.status { font-size: var(--font-size-xs); font-weight: var(--font-weight-medium); }
.status--ok      { color: var(--color-success); }
.status--pending { color: var(--color-text-secondary); }
.status--error   { color: var(--color-error); white-space: normal; }

.results__action { text-align: right; }

.results__link {
  color: var(--color-primary);
  font-weight: var(--font-weight-medium);
  text-decoration: none;
}
.results__link:hover { text-decoration: underline; }
.results__link:focus-visible {
  outline: var(--focus-outline);
  outline-offset: var(--focus-outline-offset);
  border-radius: var(--radius-sm);
}

/* ---------- Pojedyncze pliki ---------- */
.uploader-wrapper { max-width: 640px; }
/* legenda dubluje nagłówek panelu — zostaje tylko dla czytników ekranu */
.uploader-wrapper :deep(.uploader-legend) {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}

@media (max-width: 720px) {
  .panel__head { flex-direction: column; }
  .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .stats__item:nth-child(3) { border-left: none; }
  .stats__item:nth-child(n + 3) { border-top: 1px solid var(--color-border-light); }
}
</style>
