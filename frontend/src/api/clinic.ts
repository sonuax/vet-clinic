import { request, requestVoid } from './client'

export interface Page<T> {
  items: T[]
  total: number
}

export interface Pet {
  id: number
  name: string
  /** за групою підбирають лікаря */
  species_group: SpeciesGroup
  /** для показу: уточнення («хом'як») або назва групи */
  species: string
  breed: string | null
  sex: 'MALE' | 'FEMALE' | 'UNKNOWN'
  microchip: string | null
  birth_date: string | null
  weight_kg: string | null
  photo_url: string | null
  allergies: string[]
  chronic_conditions: string | null
  notes: string | null
  /** email і телефон — null у знеособленого власника */
  owner: { full_name: string; email: string | null; phone: string | null }
}

export type PetInput = Pick<Pet, 'name' | 'species_group' | 'species' | 'breed' | 'sex' | 'microchip' | 'birth_date' | 'allergies' | 'chronic_conditions' | 'notes'> & {
  weight_kg: number | null
}

export interface Appointment {
  id: number
  pet_id: number
  vet_id: number
  service_id: number | null
  starts_at: string
  ends_at: string
  /** CANCELLED — скасував власник, CANCELLED_BY_CLINIC — клініка (з cancel_reason) */
  status: 'SCHEDULED' | 'COMPLETED' | 'CANCELLED' | 'NO_SHOW' | 'CANCELLED_BY_CLINIC'
  /** «Що турбує?» або «Коментар для лікаря» */
  reason: string | null
  cancel_reason: string | null
}

export interface Named {
  id: number
  name: string
}

/** Тип послуги визначає форму «Завершити прийом» і вигляд запису в медкартці */
export type RecordType = 'EXAM' | 'VACCINATION' | 'PROCEDURE' | 'HOSPITAL'

export const RECORD_TYPES: [RecordType, string][] = [
  ['EXAM', 'Огляд'],
  ['VACCINATION', 'Вакцинація'],
  ['PROCEDURE', 'Процедура'],
]

/** Послуга стаціонару одна, її тип не змінюється й на прийом не записуються */
export const HOSPITAL_TYPE_LABEL = 'Стаціонар (за добу)'

export interface Service extends Named {
  record_type: RecordType
  price: string
  duration_minutes: number
  requires_reason: boolean
}

/** Групи видів, які приймає лікар; порожній список — усі види */
export const SPECIES_GROUPS = ['кіт', 'собака', 'птах', 'гризун', 'інше'] as const
export type SpeciesGroup = (typeof SPECIES_GROUPS)[number]

export interface Vet {
  id: number
  full_name: string
  specialization: string | null
  vet_species: string[]
  service_ids: number[]
}

/** Де виконується призначення: вдома відмічає власник чи лікар, у стаціонарі (CLINIC) — лише лікар */
export type Place = 'HOME' | 'CLINIC'

export const PLACE_LABELS: Record<Place, string> = { HOME: 'вдома', CLINIC: 'у стаціонарі' }

type Kind = 'MEDICATION' | 'PROCEDURE' | 'VACCINATION'
/** Щеплення «у стаціонарі» не буває: місце для нього не обирається, робить і відмічає лікар */
export const VACCINATION_PLACE = 'щеплення в клініці'
/** Підпис місця з урахуванням типу (у старих вакцинацій у БД може бути CLINIC) */
export const placeLabel = (item: { place: Place; kind?: Kind | null }) =>
  item.kind === 'VACCINATION' ? VACCINATION_PLACE : PLACE_LABELS[item.place]
/** Відмічає власник: «вдома», крім щеплення */
export const ownerMarks = (item: { place: Place; kind?: Kind | null }) => item.place === 'HOME' && item.kind !== 'VACCINATION'
/** «У стаціонарі»: CLINIC, крім щеплення */
export const inHospital = (item: { place: Place; kind?: Kind | null }) => item.place === 'CLINIC' && item.kind !== 'VACCINATION'

/** Якщо дозу пропущено: нічого не робити або додати одну в кінець курсу */
export type MissedPolicy = 'NONE' | 'APPEND'

export const MISSED: Record<MissedPolicy, string> = { NONE: 'не переносити', APPEND: 'додати в кінець курсу' }

