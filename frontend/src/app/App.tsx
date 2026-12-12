import {
  IonApp,
  IonBadge,
  IonIcon,
  IonLabel,
  IonRouterOutlet,
  IonTabBar,
  IonTabButton,
  IonTabs,
  setupIonicReact,
} from "@ionic/react";
import { IonReactRouter } from "@ionic/react-router";
import { bookOutline, leafOutline, peopleOutline, personOutline, schoolOutline, waterOutline } from "ionicons/icons";
import { useEffect, useState } from "react";
import { matchPath, Navigate, Route, useLocation } from "react-router-dom";

import { LoginPage } from "../features/auth/pages/LoginPage";
import { SchoolDetailPage } from "../features/auth/pages/SchoolDetailPage";
import { SchoolsPage } from "../features/auth/pages/SchoolsPage";
import { StudentRegisterPage } from "../features/auth/pages/StudentRegisterPage";
import { TeacherDetailPage } from "../features/auth/pages/TeacherDetailPage";
import { TeacherRegisterPage } from "../features/auth/pages/TeacherRegisterPage";
import { TeachersPage } from "../features/auth/pages/TeachersPage";
import { DiaryPage } from "../features/diary/pages/DiaryPage";
import { DiaryFormPage } from "../features/diary/pages/DiaryFormPage";
import { TeacherJournalPage } from "../features/diary/pages/TeacherJournalPage";
import { PlantDetailPage } from "../features/plants/pages/PlantDetailPage";
import { PlantFormPage } from "../features/plants/pages/PlantFormPage";
import { PlantsPage } from "../features/plants/pages/PlantsPage";
import { PublicMapPage } from "../features/plants/pages/PublicMapPage";
import { PublicPlantPage } from "../features/plants/pages/PublicPlantPage";
import { PlantRequestFormPage } from "../features/plants/pages/PlantRequestFormPage";
import { PlantRequestsPage } from "../features/plants/pages/PlantRequestsPage";
import { ProfilePage } from "../features/profile/pages/ProfilePage";
import { LiveWateringPage } from "../features/watering/pages/LiveWateringPage";
import { useSchedules } from "../features/watering/useSchedules";
import { useAuthStore } from "../shared/stores/auth";
import { ProtectedRoute, StaffRoute } from "./ProtectedRoute";

// Material (md) — стиль компонентов по умолчанию (docs/06-brandbook.md п. 7):
// без конфига Ionic сам выбирает режим по платформе (на iPhone — iOS-стиль).
setupIonicReact({ mode: "md" });

// Маршруты верхнего уровня вне кабинета (IonTabs). Держать синхронно со списком
// Route перед catchall "*" ниже: IonRouterOutlet не размонтирует покинутые
// страницы, а держит их в стеке для жеста «назад». Поэтому у авторизованного
// пользователя, пришедшего из кабинета, IonTabs продолжает рендериться в фоне
// вместе с публичной страницей — и catchall табов без этого списка перехватывал
// бы /map и прочие внешние пути, отбрасывая пользователя на /plants. Публичная
// страница размонтировалась на полпути, а браузер отменял её in-flight запросы
// (в Firefox — NS_BINDING_ABORTED у GET /api/v1/plants/map/).
const nonTabRoutePatterns = [
  "/map",
  "/public/plants/:id",
  "/login",
  "/register/teacher",
  "/register/student/:inviteUuid",
];

/**
 * Запасной маршрут кабинета: неизвестный внутренний путь → /plants.
 * Внешние (публичные) пути не перехватываем — см. комментарий выше.
 */
function TabsCatchallRedirect() {
  const { pathname } = useLocation();
  if (nonTabRoutePatterns.some((pattern) => matchPath(pattern, pathname))) return null;
  return <Navigate to="/plants" replace />;
}

