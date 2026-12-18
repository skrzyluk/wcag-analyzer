<template>
  <!--
    HomeView.vue — ekran roboczy: audyt folderu MHTML + analiza pojedynczych plików.
    WCAG 2.1 AA: 1.3.1 (tabela z nagłówkami, sekcje z aria-labelledby), 2.4.6 (opisowe
    nagłówki), 4.1.3 (komunikaty stanu w role=status / role=alert), 1.4.1 (status
    w tekście, nie tylko kolorem).
  -->
  <div class="home-view">

    <header class="page-header">
      <h1 class="page-header__title">Audyt dostępności WCAG 2.1 AA</h1>
      <p class="page-header__lead">
        Analiza stron zapisanych jako MHTML. Pliki są przetwarzane lokalnie i nie opuszczają komputera.
      </p>
    </header>

    <!-- ================= AUDYT FOLDERU ================= -->
    <section v-if="isDesktop" class="panel" aria-labelledby="audit-title">
      <div class="panel__head">
        <div>
          <h2 id="audit-title" class="panel__title">Audyt folderu</h2>
          <p class="panel__desc">
            Wszystkie pliki .mhtml i .mht z wybranego folderu i podfolderów. Wynik — jeden plik XLSX
            i jeden DOCX — trafi na Pulpit do folderu „Wynik audytu [data]”.
          </p>
        </div>
        <Button size="lg" :loading="isAuditRunning" @click="handleChooseFolder">
          Wybierz folder…
        </Button>
      </div>

      <div v-if="auditOutputDir" class="notice notice--success" role="status">
        <div class="notice__body">
          <strong>Audyt zakończony.</strong>
          Wyniki zapisano w: <span class="notice__path">{{ auditOutputDir }}</span>
        </div>
        <Button variant="secondary" size="sm" @click="openOutputDir">Otwórz folder</Button>
      </div>
      <div v-if="auditError" class="notice notice--error" role="alert">
        <div class="notice__body">
          <strong>Nie udało się zapisać wyniku audytu.</strong> {{ auditError }}
        </div>
      </div>
      <div v-if="folderError" class="notice notice--error" role="alert">
        <div class="notice__body">{{ folderError }}</div>
      </div>

      <template v-if="entries.length">
        <div class="progress" role="status" aria-live="polite">
          <div class="progress__text">
            <span v-if="isAuditRunning && doneCount < entries.length">
              Analiza plików: {{ doneCount }} z {{ entries.length }}
            </span>
            <span v-else-if="isAuditRunning">Zapisywanie raportu zbiorczego…</span>
            <span v-else>Przeanalizowano {{ doneCount }} z {{ entries.length }} plików</span>
          </div>
          <progress class="progress__bar" :value="doneCount" :max="entries.length" aria-hidden="true" />
        </div>

        <dl class="stats" aria-label="Podsumowanie audytu">
          <div class="stats__item">
            <dt>Pliki</dt>
            <dd>{{ completed.length }}<span v-if="failedCount" class="stats__note"> (+{{ failedCount }} z błędem)</span></dd>
          </div>
          <div class="stats__item">
            <dt>Średnia zgodność</dt>
            <dd>{{ averageCompliance }}</dd>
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
            <caption class="sr-only">Wyniki analizy plików z wybranego folderu</caption>
            <thead>
              <tr>
                <th scope="col">Plik</th>
                <th scope="col" class="num">Zgodność</th>
                <th scope="col" class="num">Krytyczne</th>
                <th scope="col" class="num">Poważne</th>
                <th scope="col" class="num">Drobne</th>
                <th scope="col">Status</th>
                <th scope="col"><span class="sr-only">Akcje</span></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="entry in entries" :key="entry.analysis_id">
                <th scope="row" class="results__file" :title="entry.filename">{{ entry.filename }}</th>
                <template v-if="entry.status === 'completed' && entry.summary">
                  <td class="num">{{ entry.summary.compliance_percentage }}%</td>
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

    <!-- ================= POJEDYNCZE PLIKI ================= -->
    <section class="panel" aria-labelledby="single-title">
      <h2 id="single-title" class="panel__title">Analiza pojedynczych plików</h2>
      <p class="panel__desc">
        Do 40 plików naraz. Raport otworzy się w aplikacji; eksport do PDF, HTML lub JSON z widoku raportu.
      </p>

      <div class="uploader-wrapper">
        <FileUploader
          title="Pliki MHTML do analizy"
          :multiple="true"
          :max-files="40"
          :simulate-progress="false"
          @files-selected="handleFilesSelected"
          @file-selected="handleFileSelected"
          @upload-start="handleUploadStart"
          @file-cleared="handleFileCleared"
        />
      </div>

      <p v-if="uploadStatus" class="upload-status" role="status" aria-live="polite">{{ uploadStatus }}</p>
      <div v-if="uploadError" class="notice notice--error" role="alert">
        <div class="notice__body">{{ uploadError }}</div>
      </div>
    </section>

    <p class="hint">
      <strong>Jak zapisać stronę jako MHTML:</strong>
      w Chrome lub Edge naciśnij Ctrl+S i wybierz typ „Strona internetowa, jeden plik”.
    </p>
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

const averageCompliance = computed(() => {
  if (!completed.value.length) return '—'
  const sum = completed.value.reduce((acc, e) => acc + (e.summary.compliance_percentage || 0), 0)
  return `${Math.round(sum / completed.value.length)}%`
})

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

const openOutputDir = () => window.pywebview.api.open_folder(auditOutputDir.value)

const goToReport = (analysisId) => {
  const report = analysisStore.analyses.find(a => a.analysis_id === analysisId)
  if (report) analysisStore.setCurrentAnalysis(report)
}

/* ---------------- Pojedyncze pliki ---------------- */

const uploadStatus = ref(null)
const uploadError  = ref(null)

const formatMB = (bytes) => (bytes / 1024 / 1024).toFixed(2)

const handleFilesSelected = ({ files, count, totalSize }) => {
  uploadError.value  = null
  uploadStatus.value = count === 1
    ? `Wybrano: „${files[0].name}” (${formatMB(totalSize)} MB)`
    : `Wybrano plików: ${count} (łącznie ${formatMB(totalSize)} MB)`
}

const handleFileSelected = ({ name, size }) => {
  uploadError.value  = null
  uploadStatus.value = `Wybrano: „${name}” (${formatMB(size)} MB)`
}

const handleUploadStart = async (files) => {
  uploadError.value = null
  const fileArray = Array.isArray(files) ? files : [files]
  await router.push('/analysis')
  if (fileArray.length === 1) {
    analysisStore.uploadAndAnalyze(fileArray[0])
  } else {
    analysisStore.uploadAndAnalyzeBatch(fileArray)
  }
}

const handleFileCleared = () => {
  uploadStatus.value = null
  uploadError.value  = null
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

.page-header__title {
  margin: 0;
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.page-header__lead {
  margin: var(--spacing-xs) 0 0;
  color: var(--color-text-secondary);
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
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--spacing-lg);
}

.panel__title {
  margin: 0;
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.panel__desc {
  margin: var(--spacing-xs) 0 0;
  max-width: 70ch;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  line-height: var(--line-height-normal);
}

.panel__head .panel__desc { margin-bottom: 0; }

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

.upload-status {
  margin: 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.hint {
  margin: 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

@media (max-width: 720px) {
  .panel__head { flex-direction: column; }
  .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .stats__item:nth-child(3) { border-left: none; }
  .stats__item:nth-child(n + 3) { border-top: 1px solid var(--color-border-light); }
}
</style>
