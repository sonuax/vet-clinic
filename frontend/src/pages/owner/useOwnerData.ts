import { useEffect, useState } from 'react'
import * as api from '../../api/clinic'
import { dayKey } from './schedule'

export interface OwnerData {
  pets: api.Pet[]
  appointments: api.Appointment[]
  plans: api.TreatmentPlan[]
  services: api.Named[]
  vets: api.Vet[]
  procedures: api.Procedure[]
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
      api.fetchVetNames(),
      api.fetchProcedures(dayKey(new Date())),
    ])
      .then(([pets, appointments, plans, services, vets, procedures]) =>
        setData({ pets, appointments, plans, services, vets, procedures }),
      )
      .catch((err) => setError(err instanceof Error ? err.message : 'Не вдалося завантажити дані'))
  }, [])

  return { data, error }
}
