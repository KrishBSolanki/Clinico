<script setup lang="ts">
import Field from './Field.vue'
import { useUI } from '@/stores/ui'
import { t } from '@/i18n'

const model = defineModel<Record<string, any>>({ required: true })
defineProps<{ canEditId?: boolean }>()
const ui = useUI()
const show = (f: string) => !ui.isHidden('field', `Clinic Patient.${f}`)
</script>

<template>
  <div class="grid gap-4 sm:grid-cols-2">
    <Field v-model="model.first_name" :label="t('First name')" required />
    <Field v-model="model.last_name" :label="t('Last name')" />
    <Field v-model="model.mobile" type="tel" :label="t('Mobile')" required />
    <Field v-model="model.email" type="email" :label="t('Email')" />
    <Field v-model="model.dob" type="date" :label="t('Date of birth')" />
    <Field
      v-model="model.gender"
      as="select"
      :label="t('Gender')"
      :placeholder="t('Select')"
      :options="['Male', 'Female', 'Other']"
    />
    <Field
      v-if="show('blood_group')"
      v-model="model.blood_group"
      as="select"
      :label="t('Blood group')"
      :placeholder="t('Unknown')"
      :options="['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']"
    />
    <Field
      v-if="show('emergency_contact_name')"
      v-model="model.emergency_contact_name"
      :label="t('Emergency contact')"
    />
    <Field
      v-if="show('emergency_contact_phone')"
      v-model="model.emergency_contact_phone"
      type="tel"
      :label="t('Emergency phone')"
    />
    <Field v-model="model.address_line1" class="sm:col-span-2" :label="t('Address')" />
    <Field v-model="model.city" :label="t('City')" />
    <Field v-model="model.pincode" :label="t('PIN code')" />
    <template v-if="show('id_number')">
      <Field
        v-model="model.id_type"
        as="select"
        :label="t('ID type')"
        :placeholder="t('None')"
        :options="['Aadhaar', 'ABHA', 'PAN', 'Passport', 'Voter ID', 'Driving License', 'Other']"
      />
      <Field
        v-if="canEditId"
        v-model="model.id_number"
        :label="t('ID number')"
        :hint="t('Stored securely; shown masked to other staff')"
      />
      <Field v-else :model-value="model.id_number_masked" :label="t('ID number')" disabled />
    </template>
    <fieldset class="sm:col-span-2">
      <legend class="ch-label">{{ t('Consent (DPDP)') }}</legend>
      <div class="flex flex-wrap gap-x-6 gap-y-2 text-sm">
        <label class="flex items-center gap-2"
          ><input
            v-model="model.consent_data_use"
            type="checkbox"
            :true-value="1"
            :false-value="0"
            class="h-4 w-4 accent-[rgb(var(--c-primary))]"
          />{{ t('Data use for care') }}</label
        >
        <label class="flex items-center gap-2"
          ><input
            v-model="model.consent_sms"
            type="checkbox"
            :true-value="1"
            :false-value="0"
            class="h-4 w-4"
          />SMS</label
        >
        <label class="flex items-center gap-2"
          ><input
            v-model="model.consent_whatsapp"
            type="checkbox"
            :true-value="1"
            :false-value="0"
            class="h-4 w-4"
          />WhatsApp</label
        >
        <label class="flex items-center gap-2"
          ><input v-model="model.consent_email" type="checkbox" :true-value="1" :false-value="0" class="h-4 w-4" />{{
            t('Email')
          }}</label
        >
      </div>
    </fieldset>
  </div>
</template>