export type AllergenGroup =
  | 'CEREALS' | 'CHICKEN' | 'BEEF' | 'FISH' | 'DAIRY' | 'EGGS'
  | 'SOY' | 'PENICILLINS' | 'CEPHALOSPORINS' | 'SULFONAMIDES' | 'NSAIDS' | 'GELATIN'

/** Фіксований список груп алергенів довідника (як на бекенді) */
export const ALLERGEN_GROUPS: Record<AllergenGroup, string> = {
  CEREALS: 'злаки',
  CHICKEN: 'курка',
  BEEF: 'яловичина',
  FISH: 'риба',
  DAIRY: 'молочні (лактоза)',
  EGGS: 'яйця',
  SOY: 'соя',
  PENICILLINS: 'пеніциліни',
  CEPHALOSPORINS: 'цефалоспорини',
  SULFONAMIDES: 'сульфаніламіди',
  NSAIDS: 'НПЗЗ',
  GELATIN: 'желатин',
}

/** Збіг алергії тварини зі складом: found — що саме містить препарат */
export interface AllergenMatch {
  allergy: string
  reason: string
  found: string
}

export interface DrugBrief {
  id: number
  name: string
  active_substance: string
  excipients: string | null
  allergen_groups: AllergenGroup[]
  instruction_url: string | null
  is_active: boolean
  /** склад підтверджено адміністратором; додані лікарем — ні, доки адмін не перевірить */
  verified: boolean
}

export interface Drug extends DrugBrief {
  created_by_id: number
  created_by_name: string
  created_at: string
  /** лише в пошуку з pet_id */
  matches: AllergenMatch[]
}

export type DrugInput = {
  name: string
  active_substance: string
  excipients: string | null
  allergen_groups: AllergenGroup[]
  instruction_url: string | null
}

export interface Prescription {
  id: number
  kind: 'MEDICATION' | 'PROCEDURE' | 'VACCINATION'
  name: string
  /** препарат з довідника; null — без довідника */
  drug_id: number | null
  drug: DrugBrief | null
  dosage: string | null
  dose_mg_per_kg: string | null
  place: Place
  on_missed: MissedPolicy
  interval_hours: number | null
  duration_days: number | null
  first_dose_at: string
  /** «Нагадати власнику, якщо не відмічає» (лише «вдома»): після 1–3 невідмічених доз поспіль */
  unmarked_alert: boolean
  unmarked_threshold: UnmarkedThreshold
}

export type UnmarkedThreshold = 1 | 2 | 3

export interface TreatmentPlan {
  id: number
  pet_id: number
  vet_id: number
  medical_record_id: number | null
  status: 'ACTIVE' | 'COMPLETED' | 'CANCELLED'
  /** причина дострокового завершення; у плану, що завершився сам, її немає */
  close_reason: string | null
  title: string
  description: string | null
  start_date: string
  end_date: string | null
  prescriptions: Prescription[]
  /** є призначення «у стаціонарі» — госпіталізація за цим планом */
  hospital_stay: HospitalStay | null
}

export interface HospitalStay {
  id: number
  plan_id: number
  plan_title: string
  pet_id: number
  pet_name: string
  vet_id: number
  vet_name: string
  price_per_day: string
  admitted_at: string
  planned_discharge_at: string
  discharged_at: string | null
  /** підсумок виписки; в активного — null, поточні значення в current_* */
  days: number | null
  total: string | null
  status: 'ACTIVE' | 'DISCHARGED'
  current_days: number
  current_total: string
  /** орієнтовна виписка минула, а тварину не виписано */
  overdue: boolean
  /** невідмічені процедури «у стаціонарі» після цього моменту */
  remaining: number
}

export type HospitalDates = { admitted_at: string; planned_discharge_at: string }

export interface HospitalEstimate extends HospitalDates {
  price_per_day: string
  days: number
  total: string
}

export const fetchHospitalStays = (active = true) =>
  request<Page<HospitalStay>>(`/hospital-stays?active=${active}&limit=100`)
export const updateHospitalStay = (id: number, planned_discharge_at: string) =>
  request<HospitalStay>(`/hospital-stays/${id}`, json('PATCH', { planned_discharge_at }))
