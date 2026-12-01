import {
  IonContent,
  IonHeader,
  IonItem,
  IonLabel,
  IonList,
  IonNote,
  IonPage,
  IonSpinner,
  IonToolbar,
} from "@ionic/react";
import { useQuery } from "@tanstack/react-query";

import { api } from "../../../shared/api/client";
import { SectionTitle } from "../../../shared/components/SectionTitle";
import type { DiaryEntry, Paginated } from "../../../shared/api/types";

// TODO(команда 3): лента наблюдений, фото, метрики роста.

async function fetchEntries(): Promise<Paginated<DiaryEntry>> {
  const { data } = await api.get<Paginated<DiaryEntry>>("/diary/entries/");
  return data;
}

export function DiaryPage() {
  const { data, isPending, isError } = useQuery({ queryKey: ["diary-entries"], queryFn: fetchEntries });

  return (
    <IonPage>
      <IonHeader>
        <IonToolbar color="primary">
          <SectionTitle title="Дневник наблюдений" />
        </IonToolbar>
      </IonHeader>
      <IonContent>
        {isPending && (
          <div className="ion-padding">
            <IonSpinner name="crescent" />
          </div>
        )}
        {isError && (
          <div className="ion-padding">
            <IonNote>Не удалось загрузить дневник</IonNote>
          </div>
        )}
        {data && (
          <IonList inset>
            {data.results.map((entry) => (
              <IonItem key={entry.id}>
                <IonLabel>
                  <h2>{entry.plant_name}</h2>
                  <p>{entry.text}</p>
                  <p>{new Date(entry.created_at).toLocaleString("ru-RU")}</p>
                </IonLabel>
              </IonItem>
            ))}
            {data.results.length === 0 && (
              <IonNote className="ion-padding">Записей пока нет.</IonNote>
            )}
          </IonList>
        )}
      </IonContent>
    </IonPage>
  );
}
