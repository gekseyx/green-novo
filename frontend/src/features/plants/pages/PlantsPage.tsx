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
import type { Paginated, Plant } from "../../../shared/api/types";

// TODO(команда 1): карточка растения с фото и паспортом, создание/редактирование.

async function fetchPlants(): Promise<Paginated<Plant>> {
  const { data } = await api.get<Paginated<Plant>>("/plants/");
  return data;
}

export function PlantsPage() {
  const { data, isPending, isError } = useQuery({ queryKey: ["plants"], queryFn: fetchPlants });

  return (
    <IonPage>
      <IonHeader>
        <IonToolbar color="primary">
          <SectionTitle title="Мои растения" />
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
            <IonNote>Не удалось загрузить растения</IonNote>
          </div>
        )}
        {data && (
          <IonList inset>
            {data.results.map((plant) => (
              <IonItem key={plant.id} button detail>
                <IonLabel>
                  <h2>{plant.name}</h2>
                  <p>{plant.species || "Вид не указан"}</p>
                </IonLabel>
              </IonItem>
            ))}
            {data.results.length === 0 && (
              <IonNote className="ion-padding">Пока пусто — добавьте растение.</IonNote>
            )}
          </IonList>
        )}
      </IonContent>
    </IonPage>
  );
}
