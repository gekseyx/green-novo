import {
  IonApp,
  IonIcon,
  IonLabel,
  IonRouterOutlet,
  IonTabBar,
  IonTabButton,
  IonTabs,
  setupIonicReact,
} from "@ionic/react";
import { IonReactRouter } from "@ionic/react-router";
import { bookOutline, leafOutline, personOutline, waterOutline } from "ionicons/icons";
import { useEffect } from "react";
import { Navigate, Route } from "react-router-dom";

import { LoginPage } from "../features/auth/pages/LoginPage";
import { StudentInvitePage } from "../features/auth/pages/StudentInvitePage";
import { StudentRegisterPage } from "../features/auth/pages/StudentRegisterPage";
import { DiaryPage } from "../features/diary/pages/DiaryPage";
import { PlantsPage } from "../features/plants/pages/PlantsPage";
import { ProfilePage } from "../features/profile/pages/ProfilePage";
import { WateringPage } from "../features/watering/pages/WateringPage";
import { useAuthStore } from "../shared/stores/auth";
import { ProtectedRoute } from "./ProtectedRoute";

// Material (md) — стиль компонентов по умолчанию (docs/06-brandbook.md п. 7):
// без конфига Ionic сам выбирает режим по платформе (на iPhone — iOS-стиль).
setupIonicReact({ mode: "md" });

/**
 * Карта маршрутов + нижние табы (mobile-shell).
 * Модуль подключается: Route внутри IonTabs + IonTabButton. Изменения — PR к владельцу платформы.
 */
export function App() {
  const bootstrap = useAuthStore((state) => state.bootstrap);
  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  return (
    <IonApp>
      <IonReactRouter>
        <IonRouterOutlet>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register/student/:classId" element={<StudentRegisterPage />} />
          <Route
            path="/students/invite"
            element={
              <ProtectedRoute>
                <StudentInvitePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="*"
            element={
              <ProtectedRoute>
                <IonTabs>
                  <IonRouterOutlet>
                    <Route path="/plants" element={<PlantsPage />} />
                    <Route path="/watering" element={<WateringPage />} />
                    <Route path="/diary" element={<DiaryPage />} />
                    <Route path="/profile" element={<ProfilePage />} />
                    <Route path="/" element={<Navigate to="/plants" replace />} />
                  </IonRouterOutlet>

                  <IonTabBar slot="bottom">
                    <IonTabButton tab="plants" href="/plants">
                      <IonIcon aria-hidden="true" icon={leafOutline} />
                      <IonLabel>Растения</IonLabel>
                    </IonTabButton>
                    <IonTabButton tab="watering" href="/watering">
                      <IonIcon aria-hidden="true" icon={waterOutline} />
                      <IonLabel>Полив</IonLabel>
                    </IonTabButton>
                    <IonTabButton tab="diary" href="/diary">
                      <IonIcon aria-hidden="true" icon={bookOutline} />
                      <IonLabel>Дневник</IonLabel>
                    </IonTabButton>
                    <IonTabButton tab="profile" href="/profile">
                      <IonIcon aria-hidden="true" icon={personOutline} />
                      <IonLabel>Профиль</IonLabel>
                    </IonTabButton>
                  </IonTabBar>
                </IonTabs>
              </ProtectedRoute>
            }
          />
        </IonRouterOutlet>
      </IonReactRouter>
    </IonApp>
  );
}