/** Виписка; `remaining` — доля невідмічених процедур «у стаціонарі» після неї */
export const dischargeHospitalStay = (id: number, remaining: 'home' | 'cancel' | null) =>
  request<HospitalStay>(`/hospital-stays/${id}/discharge`, json('POST', remaining ? { remaining } : {}))

export interface MedicalRecord {
  id: number
  pet_id: number
  vet_id: number
  appointment_id: number | null
  record_type: RecordType
  diagnosis: string | null
  vaccine_name: string | null
  vaccine_batch: string | null
  next_vaccination_date: string | null
  follow_up_date: string | null
  needs_treatment_plan: boolean
  /** примітки лікаря: власнику API їх не віддає */
  notes?: string | null
  complaints: string | null
  examination: string | null
  recommendations: string | null
  weight_kg: string | null
  created_at: string
}

/** Запис створюється лише із прийому свого лікаря («Завершити прийом»): тварина береться з прийому */
export type RecordInput = {
  appointment_id: number
  diagnosis?: string
  complaints?: string
  examination?: string
  recommendations?: string
  notes?: string
  weight_kg?: number
  vaccine_name?: string
  vaccine_batch?: string
  next_vaccination_date?: string
  follow_up_date?: string
  needs_treatment_plan?: boolean
}

/** Зміна запису автором: null очищає поле */
export type RecordChange = { [K in keyof Omit<RecordInput, 'appointment_id'>]: RecordInput[K] | null }

/** Обчислюється на бекенді: від найтермінового до «Завершено» */
export type PatientStatus = 'ATTENTION' | 'AWAITING' | 'TREATMENT' | 'DONE'

export const PATIENT_STATUSES: Record<PatientStatus, string> = {
  ATTENTION: 'Потребує дій',
  AWAITING: 'Очікує прийому',
  TREATMENT: 'На лікуванні',
  DONE: 'Завершено',
}

export interface Patient {
  status: PatientStatus
  pet: Pet
  last_visit: { starts_at: string; service: string | null } | null
  on_treatment: boolean
  vaccination_soon: boolean
  /** останній минулий прийом — неявка */
  last_no_show: boolean
  /** тварина зараз у стаціонарі — з якого моменту */
  hospital_since: string | null
}

export type PatientFilter = 'treatment' | 'vaccination' | 'cats' | 'dogs' | 'birds'

export type PrescriptionInput = {
  kind: Prescription['kind']
  name: string
  drug_id: number | null
  dosage: string | null
  dose_mg_per_kg: number | null
  place: Place
  on_missed: MissedPolicy
  interval_hours: number | null
  duration_days: number | null
  first_dose_at: string
  unmarked_alert: boolean
  unmarked_threshold: UnmarkedThreshold
  /** примітка з шаблону плану */
  notes?: string | null
}

export interface PreviewItem {
  prescription_index: number | null
  name: string
  dosage: string | null
  dose_mg: string | null
  dose_formula: string | null
  scheduled_at: string
  rescheduled: boolean
}

export interface Preview {
  procedures: PreviewItem[]
  conflicts: {
    first: { prescription_index: number | null; name: string; scheduled_at: string }
    second: { prescription_index: number | null; name: string; scheduled_at: string }
    move: { prescription_index: number | null; name: string; scheduled_at: string }
    suggested_at: string | null
    shift_minutes: number | null
  }[]
  warnings: string[]
  /** склад препаратів з довідника за індексом призначення і збіги з алергіями */
  drugs: { prescription_index: number; drug: DrugBrief; matches: AllergenMatch[] }[]
  /** є призначення «у стаціонарі»: дати, орієнтовні доби й вартість */
  hospital: HospitalEstimate | null
}

export interface Procedure {
  id: number
  plan_id: number
  prescription_id: number | null
  dose_mg: string | null
  pet_id: number
  name: string
  dosage: string | null
  dose_formula: string | null
  scheduled_at: string
  /** CANCELLED — план скасовано раніше, ніж процедуру відмітили */
  status: 'PLANNED' | 'DONE' | 'SKIPPED' | 'CANCELLED'
  /** додана в кінець курсу замість цієї пропущеної процедури */
  replaces_id: number | null
  rescheduled: boolean
  place: Place
  /** тип призначення; щеплення відмічає лікар навіть з place = HOME */
  kind: Kind | null
  completed_at: string | null
  completed_by_name: string | null
  completed_by_role: 'ADMIN' | 'VET' | 'OWNER' | null
  /** план скасовано або завершено достроково: відмітки вже не змінюються */
  plan_closed: boolean
}

