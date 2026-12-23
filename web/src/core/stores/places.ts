import { ref } from 'vue';
import { http } from '../api/http';
import type { Page, Place } from '../api/types';

export const places = ref<Place[]>([]);
export async function loadPlaces(): Promise<void> {
  places.value = (await http.get<Page<Place>>('/cameraservice/places?pageSize=100')).data.items;
}
export const placeName = (id: string | null) => places.value.find(item => item.id === id)?.name || '';
