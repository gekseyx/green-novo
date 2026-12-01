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
  useIonRouter,
} from "@ionic/react";
import { logOutOutline, personAddOutline, personOutline, schoolOutline } from "ionicons/icons";

import { SectionTitle } from "../../../shared/components/SectionTitle";
import { useAuthStore } from "../../../shared/stores/auth";

// TODO(команда платформы): привязка бота Max (код /auth/bot/link-code/) размещается здесь.

/**
 * Раздел «Профиль»: идентификатор пользователя, школа, класс (у школьника),
 * ответственный учитель, у учителей — форма регистрации учеников и выход.
 */
export function ProfilePage() {
  const user = useAuthStore((state) => state.user);
  const logout = useAuthStore((state) => state.logout);
  const router = useIonRouter();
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
              {user.profile.school && (
                <IonItem>
                  <IonIcon aria-hidden="true" icon={schoolOutline} color="medium" slot="start" />
                  <IonLabel>
                    <h2>{user.profile.school}</h2>
                    <p>Школа</p>
                  </IonLabel>
                </IonItem>
              )}
              {user.profile.school_class && (
                <IonItem>
                  <IonLabel>
                    <h2>{user.profile.school_class}</h2>
                    <p>Класс</p>
                  </IonLabel>
                </IonItem>
              )}
              {user.profile.responsible && (
                <IonItem>
                  <IonLabel>
                    <h2>{user.profile.responsible.name ?? user.profile.responsible.username}</h2>
                    <p>
                      Ответственный учитель
                      {user.profile.responsible.name && ` (${user.profile.responsible.username})`}
                    </p>
                  </IonLabel>
                </IonItem>
              )}
              {user.role === "teacher" && (
                <IonItem button detail onClick={() => router.push("/students/invite")}>
                  <IonIcon aria-hidden="true" icon={personAddOutline} color="medium" slot="start" />
                  <IonLabel>
                    <h2>Регистрация учеников</h2>
                    <p>Ссылка и QR-код для класса</p>
                  </IonLabel>
                </IonItem>
              )}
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
