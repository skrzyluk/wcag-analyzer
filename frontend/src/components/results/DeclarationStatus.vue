<template>
  <section class="declaration" aria-labelledby="declaration-heading">
    <h3 id="declaration-heading" class="section-subheading">Projekt deklaracji dostępności</h3>

    <fieldset class="declaration__fieldset">
      <legend class="declaration__legend">Rodzaj podmiotu</legend>
      <div v-for="option in ENTITIES" :key="option.value" class="declaration__option">
        <input
          :id="option.id"
          v-model="entity"
          type="radio"
          name="entity-type"
          :value="option.value"
          @change="saveEntity"
        >
        <label :for="option.id">{{ option.label }}</label>
      </div>
    </fieldset>

    <fieldset class="declaration__fieldset">
      <legend class="declaration__legend">Status zgodności z ustawą — wybiera audytor</legend>

      <div v-for="option in OPTIONS" :key="option.value" class="declaration__option">
        <input
          :id="option.id"
          v-model="status"
          type="radio"
          name="declaration-status"
          :value="option.value"
          :disabled="option.value === 'zgodna' && !compliantAllowed"
          :aria-describedby="option.value === 'zgodna' ? 'declaration-compliant-help' : undefined"
          @change="save"
        >
        <label :for="option.id">{{ option.value }}</label>
      </div>

      <p id="declaration-compliant-help" class="declaration__help">
        <template v-if="violated">
          Status „zgodna” jest niedostępny: testy automatyczne wykryły naruszenia
          {{ violated }} z 50 kryteriów.
        </template>
        <template v-else>
          Status „zgodna” wymaga potwierdzenia, że kryteria niesprawdzane automatycznie
          zostały zweryfikowane ręcznie.
        </template>
      </p>

      <div v-if="!violated" class="declaration__option">
        <input id="declaration-confirm" v-model="confirmed" type="checkbox" @change="onConfirmChange">
        <label for="declaration-confirm">Potwierdzam weryfikację ręczną wszystkich kryteriów</label>
      </div>
    </fieldset>

    <Button v-if="status" variant="ghost" size="sm" @click="clear">Wyczyść wybór</Button>

    <p role="status" class="declaration__message">{{ message }}</p>
  </section>
</template>

<script setup>
import { ref, computed } from "vue"
import Button from "@/components/ui/Button.vue"
import { analysisService } from "@/services/api"

const props = defineProps({
  report:   { type: Object, required: true },
  violated: { type: Number, required: true },
})

const OPTIONS = [
  { value: "zgodna",           id: "declaration-compliant" },
  { value: "częściowo zgodna", id: "declaration-partial" },
  { value: "niezgodna",        id: "declaration-noncompliant" },
]
const TBD = "[status do określenia po weryfikacji ręcznej]"
const ENTITIES = [
  { value: "publiczny", id: "entity-public",  label: "publiczny — ustawa z 4 kwietnia 2019 r. (deklaracja dostępności)" },
  { value: "prywatny",  id: "entity-private", label: "prywatny — Europejski akt o dostępności (EAA, ustawa z 26 kwietnia 2024 r.)" },
]
const entity = ref(props.report.entity_type ?? "publiczny")

const saveEntity = async () => {
  try {
    await analysisService.setEntityType(props.report.analysis_id, entity.value)
    props.report.entity_type = entity.value // eslint-disable-line vue/no-mutating-props
    message.value = `Rodzaj podmiotu: ${entity.value}. Podstawa prawna w raportach została zmieniona.`
  } catch (err) {
    entity.value = props.report.entity_type ?? "publiczny"
    message.value = `Nie zapisano rodzaju podmiotu: ${err.message}`
  }
}

// Domyślnie nic nie jest zaznaczone — status nadaje człowiek, nie narzędzie
const status    = ref(props.report.declaration_status ?? null)
const confirmed = ref(status.value === "zgodna")
const message   = ref("")

const compliantAllowed = computed(() => !props.violated && confirmed.value)

const save = async () => {
  const previous = props.report.declaration_status ?? null
  try {
    await analysisService.setDeclarationStatus(
      props.report.analysis_id, status.value, confirmed.value
    )
    // obiekt raportu ze store — eksport i powrót do widoku widzą wybór
    props.report.declaration_status = status.value // eslint-disable-line vue/no-mutating-props
    message.value = status.value
      ? `Wybrano status: ${status.value}. Trafi do eksportowanej deklaracji.`
      : `Brak wyboru — w deklaracji: ${TBD}.`
  } catch (err) {
    status.value = previous
    message.value = `Nie zapisano statusu: ${err.message}`
  }
}

const clear = () => {
  status.value = null
  save()
}

const onConfirmChange = () => {
  if (!confirmed.value && status.value === "zgodna") clear()
}
</script>

<style scoped>
.declaration {
  margin-top: var(--spacing-xl);
}

.declaration > h3 {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  margin: 0 0 var(--spacing-md);
}

.declaration__fieldset {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  padding: var(--spacing-md) var(--spacing-lg);
  margin: 0 0 var(--spacing-sm);
}

.declaration__legend {
  font-weight: var(--font-weight-semibold);
  padding: 0 var(--spacing-xs);
}

.declaration__option {
  display: flex;
  align-items: center;
  gap: var(--spacing-sm);
  padding: var(--spacing-xs) 0;
}

.declaration__option input:disabled + label {
  color: var(--color-text-disabled);
}

.declaration__help {
  margin: var(--spacing-sm) 0;
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
}

.declaration__message {
  min-height: 1.5em;
  margin: var(--spacing-sm) 0 0;
  font-size: var(--font-size-sm);
}
</style>
