import {
  IonButton,
  IonContent,
  IonHeader,
  IonIcon,
  IonItem,
  IonLabel,
  IonList,
  IonNote,
  IonPage,
  IonSpinner,
  IonToolbar,
  useIonAlert,
  useIonToast,
} from "@ionic/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { addOutline } from "ionicons/icons";
import { useIonRouter } from "@ionic/react";

import { createSchool, fetchSchools } from "../../../shared/api/auth";
import type { SchoolListItem } from "../../../shared/api/types";
import { SectionTitle } from "../../../shared/components/SectionTitle";

/**
 * Раздел «Школы»: у администратора — все школы системы, у учителя — школы,
 * за которыми он закреплён. Администратор может добавить школу (SC-02).
 */
export function SchoolsPage() {
  const router = useIonRouter();
  const queryClient = useQueryClient();
  const [confirm] = useIonAlert();
  const [toast] = useIonToast();

  const { data: schools, isPending, isError } = useQuery({
    queryKey: ["schools"],
    queryFn: fetchSchools,
  });

  const createMutation = useMutation({
    mutationFn: (name: string) => createSchool(name),
    onSuccess: (school) => {
      void queryClient.invalidateQueries({ queryKey: ["schools"] });
      void router.push(`/schools/${school.id}`);
    },
    onError: (error) => {
      const detail = (
        error as { response?: { data?: { name?: string[]; detail?: string } } }
      ).response?.data;
      void toast({
        message: detail?.name?.join(" ") ?? detail?.detail ?? "Не удалось создать школу",
        duration: 2500,
        color: "danger",
      });
    },
  });

  const askCreate = () =>
    void confirm({
      header: "Новая школа",
      message: "Название должно быть уникальным.",
      inputs: [{ name: "name", type: "text", placeholder: "Например, Школа №5" }],
      buttons: [
        { text: "Отмена", role: "cancel" },
        {
          text: "Создать",
          handler: (data: Record<string, string>) => {
            if (data.name?.trim()) createMutation.mutate(data.name.trim());
            return false; // не закрывать при пустом вводе
          },
        },
      ],
    });

  return (
    <IonPage>
      <IonHeader>
        <IonToolbar color="primary">
          <SectionTitle title="Школы" />
          <IonButton
            slot="end"
            fill="clear"
            color="light"
            aria-label="Добавить школу"
            onClick={askCreate}
          >
            <IonIcon aria-hidden="true" slot="icon-only" icon={addOutline} />
          </IonButton>
        </IonToolbar>
      </IonHeader>
      <IonContent>
        {isPending && (
          <div className="ion-padding">
            <IonSpinner name="crescent" />
          </div>
        )}
        {isError && <IonNote className="ion-padding">Не удалось загрузить школы</IonNote>}
        {schools && (
          <IonList inset>
            {schools.length === 0 && (
              <IonItem lines="none">
                <IonNote>Школ пока нет</IonNote>
              </IonItem>
            )}
            {schools.map((school: SchoolListItem) => (
              <IonItem key={school.id} button detail routerLink={`/schools/${school.id}`}>
                <IonLabel>
                  <h2>{school.name}</h2>
                  <p>
                    {school.responsible
                      ? `Ответственный: ${school.responsible.name ?? school.responsible.username}`
                      : "Ответственный не назначен"}
                    {" · "}
                    учителей: {school.teachers_count}, классов: {school.classes_count}
                  </p>
                </IonLabel>
              </IonItem>
            ))}
          </IonList>
        )}
      </IonContent>
    </IonPage>
  );
}
