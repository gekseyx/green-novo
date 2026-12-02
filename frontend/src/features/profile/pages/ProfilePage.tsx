import {
  IonButton,
  IonContent,
  IonHeader,
  IonIcon,
  IonItem,
  IonLabel,
  IonList,
  IonPage,
  IonToolbar,
  useIonAlert,
} from "@ionic/react";
import { logOutOutline, personOutline, schoolOutline } from "ionicons/icons";

import { SectionTitle } from "../../../shared/components/SectionTitle";
import { useAuthStore } from "../../../shared/stores/auth";

/**
 * Раздел «Профиль»: идентификатор пользователя и контекст роли — у школьника
 * его классы/группы, у учителя школы с признаком «ответственный».
 */
export function ProfilePage() {
  const user = useAuthStore((state) => state.user);
  const logout = useAuthStore((state) => state.logout);
  const [confirmLogout] = useIonAlert();

  const askLogout = () =>
    void confirmLogout({
      header: "Выход",
      message: "Выйти из системы?",
      buttons: [
        { text: "Отмена", role: "cancel" },
        { text: "Выйти", role: "destructive", handler: logout },
      ],
    });

  return (
    <IonPage>
      <IonHeader>
        <IonToolbar color="primary">
          <SectionTitle title="Профиль" />
        </IonToolbar>
      </IonHeader>
      <IonContent>
        {user && (
          <>
            <IonList inset>
              <IonItem>
                <IonIcon aria-hidden="true" icon={personOutline} color="medium" slot="start" />
                <IonLabel>
                  <h2>{user.username}</h2>
                  <p>{user.role_display}</p>
                </IonLabel>
              </IonItem>
              {user.profile.classes.map((c) => (
                <IonItem key={c.id}>
                  <IonIcon aria-hidden="true" icon={schoolOutline} color="medium" slot="start" />
                  <IonLabel>
                    <h2>{`${c.name} — ${c.school.name}`}</h2>
                    <p>
                      {c.teacher
                        ? `Учитель: ${c.teacher.name ?? c.teacher.username}`
                        : "Учитель не назначен"}
                    </p>
                  </IonLabel>
                </IonItem>
              ))}
              {user.profile.schools.map((s) => (
                <IonItem key={s.id}>
                  <IonIcon aria-hidden="true" icon={schoolOutline} color="medium" slot="start" />
                  <IonLabel>
                    <h2>{s.name}</h2>
                    <p>{s.is_responsible ? "Ответственный учитель школы" : "Школа"}</p>
                  </IonLabel>
                </IonItem>
              ))}
            </IonList>

            <div className="ion-padding">
              <IonButton expand="block" color="danger" onClick={askLogout}>
                <IonIcon aria-hidden="true" icon={logOutOutline} slot="start" />
                Выйти из системы
              </IonButton>
            </div>
          </>
        )}
      </IonContent>
    </IonPage>
  );
}
