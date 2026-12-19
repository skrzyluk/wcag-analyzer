<template>
  <section class="update-check" aria-labelledby="update-heading">
    <h2 id="update-heading" class="sr-only">Aktualizacje</h2>
    <Button variant="ghost" size="sm" :loading="checking" @click="check">Sprawdź aktualizacje</Button>
    <p class="update-check__note">
      Sprawdzenie łączy się z serwerem GitHub (api.github.com), który zobaczy Twój adres IP.
      Nie są wysyłane żadne dane o audytach ani plikach. Aplikacja nie sprawdza aktualizacji sama.
    </p>
    <p role="status" class="update-check__result">
      {{ message }}
      <a v-if="releaseUrl" :href="releaseUrl" target="_blank" rel="noopener noreferrer">{{ releaseUrl }}</a>
    </p>
  </section>
</template>

<script setup>
import { ref } from "vue"
import Button from "@/components/ui/Button.vue"
import { analysisService } from "@/services/api"

// Jedyne połączenie z internetem w aplikacji — tylko po kliknięciu (G3, nota prywatności powyżej)
const LATEST = "https://api.github.com/repos/skrzyluk/wcag-analyzer/releases/latest"

const checking   = ref(false)
const message    = ref("")
const releaseUrl = ref("")

const parse = (v) => String(v).replace(/^v/, "").split(".").map((n) => parseInt(n, 10) || 0)
const newer = (a, b) => {
  const [x, y] = [parse(a), parse(b)]
  for (let i = 0; i < 3; i++) if ((x[i] ?? 0) !== (y[i] ?? 0)) return (x[i] ?? 0) > (y[i] ?? 0)
  return false
}

const check = async () => {
  checking.value = true
  releaseUrl.value = ""
  try {
    const { version } = await analysisService.healthCheck()
    const res = await fetch(LATEST, {
      headers: { Accept: "application/vnd.github+json" },
      signal: AbortSignal.timeout(10000),
    })
    if (res.status === 404) {
      message.value = "Nie ma jeszcze opublikowanych wydań."
      return
    }
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const latest = await res.json()
    if (newer(latest.tag_name, version)) {
      message.value = `Dostępna jest nowa wersja ${latest.tag_name} (masz ${version}). Pobierz ją ze strony:`
      releaseUrl.value = latest.html_url
    } else {
      message.value = `Masz najnowszą wersję (${version}).`
    }
  } catch {
    message.value = "Nie udało się sprawdzić aktualizacji — brak połączenia z GitHubem."
  } finally {
    checking.value = false
  }
}
</script>

<style scoped>
.update-check {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--spacing-xs) var(--spacing-md);
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.update-check__note,
.update-check__result {
  margin: 0;
}

.update-check__result:empty {
  display: none;
}
</style>
