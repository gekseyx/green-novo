import {
  IonButton,
  IonContent,
  IonInput,
  IonInputPasswordToggle,
  IonNote,
  IonPage,
  IonSelect,
  IonSelectOption,
  IonSpinner,
} from "@ionic/react";
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { fetchSchoolDirectory, registerTeacher } from "../../../shared/api/auth";
import { BrandMark } from "../../../shared/components/BrandMark";
import type { TeacherRegistrationResult } from "../../../shared/api/types";

/**
 * Публичная форма заявки учителя: email, ФИО, пароль, школа. Учётная запись
 * создаётся «на согласовании» — вход откроется после утверждения модератором.
 */
export function TeacherRegisterPage() {
  const [email, setEmail] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [password, setPassword] = useState("");
  const [schoolId, setSchoolId] = useState<string | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<TeacherRegistrationResult | null>(null);

  const { data: schools } = useQuery({
    queryKey: ["school-directory"],
    queryFn: fetchSchoolDirectory,
  });

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!schoolId) {
      setError("Выберите школу");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setResult(
        await registerTeacher({
          email,
          first_name: firstName,
          last_name: lastName,
          password,
          school_id: schoolId,
        }),
      );
    } catch (err) {
      const detail = (err as { response?: { data?: Record<string, unknown> } }).response?.data;
      const first = detail ? Object.values(detail)[0] : undefined;
      setError(
        (typeof detail?.detail === "string" && detail.detail) ||
          (Array.isArray(first) ? first.join(" ") : undefined) ||
          "Не удалось отправить заявку",
      );
    } finally {
      setBusy(false);
    }
  };

  const renderForm = () => (
    <>
      <BrandMark text="Заявка учителя" />

      <form onSubmit={handleSubmit} className="space-y-3">
        {/* fill="outline" — контролы standalone: внутри ion-item лэйбл обрезается */}
        <IonInput
          label="Email"
          labelPlacement="stacked"
          fill="outline"
          type="email"
          autocomplete="email"
          value={email}
          onIonInput={(event) => setEmail(event.detail.value ?? "")}
        />
        <IonInput
          label="Фамилия"
          labelPlacement="stacked"
          fill="outline"
          value={lastName}
          onIonInput={(event) => setLastName(event.detail.value ?? "")}
        />
        <IonInput
          label="Имя"
          labelPlacement="stacked"
          fill="outline"
          value={firstName}
          onIonInput={(event) => setFirstName(event.detail.value ?? "")}
        />
        <IonSelect
          label="Школа"
          labelPlacement="stacked"
          fill="outline"
          placeholder="Выберите школу"
          value={schoolId}
          onIonChange={(event) => setSchoolId(event.detail.value)}
        >
          {(schools ?? []).map((school) => (
            <IonSelectOption key={school.id} value={school.id}>
              {school.name}
            </IonSelectOption>
          ))}
        </IonSelect>
        <IonInput
          label="Пароль"
          labelPlacement="stacked"
          fill="outline"
          type="password"
          autocomplete="new-password"
          value={password}
          onIonInput={(event) => setPassword(event.detail.value ?? "")}
        >
          <IonInputPasswordToggle slot="end" color="medium" />
        </IonInput>
        {error && <IonNote color="danger">{error}</IonNote>}
        <IonButton
          type="submit"
          expand="block"
          disabled={busy || !email || !firstName || !lastName || !password || !schoolId}
        >
          {busy ? <IonSpinner name="dots" /> : "Отправить заявку"}
        </IonButton>
        <IonNote className="hint">
          Заявку подтвердит администратор или ответственный учитель школы. Вход откроется
          после утверждения.
        </IonNote>
        <IonButton expand="block" fill="clear" color="medium" routerLink="/login">
          Уже есть учётная запись? Войти
        </IonButton>
      </form>
    </>
  );

  const renderResult = () => (
    <>
      <BrandMark text="Заявка отправлена" />
      <IonNote className="ion-padding">
        Ваш код входа — <strong>{result!.username}</strong> ({result!.school_name}). После
        утверждения заявки войдите по коду и паролю.
      </IonNote>
      <div className="ion-padding">
        <IonButton expand="block" fill="outline" color="medium" routerLink="/login">
          Перейти к входу
        </IonButton>
      </div>
    </>
  );

  return (
    <IonPage>
      <IonContent className="ion-padding">
        <div className="mx-auto flex min-h-full max-w-md min-w-0 flex-col justify-center py-4">
          {result ? renderResult() : renderForm()}
        </div>
      </IonContent>
    </IonPage>
  );
}
