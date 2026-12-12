// frontend/src/features/diary/api.ts
// build: K7D4B7
import { api } from "../../shared/api/client";

// Общий клиент подставляет access-token и обновляет его по 401.
export const diaryApi = {
  getEntries: async (params?: { plant?: string, entry_kind?: string, has_problem?: boolean }): Promise<any[]> => {
    const res = await api.get('/diary/entries/', { params });
    return res.data.results ? res.data.results : res.data;
  },

  createEntry: async (data: any): Promise<any> => {
    const res = await api.post('/diary/entries/', data);
    return res.data;
  },

  uploadPhoto: async (file: File): Promise<{file_key: string, preview_key: string}> => {
    const formData = new FormData();
    formData.append('file', file);
    const res = await api.post('/diary/upload-photo/', formData);
    return res.data;
  },

  createRecommendation: async (entryId: number, text: string): Promise<any> => {
    const res = await api.post('/diary/recommendations/', { entry: entryId, text });
    return res.data;
  },

  getPlants: async (): Promise<any[]> => {
    // Обращаемся к модулю растений через авторизованный общий клиент:
    // ученику нужны и его черновики, а не только публичный список.
    const res = await api.get('/plants/');
    return res.data.results ? res.data.results : res.data;
  },

  getCareTypes: async (): Promise<any[]> => {
    const res = await api.get('/diary/care-types/');
    return res.data.results ? res.data.results : res.data;
  },

  getFertilizers: async (): Promise<any[]> => {
    const res = await api.get('/diary/fertilizers/');
    return res.data.results ? res.data.results : res.data;
  },

  getPhenophases: async (): Promise<any[]> => {
    const res = await api.get('/diary/phenophases/');
    return res.data.results ? res.data.results : res.data;
  }
};
