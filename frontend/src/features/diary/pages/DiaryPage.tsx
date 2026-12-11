import { useState, useEffect } from 'react'; // <-- Убрали React
import { IonPage, useIonRouter, useIonViewWillEnter } from '@ionic/react';
import { diaryApi } from '../api';

// build: K7D4B7

const API_HOST = 'http://127.0.0.1:8000';

export const DiaryPage = () => {
  const router = useIonRouter();
  const [entries, setEntries] = useState<any[]>([]);
  const [plants, setPlants] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  
  const [filterPlant, setFilterPlant] = useState<string>('');
  const [filterKind, setFilterKind] = useState<string>('');
  const [filterProblem, setFilterProblem] = useState<boolean>(false);

  const loadEntries = async () => {
    try {
      setLoading(true);
      const data = await diaryApi.getEntries({
        plant: filterPlant || undefined,
        entry_kind: filterKind || undefined,
        has_problem: filterProblem || undefined
      });
      setEntries(data);
      setError(null);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const loadPlants = async () => {
    try {
      const plantsData = await diaryApi.getPlants();
      setPlants(plantsData);
    } catch (err) { console.error(err); }
  };

  useIonViewWillEnter(() => {
    loadEntries();
    loadPlants();
  });

  useEffect(() => {
    loadEntries();
  }, [filterPlant, filterKind, filterProblem]);

  // <-- Добавили отображение ошибки, чтобы переменная использовалась
  if (error) return <div style={{ padding: '20px', color: 'red' }}>Ошибка: {error}</div>;

  return (
    <IonPage>
      <div style={{ padding: '20px', height: '100vh', overflowY: 'auto', backgroundColor: '#f5f5f5', boxSizing: 'border-box' }}>
        <div style={{ maxWidth: '800px', margin: '0 auto', fontFamily: 'sans-serif', paddingBottom: '80px' }}>
          
          <h2 style={{ color: '#2e8060', marginTop: 0 }}>Дневник наблюдений</h2>
          
          <div style={{ marginBottom: '20px', padding: '15px', backgroundColor: '#eef7f3', borderRadius: '8px', border: '1px solid #c8e6c9' }}>
            <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', alignItems: 'center' }}>
              <select value={filterPlant} onChange={(e) => setFilterPlant(e.target.value)} style={{ padding: '8px', borderRadius: '4px', border: '1px solid #ccc' }}>
                <option value="">Все растения</option>
                {plants.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
              
              <select value={filterKind} onChange={(e) => setFilterKind(e.target.value)} style={{ padding: '8px', borderRadius: '4px', border: '1px solid #ccc' }}>
                <option value="">Все типы</option>
                <option value="observation">Наблюдения</option>
                <option value="care">Уход</option>
                <option value="phenophase">Фенофазы</option>
              </select>

              <label style={{ display: 'flex', alignItems: 'center', cursor: 'pointer', fontSize: '14px' }}>
                <input type="checkbox" checked={filterProblem} onChange={(e) => setFilterProblem(e.target.checked)} style={{ marginRight: '5px' }} />
                Только с проблемами
              </label>
            </div>
          </div>

          {loading && entries.length === 0 ? (
            <p style={{ textAlign: 'center', color: '#666' }}>Загрузка...</p>
          ) : entries.length === 0 ? (
            <p style={{ textAlign: 'center', color: '#666' }}>По вашему запросу записей не найдено.</p>
          ) : (
            entries.map((entry) => (
              <div key={entry.id} style={{ 
                border: entry.has_problem ? '2px solid #f44336' : '1px solid #eee', 
                borderRadius: '8px', padding: '15px', marginBottom: '15px', 
                boxShadow: '0 2px 4px rgba(0,0,0,0.05)', backgroundColor: 'white' 
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', color: '#666', fontSize: '14px', marginBottom: '10px' }}>
                  <span style={{ fontWeight: 'bold' }}>{entry.event_date} · {entry.plant_name}</span>
                  <span>{entry.entry_kind === 'observation' ? '👁 Наблюдение' : entry.entry_kind === 'care' ? '🛠 Уход' : '🌸 Фенофаза'}</span>
                </div>
                
                {entry.has_problem && (
                  <div style={{ color: '#d32f2f', fontSize: '14px', fontWeight: 'bold', marginBottom: '8px', backgroundColor: '#ffebee', padding: '5px', borderRadius: '4px' }}>
                    ⚠️ Проблема: {entry.problem_type || 'Без описания'}
                  </div>
                )}

                {entry.fertilizer_name && (
                  <div style={{ color: '#1976d2', fontSize: '14px', marginBottom: '8px' }}>
                    💧 Удобрение: {entry.fertilizer_name}
                  </div>
                )}

                <p style={{ margin: 0, fontSize: '16px', color: '#333', marginBottom: '10px' }}>{entry.comment}</p>

                {entry.photos && entry.photos.length > 0 && (
                  <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', marginTop: '10px', marginBottom: '10px' }}>
                    {entry.photos.map((photo: any) => (
                      <img key={photo.id} src={`${API_HOST}${photo.file_key}`} alt="Фото" style={{ width: '120px', height: '120px', objectFit: 'cover', borderRadius: '6px', border: '1px solid #ddd' }} />
                    ))}
                  </div>
                )}

                {entry.recommendations && entry.recommendations.length > 0 && (
                  <div style={{ marginTop: '10px', padding: '10px', backgroundColor: '#eef7f3', borderLeft: '4px solid #2e8060', borderRadius: '4px' }}>
                    <strong style={{ fontSize: '14px', color: '#2e8060', display: 'block', marginBottom: '5px' }}>💬 Рекомендация учителя:</strong>
                    {entry.recommendations.map((rec: any) => (
                      <div key={rec.id} style={{ fontSize: '14px', color: '#333' }}>{rec.text}</div>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}

          <button 
            onClick={() => router.push('/diary/new')}
            style={{
              position: 'fixed', bottom: '80px', right: '20px',
              backgroundColor: '#2e8060', color: 'white',
              width: '60px', height: '60px', borderRadius: '30px',
              border: 'none', boxShadow: '0 4px 10px rgba(0,0,0,0.2)',
              fontSize: '30px', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center',
              zIndex: 999
            }}
          >
            +
          </button>
        </div>
      </div>
    </IonPage>
  );
};