// frontend/src/features/diary/api.ts
// build: K7D4B7
import axios from 'axios';

// Базовый URL для модуля дневника (относительный путь, Vite перенаправит его)
const axiosInstance = axios.create({
  baseURL: '/api/v1/diary',
});

// Автоматически подставляем токен в каждый запрос
axiosInstance.interceptors.request.use((config) => {
  const token = localStorage.getItem('gn_access');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export const diaryApi = {
  getEntries: async (params?: { plant?: string, entry_kind?: string, has_problem?: boolean }): Promise<any[]> => {
    const res = await axiosInstance.get('/entries/', { params });
    return res.data.results ? res.data.results : res.data;
  },

  createEntry: async (data: any): Promise<any> => {
    const res = await axiosInstance.post('/entries/', data);
    return res.data;
  },

  uploadPhoto: async (file: File): Promise<{file_key: string, preview_key: string}> => {
    const formData = new FormData();
    formData.append('file', file);
    const res = await axiosInstance.post('/upload-photo/', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    });
    return res.data;
  },

  createRecommendation: async (entryId: number, text: string): Promise<any> => {
    const res = await axiosInstance.post('/recommendations/', { entry: entryId, text });
    return res.data;
  },

  getPlants: async (): Promise<any[]> => {
    // Обращаемся к модулю растений (он вне /diary), используя полный путь от корня
    const res = await axios.get('/api/v1/plants/');
    return res.data.results ? res.data.results : res.data;
  },

  getCareTypes: async (): Promise<any[]> => {
    const res = await axiosInstance.get('/care-types/');
    return res.data.results ? res.data.results : res.data;
  },

  getFertilizers: async (): Promise<any[]> => {
    const res = await axiosInstance.get('/fertilizers/');
    return res.data.results ? res.data.results : res.data;
  },

  getPhenophases: async (): Promise<any[]> => {
    const res = await axiosInstance.get('/phenophases/');
    return res.data.results ? res.data.results : res.data;
  }
};