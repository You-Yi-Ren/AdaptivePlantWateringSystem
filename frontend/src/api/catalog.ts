import { getJson, requestJson } from './http'

export interface Species {
  id: string; name: string; scientific_name: string; aliases: string[]
  temperature_c: [number, number]; temperature_note: string
  light_note: string; watering_need: 'low' | 'moderate'; watering_note: string
  growing_medium: string; tips: string[]; source_urls: string[]; reviewed_on: string
}
export interface Cultivation {
  device_id: string; species_id: string; name: string; pot_diameter_cm: number | null
  has_drainage: boolean; planted_at: string | null; updated_at: string
}
export interface Advice {
  action: string; species_id: string; estimated_water_ml: number | null
  estimate_basis: string; messages: string[]; missing_inputs: string[]; automatic_control: false
}
export const listSpecies = () => getJson<Species[]>('/api/v1/plant-catalog')
export const getCultivation = (id: string) => getJson<Cultivation>(`/api/v1/devices/${encodeURIComponent(id)}/cultivation`)
export const saveCultivation = (id: string, data: Omit<Cultivation, 'device_id' | 'updated_at'>) =>
  requestJson<Cultivation>(`/api/v1/devices/${encodeURIComponent(id)}/cultivation`, 'PUT', data)
export const getAdvice = (speciesId: string, context: unknown, deviceId?: string) =>
  requestJson<Advice>(deviceId ? `/api/v1/devices/${encodeURIComponent(deviceId)}/care-advice`
    : `/api/v1/plant-catalog/${encodeURIComponent(speciesId)}/advice`, 'POST', context)