// усі сторінки списку: API віддає щонайбільше 100 записів за раз
export async function list<T>(path: string): Promise<T[]> {
  const items: T[] = []
  const separator = path.includes('?') ? '&' : '?'
  for (;;) {
    const page = await request<Page<T>>(`${path}${separator}limit=100&offset=${items.length}`)
    items.push(...page.items)
    if (!page.items.length || items.length >= page.total) return items
  }
}

export const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const fetchPets = () => list<Pet>('/pets')
export const fetchServices = () => list<Service>('/services')
export const fetchVets = () => list<Vet>('/users/vets')
/** Разом із заблокованими: щоб у старих прийомах і записах лишалося ім'я лікаря */
export const fetchVetNames = () => list<Vet>('/users/vets?include_blocked=true')
/** Лікарі, які надають послугу й приймають вид цієї тварини */
export const fetchEligibleVets = (serviceId: number, petId: number) =>
  list<Vet>(`/users/vets?service_id=${serviceId}&pet_id=${petId}`)
export const fetchActivePlans = () => list<TreatmentPlan>('/treatment-plans?status=ACTIVE')
export const fetchPlans = () => list<TreatmentPlan>('/treatment-plans')
export const fetchRecord = (id: number) => request<MedicalRecord>(`/medical-records/${id}`)
export const fetchRecords = () => list<MedicalRecord>('/medical-records')
export const fetchPetProcedures = (petId: number) => list<Procedure>(`/treatment-procedures?pet_id=${petId}`)
export const fetchAppointments = () => list<Appointment>('/appointments')
export const fetchUpcomingAppointments = (from: Date) =>
  list<Appointment>(`/appointments?status=SCHEDULED&date_from=${encodeURIComponent(from.toISOString())}`)
// date — доба за часом клініки, YYYY-MM-DD
// завершені плани теж: остання відмітка закриває план, але виправити її ще можна
export const fetchProcedures = async (date: string) =>
  (await list<Procedure>(`/treatment-procedures?plan_status=ACTIVE&plan_status=COMPLETED&date=${date}`)).filter((item) => item.status !== 'CANCELLED')
/** PLANNED скасовує відмітку */
export const markProcedure = (id: number, status: 'DONE' | 'SKIPPED' | 'PLANNED') =>
  request<Procedure>(`/treatment-procedures/${id}`, json('PATCH', { status }))
export const markDone = (id: number) => markProcedure(id, 'DONE')
/** Банер на головній власника: невідмічених доз поспіль стільки, скільки задав лікар */
export interface UnmarkedAlert {
  pet_id: number
  pet_name: string
  plan_id: number
  prescription_id: number
  name: string
  count: number
  procedure_ids: number[]
}
export const fetchUnmarkedAlerts = () => request<UnmarkedAlert[]>('/treatment-procedures/unmarked-alerts')
export const setPrescriptionPlace = (planId: number, prescriptionId: number, place: Place) =>
  request<Prescription>(`/treatment-plans/${planId}/prescriptions/${prescriptionId}`, json('PATCH', { place }))
export const fetchPlan = (id: number) => request<TreatmentPlan>(`/treatment-plans/${id}`)
export const fetchPlanProcedures = (planId: number) => list<Procedure>(`/treatment-procedures?plan_id=${planId}`)
/** Текстові поля запису, які можна зберегти в шаблоні висновку (без ваги й дат) */
export type TemplateField = 'complaints' | 'examination' | 'diagnosis' | 'recommendations' | 'notes' | 'vaccine_name' | 'vaccine_batch'

export interface RecordTemplate {
  id: number
  name: string
  /** null — для всіх послуг */
  service_id: number | null
  service_name: string | null
  fields: Partial<Record<TemplateField, string>>
  needs_treatment_plan: boolean
  /** лише активний шаблон плану: «Призначити лікування» відкриває форму плану з ним */
  plan_template_id: number | null
  plan_template_name: string | null
  created_by_id: number
  created_by_name: string
  created_at: string
  is_active: boolean
}

