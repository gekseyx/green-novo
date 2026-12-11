// frontend/src/features/diary/api.ts
// build: K7D4B7
const API_BASE = 'http://127.0.0.1:8000/api/v1/diary';

const getHeaders = () => {
  const token = localStorage.getItem('gn_access');
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
};

export const diaryApi = {
  // ОБНОВЛЕННЫЙ МЕТОД: принимает параметры фильтрации
  getEntries: async (params?: { plant?: string, entry_kind?: string, has_problem?: boolean }): Promise<any[]> => {
    const url = new URL(`${API_BASE}/entries/`);
    
    if (params?.plant) url.searchParams.append('plant', params.plant);
    if (params?.entry_kind) url.searchParams.append('entry_kind', params.entry_kind);
    if (params?.has_problem) url.searchParams.append('has_problem', 'true');

    const res = await fetch(url.toString(), { headers: getHeaders() });
    if (!res.ok) throw new Error('Ошибка загрузки ленты');
    const data = await res.json();
    return data.results ? data.results : data;
  },

  createEntry: async (data: any): Promise<any> => {
    const res = await fetch(`${API_BASE}/entries/`, {
      method: 'POST',
      headers: getHeaders(),
      body: JSON.stringify(data),
    });
    if (!res.ok) {
      const errorData = await res.json().catch(() => ({}));
      throw new Error(errorData.detail || JSON.stringify(errorData) || 'Ошибка создания записи');
    }
    return res.json();
  },

  uploadPhoto: async (file: File): Promise<{file_key: string, preview_key: string}> => {
    const token = localStorage.getItem('gn_access');
    const formData = new FormData();
    formData.append('file', file);

    const res = await fetch(`${API_BASE}/upload-photo/`, {
      method: 'POST',
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: formData,
    });

    if (!res.ok) throw new Error('Ошибка загрузки фото');
    return res.json();
  },

  createRecommendation: async (entryId: number, text: string): Promise<any> => {
    const res = await fetch(`${API_BASE}/recommendations/`, {
      method: 'POST',
      headers: getHeaders(),
      body: JSON.stringify({ entry: entryId, text }),
    });
    if (!res.ok) {
      const errorData = await res.json().catch(() => ({}));
      throw new Error(errorData.detail || JSON.stringify(errorData) || 'Ошибка создания рекомендации');
    }
    return res.json();
  },

  getPlants: async (): Promise<any[]> => {
    const res = await fetch('http://127.0.0.1:8000/api/v1/plants/', { headers: getHeaders() });
    if (!res.ok) throw new Error('Ошибка загрузки растений');
    const data = await res.json();
    return data.results ? data.results : data;
  },

  getCareTypes: async (): Promise<any[]> => {
    const res = await fetch(`${API_BASE}/care-types/`, { headers: getHeaders() });
    if (!res.ok) throw new Error('Ошибка загрузки типов ухода');
    const data = await res.json();
    return data.results ? data.results : data;
  },

  getFertilizers: async (): Promise<any[]> => {
    const res = await fetch(`${API_BASE}/fertilizers/`, { headers: getHeaders() });
    if (!res.ok) throw new Error('Ошибка загрузки удобрений');
    const data = await res.json();
    return data.results ? data.results : data;
  },

  getPhenophases: async (): Promise<any[]> => {
    const res = await fetch(`${API_BASE}/phenophases/`, { headers: getHeaders() });
    if (!res.ok) throw new Error('Ошибка загрузки фенофаз');
    const data = await res.json();
    return data.results ? data.results : data;
  }
};