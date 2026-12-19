<template>
  <!-- Skip navigation link — WCAG 2.4.1 -->
  <a href="#main-content" class="skip-link">Przejdź do głównej treści</a>

  <!-- Banner: backend offline -->
  <div
    v-if="backendOffline"
    class="backend-banner"
    role="alert"
    aria-live="assertive"
  >
    Serwer analizy nie odpowiada. Zamknij i uruchom aplikację ponownie.
    <button class="backend-banner__retry" @click="checkBackend">Spróbuj ponownie</button>
  </div>

  <div id="app-root">

    <!-- ====================================================
         HEADER GLOBALNY
    ==================================================== -->
    <header class="app-header" role="banner">
      <div class="app-header__inner">

        <!-- Logo / link do strony głównej -->
        <router-link
          to="/"
          class="app-header__logo"
          :aria-current="route.name === 'home' ? 'page' : undefined"
          aria-label="WCAG 2.1 AA Analyzer — strona główna"
        >
          <!-- Ikona SVG -->
          <svg
            class="app-header__logo-icon"
            aria-hidden="true"
            focusable="false"
            width="28"
            height="28"
            viewBox="0 0 32 32"
            fill="none"
          >
            <rect width="32" height="32" rx="8" fill="var(--color-primary)"/>
            <circle cx="16" cy="16" r="7" stroke="var(--color-text-inverse)" stroke-width="2.5" fill="none"/>
            <path d="M16 10v6M16 18v2" stroke="var(--color-text-inverse)" stroke-width="2" stroke-linecap="round"/>
          </svg>
          <span class="app-header__logo-text">WCAG Analyzer</span>
        </router-link>

        <!-- Nawigacja główna -->
        <nav class="app-nav" aria-label="Nawigacja główna">
          <ul class="app-nav__list" role="list">
            <li>
              <router-link
                to="/"
                class="app-nav__link"
                :class="{ 'app-nav__link--active': route.name === 'home' }"
                :aria-current="route.name === 'home' ? 'page' : undefined"
              >
                Audyt
              </router-link>
            </li>
            <li>
              <router-link
                to="/analysis"
                class="app-nav__link"
                :class="{ 'app-nav__link--active': route.name === 'analysis' }"
                :aria-current="route.name === 'analysis' ? 'page' : undefined"
              >
                Raport
              </router-link>
            </li>
          </ul>
        </nav>

        <button
          type="button"
          class="theme-toggle"
          :aria-pressed="ui.darkMode ? 'true' : 'false'"
          :title="ui.darkMode ? 'Jasny motyw' : 'Ciemny motyw'"
          @click="ui.toggleDarkMode"
        >
          <span class="sr-only">Ciemny motyw</span>
          <!-- księżyc w jasnym motywie, słońce w ciemnym -->
          <svg v-if="!ui.darkMode" aria-hidden="true" focusable="false" width="18" height="18" viewBox="0 0 24 24" fill="none">
            <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>
          </svg>
          <svg v-else aria-hidden="true" focusable="false" width="18" height="18" viewBox="0 0 24 24" fill="none">
            <circle cx="12" cy="12" r="4" stroke="currentColor" stroke-width="2"/>
            <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
          </svg>
        </button>

      </div>
    </header>

    <!-- ====================================================
         GŁÓWNA TREŚĆ — router-view
    ==================================================== -->
    <main id="main-content" tabindex="-1">
      <router-view v-slot="{ Component, route: currentRoute }">
        <Transition name="page-fade" mode="out-in">
          <component
            :is="Component"
            :key="currentRoute.name"
          />
        </Transition>
      </router-view>
    </main>

    <footer class="app-footer">
      <UpdateCheck />
    </footer>

  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAnalysisStore } from '@/stores/analysisStore'
import { useUiStore } from '@/stores/uiStore'
import { getApiToken } from '@/services/api'
import UpdateCheck from '@/components/ui/UpdateCheck.vue'

/** Reaktywny obiekt bieżącej trasy — używany do aria-current i klas aktywnych */
const route = useRoute()
const analysisStore = useAnalysisStore()
const ui = useUiStore()

/** Czy backend jest niedostępny */
const backendOffline = ref(false)

const checkBackend = async () => {
  try {
    const res = await fetch('/api/health', {
      headers: { 'X-App-Token': await getApiToken() },
      signal: AbortSignal.timeout(3000)
    })
    backendOffline.value = !res.ok
    if (res.ok) {
      console.log('[App] Backend: OK')
      analysisStore.loadPreloaded()  // fire-and-forget
    }
  } catch {
    backendOffline.value = true
    console.warn('[App] Backend niedostępny — upewnij się że start.bat jest uruchomiony')
  }
}

onMounted(() => {
  checkBackend()
  if (window.pywebview?.api) ui.loadSavedTheme()
  else window.addEventListener('pywebviewready', ui.loadSavedTheme, { once: true })
})
</script>

<style scoped>
/* ============================================================
   APP ROOT — flex layout na całą wysokość okna
============================================================ */

#app-root {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
}

main {
  flex: 1;
}

/* Ukrywamy outline na focusie programowym (skip-link target) */
main:focus { outline: none; }