export type RecordTemplateInput = {
  name: string
  service_id: number | null
  fields: Partial<Record<TemplateField, string>>
  needs_treatment_plan: boolean
  plan_template_id?: number | null
}

export interface PlanTemplateItem {
  kind: Prescription['kind']
  name: string
  drug_id: number | null
  drug: DrugBrief | null
  dosage: string | null
  dose_mg_per_kg: string | null
  place: Place
  interval_hours: number | null
  duration_days: number | null
  /** «09:00:00» за часом клініки */
  first_dose_time: string
  /** 0 — сьогодні, 1 — завтра */
  first_dose_day_offset: number
  on_missed: MissedPolicy
  unmarked_alert: boolean
  unmarked_threshold: UnmarkedThreshold
  notes: string | null
  position: number
}

export interface PlanTemplate {
  id: number
  name: string
  /** назва плану за замовчуванням */
  title: string
  service_id: number | null
  service_name: string | null
  created_by_id: number
  created_by_name: string
  created_at: string
  is_active: boolean
  items: PlanTemplateItem[]
}

/** Шаблон, застосований до тварини: доза під її вагу, перша доза від сьогодні */
export interface AppliedPlan {
  title: string
  prescriptions: (Omit<PrescriptionInput, 'dose_mg_per_kg'> & {
    dose_mg_per_kg: string | null
    notes: string | null
    drug: DrugBrief | null
    dose_mg: string | null
    /** час першої дози вже минув — перенесено на наступний день */
    shifted: boolean
  })[]
}

const serviceQuery = (serviceId?: number | null) => (serviceId ? `?service_id=${serviceId}` : '')
/** Активні шаблони висновку; з serviceId — цієї послуги й загальні, спершу для послуги */
export const fetchRecordTemplates = (serviceId?: number | null) => request<RecordTemplate[]>(`/record-templates${serviceQuery(serviceId)}`)
export const createRecordTemplate = (data: RecordTemplateInput) => request<RecordTemplate>('/record-templates', json('POST', data))
export const fetchPlanTemplates = (serviceId?: number | null) => request<PlanTemplate[]>(`/plan-templates${serviceQuery(serviceId)}`)
/** З поточних призначень форми: дата першої дози стає годиною й зсувом у днях */
export const createPlanTemplate = (data: { name: string; title: string; service_id: number | null; prescriptions: PrescriptionInput[] }) =>
  request<PlanTemplate>('/plan-templates', json('POST', data))
export const applyPlanTemplate = (id: number, petId: number) =>
  request<AppliedPlan>(`/plan-templates/${id}/apply`, json('POST', { pet_id: petId }))
export const fetchAppointment = (id: number) => request<Appointment>(`/appointments/${id}`)

/** До 20 активних препаратів за назвою чи діючою речовиною; з petId — зі збігами алергій тварини */
export const searchDrugs = (query: string, petId?: number) => {
  const params = new URLSearchParams({ query })
  if (petId) params.set('pet_id', String(petId))
  return request<Drug[]>(`/drugs?${params}`)
}
export const createDrug = (data: DrugInput) => request<Drug>('/drugs', json('POST', data))
/** `hospital` — дати стаціонару з форми; без них бекенд бере типові з процедур «у стаціонарі» */
export const previewPlan = (petId: number, prescriptions: PrescriptionInput[], hospital?: HospitalDates | null) =>
  request<Preview>('/treatment-plans/preview', json('POST', { pet_id: petId, prescriptions, ...(hospital ? { hospital } : {}) }))
/** План створюється лише з медичного запису: тварина береться із запису */
export const createPlan = (data: { medical_record_id: number; title: string; start_date: string; prescriptions: PrescriptionInput[]; composition_checked?: boolean; hospital?: HospitalDates | null }) =>
  request<TreatmentPlan>('/treatment-plans', json('POST', data))
/** План без відміток видаляється, з відмітками — лише скасовується */
export const deletePlan = (id: number) => requestVoid(`/treatment-plans/${id}`, { method: 'DELETE' })
export const cancelPlan = (id: number) => request<TreatmentPlan>(`/treatment-plans/${id}`, json('PATCH', { status: 'CANCELLED' }))
/** Дострокове завершення; причину бачить власник */
export const finishPlanEarly = (id: number, reason: string) =>
  request<TreatmentPlan>(`/treatment-plans/${id}`, json('PATCH', { status: 'COMPLETED', close_reason: reason }))

