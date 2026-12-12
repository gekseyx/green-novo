import {
  IonButton,
  IonContent,
  IonInput,
  IonInputPasswordToggle,
  IonNote,
  IonPage,
  IonSpinner,
} from "@ionic/react";
import { useState, type FormEvent } from "react";
import { Navigate, useSearchParams } from "react-router-dom";

import { BrandMark } from "../../../shared/components/BrandMark";
import { useAuthStore } from "../../../shared/stores/auth";

/** Экран входа. Регистрация учителя — /register/teacher, ученики входят по коду. */
export function LoginPage() {
  const login = useAuthStore((state) => state.login);
  const status = useAuthStore((state) => state.status);

  const [searchParams] = useSearchParams();
  const next = searchParams.get("next");
  const target = next && next.startsWith("/") ? next : "/plants";

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (status === "authed") return <Navigate to={target} replace />;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username, password);
    } catch (err) {
      // Учителю без утверждения сервер отвечает понятным detail (401)
      const detail = (err as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      setError(detail ?? "Неверный логин или пароль");
    } finally {
      setBusy(false);
    }
  };

  return (
    <IonPage>
      <IonContent className="ion-padding">
        <div className="mx-auto flex min-h-full max-w-md min-w-0 flex-col justify-center py-4">
          {/* Полноразмерный логотип над названием (docs/06-brandbook.md п. 1) */}
          <BrandMark text="Платформа ухода за растениями" full />

          <form onSubmit={handleSubmit} className="space-y-3">
            <IonInput
              label="Логин"
              labelPlacement="stacked"
              fill="outline"
              autocomplete="username"
              value={username}
              onIonInput={(event) => setUsername(event.detail.value ?? "")}
            />
            <IonInput
              label="Пароль"
              labelPlacement="stacked"
              fill="outline"
              type="password"
              autocomplete="current-password"
              value={password}
              onIonInput={(event) => setPassword(event.detail.value ?? "")}
            >
              <IonInputPasswordToggle slot="end" color="medium" />
            </IonInput>
            {error && <IonNote color="danger">{error}</IonNote>}
            <IonButton type="submit" expand="block" disabled={busy || !username || !password}>
              {busy ? <IonSpinner name="dots" /> : "Войти"}
            </IonButton>
          </form>

          <IonButton expand="block" fill="outline" routerLink="/map">
            Зелёная карта · без входа
          </IonButton>

          <IonButton expand="block" fill="clear" color="medium" routerLink="/register/teacher">
            Заявка учителя
          </IonButton>

          {import.meta.env.DEV && (
            <p className="mt-6 mb-0 text-center text-xs text-(--ion-color-medium)">
              Демо: S0001 / demo1234 · T0001 / demo1234
            </p>
          )}
        </div>
      </IonContent>
    </IonPage>
  );
}
