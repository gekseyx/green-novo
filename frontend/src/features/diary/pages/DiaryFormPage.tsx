import React, { useState, useEffect } from 'react';
import { IonPage, useIonRouter } from '@ionic/react'; // <-- Обязательно IonPage
import { diaryApi } from '../api';

// build: K7D4B7

export const DiaryFormPage = () => {
  const router = useIonRouter(); // <-- Для кнопки "Назад"
  
  const [plants, setPlants] = useState<any[]>([]);
  const [careTypes, setCareTypes] = useState<any[]>([]);
  const [fertilizers, setFertilizers] = useState<any[]>([]);
  const [phenophases, setPhenophases] = useState<any[]>([]);
  
  const [selectedPlant, setSelectedPlant] = useState<string>('');
  const [entryKind, setEntryKind] = useState<string>('observation');
  const [careType, setCareType] = useState<string>('');
  const [fertilizer, setFertilizer] = useState<string>('');
  const [phenophase, setPhenophase] = useState<string>('');
  const [comment, setComment] = useState('');
  const [eventDate, setEventDate] = useState(new Date().toISOString().split('T')[0]);
  const [hasProblem, setHasProblem] = useState(false);
  const [problemType, setProblemType] = useState('');
  
  const [uploadingPhoto, setUploadingPhoto] = useState(false);
  const [uploadedPhotoKey, setUploadedPhotoKey] = useState<string | null>(null);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [plantsData, careTypesData, fertData, phenophasesData] = await Promise.all([
          diaryApi.getPlants(),
          diaryApi.getCareTypes(),
          diaryApi.getFertilizers(),
          diaryApi.getPhenophases()
        ]);
        setPlants(plantsData);
        setCareTypes(careTypesData);
        setFertilizers(fertData);
        setPhenophases(phenophasesData);
        
        if (plantsData.length > 0) setSelectedPlant(plantsData[0].id.toString());
        if (careTypesData.length > 0) setCareType(careTypesData[0].id.toString());
        if (fertData.length > 0) setFertilizer(fertData[0].id.toString());
        if (phenophasesData.length > 0) setPhenophase(phenophasesData[0].id.toString());
      } catch (err) {
        console.error(err);
      }
    };
    fetchData();
  }, []);

  const handlePhotoChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingPhoto(true);
    try {
      const result = await diaryApi.uploadPhoto(file);
      setUploadedPhotoKey(result.file_key);
    } catch (err: any) {
      alert('Ошибка загрузки фото: ' + err.message);
    } finally {
      setUploadingPhoto(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPlant) return alert("Выберите растение!");

    const payload: any = {
      plant: Number(selectedPlant),
      entry_kind: entryKind,
      event_date: eventDate,
      comment: comment,
      has_problem: hasProblem,
      problem_type: problemType,
    };

    if (entryKind === 'care') {
      payload.care_type = Number(careType);
      if (fertilizer) payload.fertilizer = Number(fertilizer);
    }
    if (entryKind === 'phenophase') payload.phenophase = Number(phenophase);

    if (uploadedPhotoKey) {
      payload.photos = [{ file_key: uploadedPhotoKey, preview_key: uploadedPhotoKey }];
    }

    try {
      await diaryApi.createEntry(payload);
      // Возвращаемся назад в ленту. router.goBack() лучше, чем push('/diary')
      router.push('/diary', 'back', 'pop'); 
    } catch (err: any) {
      alert('Ошибка при сохранении: ' + err.message);
    }
  };

  return (
    <IonPage>
      <div style={{ padding: '20px', height: '100vh', overflowY: 'auto', backgroundColor: '#f5f5f5', boxSizing: 'border-box' }}>
        <div style={{ maxWidth: '800px', margin: '0 auto', fontFamily: 'sans-serif' }}>
          
          <button onClick={() => router.push('/diary', 'back', 'pop')} style={{ marginBottom: '15px', background: 'none', border: 'none', color: '#2e8060', cursor: 'pointer', fontSize: '16px', fontWeight: 'bold' }}>
            ← Назад к ленте
          </button>

          <form onSubmit={handleSubmit} style={{ padding: '15px', border: '1px solid #ddd', borderRadius: '8px', backgroundColor: 'white' }}>
            <h3 style={{ marginTop: 0, color: '#2e8060' }}>Новая запись</h3>
            
            <div style={{ marginBottom: '10px', display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
              <input type="date" value={eventDate} onChange={(e) => setEventDate(e.target.value)} style={{ padding: '8px', borderRadius: '4px', border: '1px solid #ccc' }} />
              <select value={selectedPlant} onChange={(e) => setSelectedPlant(e.target.value)} style={{ padding: '8px', borderRadius: '4px', border: '1px solid #ccc', flexGrow: 1 }}>
                {plants.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </div>

            <div style={{ marginBottom: '10px' }}>
              <label style={{ marginRight: '10px' }}>Тип записи: </label>
              <select value={entryKind} onChange={(e) => setEntryKind(e.target.value)} style={{ padding: '8px', borderRadius: '4px', border: '1px solid #ccc' }}>
                <option value="observation">👁 Наблюдение</option>
                <option value="care">🛠 Уход</option>
                <option value="phenophase">🌸 Смена фенофазы</option>
              </select>
            </div>

            {entryKind === 'care' && (
              <div style={{ marginBottom: '10px', padding: '10px', backgroundColor: '#f0f0f0', borderRadius: '4px' }}>
                <div style={{ marginBottom: '10px' }}>
                  <label>Тип ухода: </label>
                  <select value={careType} onChange={(e) => setCareType(e.target.value)} style={{ padding: '8px', marginRight: '15px' }}>
                    {careTypes.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </select>
                </div>
                <div style={{ marginBottom: '10px' }}>
                  <label>Удобрение (опционально): </label>
                  <select value={fertilizer} onChange={(e) => setFertilizer(e.target.value)} style={{ padding: '8px', marginRight: '15px' }}>
                    <option value="">Без удобрения</option>
                    {fertilizers.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
                  </select>
                </div>
                <div>
                  <label>Фото (обязательно): </label>
                  <input id="photo-input" type="file" accept="image/*" onChange={handlePhotoChange} disabled={uploadingPhoto} />
                  {uploadingPhoto && <span style={{ marginLeft: '10px', color: '#2e8060' }}>Загрузка...</span>}
                  {uploadedPhotoKey && <span style={{ marginLeft: '10px', color: 'green' }}>✅ Загружено</span>}
                </div>
              </div>
            )}

            {entryKind === 'phenophase' && (
              <div style={{ marginBottom: '10px', padding: '10px', backgroundColor: '#f0f0f0', borderRadius: '4px' }}>
                <label>Новая фенофаза: </label>
                <select value={phenophase} onChange={(e) => setPhenophase(e.target.value)} style={{ padding: '8px' }}>
                  {phenophases.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select>
              </div>
            )}

            <div style={{ marginBottom: '10px', padding: '10px', backgroundColor: hasProblem ? '#ffebee' : 'transparent', borderRadius: '4px' }}>
              <label style={{ display: 'flex', alignItems: 'center', cursor: 'pointer' }}>
                <input type="checkbox" checked={hasProblem} onChange={(e) => setHasProblem(e.target.checked)} style={{ marginRight: '8px' }} />
                ⚠️ Есть проблема с растением?
              </label>
              {hasProblem && (
                <input type="text" placeholder="Опишите проблему" value={problemType} onChange={(e) => setProblemType(e.target.value)} style={{ width: '100%', marginTop: '10px', padding: '8px', border: '1px solid #ccc', borderRadius: '4px' }} />
              )}
            </div>

            <div style={{ marginBottom: '10px' }}>
              <textarea placeholder="Текстовый комментарий..." value={comment} onChange={(e) => setComment(e.target.value)} required style={{ width: '100%', padding: '8px', minHeight: '60px', borderRadius: '4px', border: '1px solid #ccc' }} />
            </div>

            <button type="submit" disabled={uploadingPhoto} style={{ backgroundColor: '#2e8060', color: 'white', padding: '10px 20px', border: 'none', borderRadius: '4px', cursor: 'pointer', fontWeight: 'bold', width: '100%' }}>
              Сохранить запись
            </button>
          </form>
        </div>
      </div>
    </IonPage>
  );
};