export interface ClinicAbout {
  services: { id: number; name: string; price: string; duration_minutes: number }[]
  vets: Vet[]
  /** працює зараз — до котрої */
  open_until: string | null
  /** зачинено — коли відчиниться */
  opens_at: string | null
  /** найраніший вільний слот для запису на 14 днів уперед; null — немає */
  next_free_at: string | null
}
/** Відкриті дані для лендингу (без токена) */
export const fetchAbout = () => request<ClinicAbout>('/clinic/about')
export const updateRecord = (id: number, data: RecordChange) => request<MedicalRecord>(`/medical-records/${id}`, json('PATCH', data))
/** «План не потрібен»: лише автор запису, діє й після строку редагування */
export const markNoPlan = (id: number) => request<MedicalRecord>(`/medical-records/${id}/no-plan`, { method: 'PATCH' })
export const createRecord = (data: RecordInput) => request<MedicalRecord>('/medical-records', json('POST', data))
export interface Attention {
  unclosed_appointments: number
  patients_need_plan: number
  missed_procedures: number
  /** прийоми, скасовані через деактивацію акаунта власника */
  cancelled_visits: number
  /** стаціонари цього лікаря з минулою орієнтовною випискою */
  overdue_stays: number
  total: number
}

export const fetchAttention = () => request<Attention>('/patients/attention')

export interface AttentionItems {
  unclosed: { appointment_id: number; pet_id: number; pet_name: string; service: string | null; starts_at: string }[]
  /** лише записи цього лікаря: план створює автор запису */
  need_plan: { pet_id: number; pet_name: string; record_id: number }[]
  missed: { plan_id: number; plan_title: string; pet_id: number; pet_name: string; count: number; unmarked: number }[]
  cancelled: { appointment_id: number; pet_id: number; pet_name: string; service: string | null; starts_at: string }[]
  overdue_stays: HospitalStay[]
}
/** Лікар побачив, що прийом скасовано */
export const acknowledgeCancelled = (id: number) => requestVoid(`/patients/attention/cancelled/${id}/ack`, { method: 'POST' })
export const fetchAttentionItems = () => request<AttentionItems>('/patients/attention/items')

export const fetchPatients = (params: { search: string; filter: PatientFilter | null; status: PatientStatus | null; limit: number; offset: number }) => {
  const query = new URLSearchParams({ limit: String(params.limit), offset: String(params.offset) })
  if (params.search) query.set('search', params.search)
  if (params.filter) query.set('filter', params.filter)
  if (params.status) query.set('status', params.status)
  return request<Page<Patient> & { pets_total: number; owners_total: number }>(`/patients?${query}`)
}

export const markNoShow = (id: number) =>
  request<Appointment>(`/appointments/${id}`, json('PATCH', { status: 'NO_SHOW' }))
/** Знімає помилкову неявку, поки не минув день прийому */
export const undoNoShow = (id: number) =>
  request<Appointment>(`/appointments/${id}`, json('PATCH', { status: 'SCHEDULED' }))
export const createPet = (data: PetInput) => request<Pet>('/pets', json('POST', data))
export const updatePet = (id: number, data: PetInput) => request<Pet>(`/pets/${id}`, json('PATCH', data))
export const deletePet = (id: number) => requestVoid(`/pets/${id}`, { method: 'DELETE' })
export const removePetPhoto = (id: number) => request<Pet>(`/pets/${id}/photo`, { method: 'DELETE' })
export const uploadPetPhoto = (id: number, file: File) => {
  const body = new FormData()
  body.append('file', file)
  return request<Pet>(`/pets/${id}/photo`, { method: 'POST', body })
}

export const fetchSlots = (vetId: number, date: string, serviceId: number) =>
  request<{ slots: { starts_at: string }[]; note: string | null }>(
    `/appointments/available-slots?vet_id=${vetId}&date=${date}&service_id=${serviceId}`,
  )
export const createAppointment = (data: { pet_id: number; vet_id: number; service_id: number; starts_at: string; reason?: string }) =>
  request<Appointment>('/appointments', json('POST', data))
export const cancelAppointment = (id: number) =>
  request<Appointment>(`/appointments/${id}`, json('PATCH', { status: 'CANCELLED' }))
