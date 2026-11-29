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
import { bookOutline, leafOutline, waterOutline } from "ionicons/icons";
import { useEffect } from "react";
import { Redirect, Route } from "react-router-dom";

import { LoginPage } from "../features/auth/pages/LoginPage";
import { DiaryPage } from "../features/diary/pages/DiaryPage";
import { PlantsPage } from "../features/plants/pages/PlantsPage";
import { WateringPage } from "../features/watering/pages/WateringPage";
import { useAuthStore } from "../shared/stores/auth";
import { ProtectedRoute } from "./ProtectedRoute";

setupIonicReact();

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
          <Route exact path="/login" component={LoginPage} />
          <Route
            render={() => (
              <ProtectedRoute>
                <IonTabs>
                  <IonRouterOutlet>
                    <Route exact path="/plants" component={PlantsPage} />
                    <Route exact path="/watering" component={WateringPage} />
                    <Route exact path="/diary" component={DiaryPage} />
                    <Route exact path="/" render={() => <Redirect to="/plants" />} />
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
                  </IonTabBar>
                </IonTabs>
              </ProtectedRoute>
            )}
          />
        </IonRouterOutlet>
      </IonReactRouter>
    </IonApp>
  );
}