export function App() {
  const [wateringTabPress, setWateringTabPress] = useState(0);
  const bootstrap = useAuthStore((state) => state.bootstrap);
  const user = useAuthStore((state) => state.user);
  const schedules = useSchedules();
  const wateringToday = schedules.data?.filter((item) => item.status === "watering_today").length ?? 0;
  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  const isStaff = user?.role === "teacher" || user?.role === "admin";

  return (
    <IonApp>
      <IonReactRouter>
        <IonRouterOutlet>
          <Route path="/map" element={<PublicMapPage />} />
          <Route path="/public/plants/:id" element={<PublicPlantPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register/teacher" element={<TeacherRegisterPage />} />
          <Route path="/register/student/:inviteUuid" element={<StudentRegisterPage />} />
          <Route
            path="*"
            element={
              <ProtectedRoute>
                <IonTabs>
                  <IonRouterOutlet>
                    <Route path="/plants" element={<PlantsPage />} />
                    <Route path="/plants/new" element={<PlantFormPage />} />
                    <Route path="/plants/requests" element={<PlantRequestsPage />} />
                    <Route path="/plants/requests/new" element={<PlantRequestFormPage />} />
                    <Route path="/plants/:id/edit" element={<PlantFormPage />} />
                    <Route path="/plants/:id" element={<PlantDetailPage />} />
                    
                    {/* Маршрут полива (от команды 2) */}
                    <Route path="/watering" element={<LiveWateringPage tabPress={wateringTabPress} />} />
                    
                    {/* АВТОМАТИЧЕСКИЙ РОУТИНГ ДЛЯ ДНЕВНИКА (от команды 4) */}
                    <Route path="/diary" element={isStaff ? <TeacherJournalPage /> : <DiaryPage />} />
                    <Route path="/diary/new" element={isStaff ? <TeacherJournalPage /> : <DiaryFormPage />} />
                    <Route path="/diary/teacher" element={isStaff ? <TeacherJournalPage /> : <DiaryPage />} />

                    <Route path="/teachers" element={<StaffRoute><TeachersPage /></StaffRoute>} />
                    <Route path="/teachers/:id" element={<StaffRoute><TeacherDetailPage /></StaffRoute>} />
                    <Route path="/schools" element={<StaffRoute><SchoolsPage /></StaffRoute>} />
                    <Route path="/schools/:id" element={<StaffRoute><SchoolDetailPage /></StaffRoute>} />
                    <Route path="/profile" element={<ProfilePage />} />
                    <Route path="/" element={<Navigate to="/plants" replace />} />
                    <Route path="*" element={<TabsCatchallRedirect />} />
                  </IonRouterOutlet>

                  <IonTabBar slot="bottom">
                    <IonTabButton tab="plants" href="/plants">
                      <IonIcon aria-hidden="true" icon={leafOutline} />
                      <IonLabel>Растения</IonLabel>
                    </IonTabButton>
                    <IonTabButton tab="watering" href="/watering" onClick={() => setWateringTabPress((count) => count + 1)}>
                      <IonIcon aria-hidden="true" icon={waterOutline} />
                      <IonLabel>Полив</IonLabel>
                      {wateringToday > 0 && <IonBadge color="danger">{wateringToday}</IonBadge>}
                    </IonTabButton>
                    <IonTabButton tab="diary" href="/diary">
                      <IonIcon aria-hidden="true" icon={bookOutline} />
                      <IonLabel>Дневник</IonLabel>
                    </IonTabButton>
                    {isStaff && (
                      <IonTabButton tab="teachers" href="/teachers">
                        <IonIcon aria-hidden="true" icon={peopleOutline} />
                        <IonLabel>Учителя</IonLabel>
                      </IonTabButton>
                    )}
                    {isStaff && (
                      <IonTabButton tab="schools" href="/schools">
                        <IonIcon aria-hidden="true" icon={schoolOutline} />
                        <IonLabel>Школы</IonLabel>
                      </IonTabButton>
                    )}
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