/* ============================================================
   SKIP LINK — WCAG 2.4.1
   Widoczny tylko podczas focusu
============================================================ */

.skip-link {
  position: absolute;
  top: -100%;
  left: var(--spacing-md);
  z-index: var(--z-toast);

  display: inline-block;
  padding: var(--spacing-sm) var(--spacing-lg);

  background-color: var(--color-background);
  color: var(--color-primary);
  border: 2px solid var(--color-primary);
  border-radius: var(--radius-md);
  font-weight: var(--font-weight-semibold);
  font-size: var(--font-size-sm);
  text-decoration: none;

  transition: top var(--transition-fast);
}

.skip-link:focus {
  top: var(--spacing-sm);
}

/* ============================================================
   HEADER — neutralne tło, działa w obu motywach
============================================================ */

.app-footer {
  max-width: var(--layout-max-width);
  margin: 0 auto;
  padding: var(--spacing-xl) var(--spacing-lg);
  border-top: 1px solid var(--color-border-light);
}

.app-header {
  position: sticky;
  top: 0;
  z-index: var(--z-sticky);
  background-color: var(--color-background);
  border-bottom: 1px solid var(--color-border-light);
}

.app-header__inner {
  max-width: var(--layout-max-width);
  margin: 0 auto;
  padding: 0 var(--spacing-lg);
  height: 56px;
  display: flex;
  align-items: center;
  gap: var(--spacing-xl);
}

.app-header__logo {
  display: flex;
  align-items: center;
  gap: var(--spacing-sm);
  flex-shrink: 0;
  color: var(--color-text-primary);
  text-decoration: none;
}
.app-header__logo:visited,
.app-header__logo:hover { color: var(--color-text-primary); }

.app-header__logo:focus-visible {
  outline: var(--focus-outline);
  outline-offset: 4px;
  border-radius: var(--radius-sm);
}

.app-header__logo-icon { flex-shrink: 0; }

.app-header__logo-text {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  white-space: nowrap;
}

.app-nav { flex: 1; }

.app-nav__list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  gap: var(--spacing-xs);
}

.app-nav__link,
.app-nav__link:visited {
  display: inline-flex;
  align-items: center;
  padding: var(--spacing-xs) var(--spacing-md);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  text-decoration: none;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  transition: background-color var(--transition-fast), color var(--transition-fast);
}

.app-nav__link:hover {
  color: var(--color-text-primary);
  background-color: var(--color-background-alt);
}

/* aktywny: kolor + tło, nie tylko kolor (WCAG 1.4.1) */
.app-nav__link--active,
.app-nav__link--active:visited {
  color: var(--color-primary);
  background-color: var(--color-primary-light);
  font-weight: var(--font-weight-semibold);
}

.app-nav__link:focus-visible {
  outline: var(--focus-outline);
  outline-offset: 2px;
}

/* Przełącznik motywu */
.theme-toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  flex-shrink: 0;
  padding: 0;
  border: 1px solid var(--color-border-light);
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--color-text-secondary);
  cursor: pointer;
  transition: background-color var(--transition-fast), color var(--transition-fast);
}

.theme-toggle:hover {
  color: var(--color-text-primary);
  background-color: var(--color-background-alt);
}

.theme-toggle:focus-visible {
  outline: var(--focus-outline);
  outline-offset: 2px;
}

/* ============================================================
   ANIMACJA ZMIANY STRONY
   prefers-reduced-motion: brak animacji
============================================================ */

.page-fade-enter-active,
.page-fade-leave-active {
  transition: opacity var(--transition-fast);
}

.page-fade-enter-from,
.page-fade-leave-to {
  opacity: 0;
}

@media (prefers-reduced-motion: reduce) {
  .page-fade-enter-active,
  .page-fade-leave-active {
    transition: none;
  }
}

/* ============================================================
   RESPONSYWNOŚĆ
============================================================ */

/* Mobile */
@media (max-width: 639px) {
  .app-header__inner {
    padding: 0 var(--spacing-md);
    gap: var(--spacing-md);
  }

  .app-nav__link {
    padding: var(--spacing-xs) var(--spacing-sm);
    font-size: var(--font-size-xs);
  }
}

/* ============================================================
   BACKEND OFFLINE BANNER
============================================================ */

.backend-banner {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: var(--spacing-md);
  padding: var(--spacing-sm) var(--spacing-lg);
  background-color: var(--color-warning);
  color: var(--color-text-inverse);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  flex-wrap: wrap;
}

.backend-banner code {
  background: rgba(0,0,0,0.2);
  padding: 1px 6px;
  border-radius: var(--radius-sm);
  font-family: var(--font-family-mono);
}

.backend-banner__retry {
  padding: 2px 10px;
  background: rgba(255,255,255,0.25);
  border: 1px solid rgba(255,255,255,0.5);
  border-radius: var(--radius-sm);
  color: inherit;
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  cursor: pointer;
}

.backend-banner__retry:hover { background: rgba(255,255,255,0.4); }
.backend-banner__retry:focus-visible { outline: 2px solid currentColor; outline-offset: 2px; }
</style>
