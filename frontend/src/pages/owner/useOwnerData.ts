import { useEffect, useState } from 'react'
import * as api from '../../api/clinic'

export interface OwnerData {
  pets: api.Pet[]
  appointments: api.Appointment[]
  plans: api.TreatmentPlan[]
  services: api.Named[]
  vets: api.Vet[]
}

export function useOwnerData() {
  const [data, setData] = useState<OwnerData | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([
      api.fetchPets(),
      api.fetchUpcomingAppointments(new Date()),
      api.fetchActivePlans(),
      api.fetchServices(),
      api.fetchVets(),
    ])
      .then(([pets, appointments, plans, services, vets]) => setData({ pets, appointments, plans, services, vets }))
      .catch((err) => setError(err instanceof Error ? err.message : 'Не вдалося завантажити дані'))
  }, [])

  return { data, error }
}
