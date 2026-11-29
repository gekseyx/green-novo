import {
  IonButton,
  IonContent,
  IonInput,
  IonNote,
  IonPage,
  IonSpinner,
} from "@ionic/react";
import { useState, type FormEvent } from "react";
import { Redirect } from "react-router-dom";

import { useAuthStore } from "../../../shared/stores/auth";

/** Экран входа. Регистрация появится вместе с расширением блока auth. */
export function LoginPage() {
  const login = useAuthStore((state) => state.login);
  const status = useAuthStore((state) => state.status);

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (status === "authed") return <Redirect to="/plants" />;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username, password);
    } catch {
      setError("Неверный логин или пароль");
    } finally {
      setBusy(false);
    }
  };

  return (
    <IonPage>
      <IonContent className="ion-padding">
        <div className="mx-auto flex h-full max-w-md flex-col justify-center">
          <h1 className="mb-1 text-2xl font-bold text-green-700">Green Novo</h1>
          <p className="mb-8 text-sm text-zinc-500">Платформа ухода за растениями</p>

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
            />
            {error && <IonNote color="danger">{error}</IonNote>}
            <IonButton type="submit" expand="block" disabled={busy || !username || !password}>
              {busy ? <IonSpinner name="dots" /> : "Войти"}
            </IonButton>
          </form>

          <p className="mt-6 text-center text-xs text-zinc-400">Демо: S0001 / demo1234</p>
        </div>
      </IonContent>
    </IonPage>
  );
}
