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
import type { Paginated, WateringSchedule } from "../../../shared/api/types";

// TODO(команда 2): планирование полива с учётом погоды, создание расписаний.

async function fetchSchedules(): Promise<Paginated<WateringSchedule>> {
  const { data } = await api.get<Paginated<WateringSchedule>>("/watering/schedules/");
  return data;
}

export function WateringPage() {
  const { data, isPending, isError } = useQuery({
    queryKey: ["watering-schedules"],
    queryFn: fetchSchedules,
  });

  return (
    <IonPage>
      <IonHeader>
        <IonToolbar color="primary">
          <SectionTitle title="Расписания полива" />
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
            <IonNote>Не удалось загрузить расписания</IonNote>
          </div>
        )}
        {data && (
          <IonList inset>
            {data.results.map((schedule) => (
              <IonItem key={schedule.id} button detail>
                <IonLabel>
                  <h2>{schedule.plant_name}</h2>
                  <p>Каждые {schedule.interval_days} дн.</p>
                </IonLabel>
              </IonItem>
            ))}
            {data.results.length === 0 && (
              <IonNote className="ion-padding">Расписаний пока нет.</IonNote>
            )}
          </IonList>
        )}
      </IonContent>
    </IonPage>
  );
}
