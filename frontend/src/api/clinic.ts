import { request } from './client'

export interface Page<T> {
  items: T[]
  total: number
}

export interface Pet {
  id: number
  name: string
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
  owner: { full_name: string; email: string; phone: string | null }
}

export type PetInput = Pick<Pet, 'name' | 'species' | 'breed' | 'sex' | 'microchip' | 'birth_date' | 'allergies' | 'chronic_conditions' | 'notes'> & {
  weight_kg: number | null
}

export interface Appointment {
  id: number
  pet_id: number
  vet_id: number
  service_id: number | null
  starts_at: string
  ends_at: string
  status: 'SCHEDULED' | 'COMPLETED' | 'CANCELLED' | 'NO_SHOW'
  reason: string | null
}

export interface Named {
  id: number
  name: string
}

export interface Service extends Named {
  price: string
  duration_minutes: number
  requires_reason: boolean
}

export interface Vet {
  id: number
  full_name: string
}

export interface Prescription {
  id: number
  kind: 'MEDICATION' | 'PROCEDURE' | 'VACCINATION'
  name: string
  dosage: string | null
  dose_mg_per_kg: string | null
  interval_hours: number | null
  duration_days: number | null
  first_dose_at: string
}

export interface TreatmentPlan {
  id: number
  pet_id: number
  vet_id: number
  status: 'ACTIVE' | 'COMPLETED' | 'CANCELLED'
  title: string
  description: string | null
  start_date: string
  end_date: string | null
  prescriptions: Prescription[]
}

export interface MedicalRecord {
  id: number
  pet_id: number
  vet_id: number
  appointment_id: number | null
  diagnosis: string
  notes: string | null
  created_at: string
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
  status: 'PLANNED' | 'DONE' | 'SKIPPED'
  rescheduled: boolean
}

// усі сторінки списку: API віддає щонайбільше 100 записів за раз
async function list<T>(path: string): Promise<T[]> {
  const items: T[] = []
  const separator = path.includes('?') ? '&' : '?'
  for (;;) {
    const page = await request<Page<T>>(`${path}${separator}limit=100&offset=${items.length}`)
    items.push(...page.items)
    if (!page.items.length || items.length >= page.total) return items
  }
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const fetchPets = () => list<Pet>('/pets')
export const fetchServices = () => list<Service>('/services')
export const fetchVets = () => list<Vet>('/users/vets')
export const fetchActivePlans = () => list<TreatmentPlan>('/treatment-plans?status=ACTIVE')
export const fetchPlans = () => list<TreatmentPlan>('/treatment-plans')
export const fetchRecords = () => list<MedicalRecord>('/medical-records')
export const fetchPetProcedures = (petId: number) => list<Procedure>(`/treatment-procedures?pet_id=${petId}`)
export const fetchAppointments = () => list<Appointment>('/appointments')
export const fetchUpcomingAppointments = (from: Date) =>
  list<Appointment>(`/appointments?status=SCHEDULED&date_from=${encodeURIComponent(from.toISOString())}`)
// date — доба за часом клініки, YYYY-MM-DD
export const fetchProcedures = (date: string) =>
  list<Procedure>(`/treatment-procedures?plan_status=ACTIVE&date=${date}`)
export const markDone = (id: number) => request<Procedure>(`/treatment-procedures/${id}`, json('PATCH', { status: 'DONE' }))

export const completeAppointment = (id: number) =>
  request<Appointment>(`/appointments/${id}`, json('PATCH', { status: 'COMPLETED' }))
export const createPet = (data: PetInput) => request<Pet>('/pets', json('POST', data))
export const updatePet = (id: number, data: PetInput) => request<Pet>(`/pets/${id}`, json('PATCH', data))
export const uploadPetPhoto = (id: number, file: File) => {
  const body = new FormData()
  body.append('file', file)
  return request<Pet>(`/pets/${id}/photo`, { method: 'POST', body })
}

export const fetchSlots = (vetId: number, date: string, serviceId: number) =>
  request<{ slots: { starts_at: string }[] }>(
    `/appointments/available-slots?vet_id=${vetId}&date=${date}&service_id=${serviceId}`,
  ).then((data) => data.slots)
export const createAppointment = (data: { pet_id: number; vet_id: number; service_id: number; starts_at: string; reason?: string }) =>
  request<Appointment>('/appointments', json('POST', data))
export const cancelAppointment = (id: number) =>
  request<Appointment>(`/appointments/${id}`, json('PATCH', { status: 'CANCELLED' }))
