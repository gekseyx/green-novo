import {
  IonButton,
  IonContent,
  IonInput,
  IonInputPasswordToggle,
  IonItem,
  IonLabel,
  IonList,
  IonNote,
  IonPage,
  IonSpinner,
} from "@ionic/react";
import { useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";

import {
  fetchRegistrationClass,
  registerStudent,
} from "../../../shared/api/auth";
import type { StudentRegistrationResult } from "../../../shared/api/types";

async function loadClass(classId: string) {
  return fetchRegistrationClass(classId);
}

/**
 * Публичная форма ученика (переход по ссылке класса): класс показан
 * в неизменяемом поле, ученик задаёт пароль — создаётся учётная запись
 * и отображается код входа вида S0000.
 */
export function StudentRegisterPage() {
  const { classId } = useParams<{ classId: string }>();

  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<StudentRegistrationResult | null>(null);

  const { data: schoolClass, isPending, isError } = useQuery({
    queryKey: ["registration-class", classId],
    queryFn: () => loadClass(classId!),
    enabled: Boolean(classId),
    retry: false,
  });

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setResult(await registerStudent(classId!, password));
    } catch (err) {
      const detail =
        (err as { response?: { data?: { password?: string[]; detail?: string; class_id?: string[] } } })
          .response?.data;
      setError(
        detail?.password?.join(" ") ??
          detail?.class_id?.join(" ") ??
          detail?.detail ??
          "Не удалось создать учётную запись",
      );
    } finally {
      setBusy(false);
    }
  };

  const renderForm = () => (
    <>
      <h1 className="mt-0 mb-1 text-2xl font-bold text-(--ion-color-primary)">Школьный сад</h1>
      <p className="mb-8 text-sm text-(--ion-color-step-700)">
        Создание учётной записи ученика
      </p>

      {isPending && <IonSpinner name="crescent" />}
      {isError && <IonNote color="danger">Ссылка недействительна или класс заархивирован.</IonNote>}

      {schoolClass && (
        <form onSubmit={handleSubmit} className="space-y-3">
          <IonInput
            label="Школа"
            labelPlacement="stacked"
            fill="outline"
            readonly
            value={schoolClass.school_name}
          />
          <IonInput
            label="Класс"
            labelPlacement="stacked"
            fill="outline"
            readonly
            value={schoolClass.class_name}
          />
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
          <IonButton type="submit" expand="block" disabled={busy || !password}>
            {busy ? <IonSpinner name="dots" /> : "Создать учётную запись"}
          </IonButton>
          <IonNote className="hint">
            Ваш код и пароль — вход на экране входа приложения.
          </IonNote>
        </form>
      )}
    </>
  );

  const renderResult = () => (
    <>
      <h1 className="mt-0 mb-1 text-2xl font-bold text-(--ion-color-primary)">Школьный сад</h1>
      <p className="mb-8 text-sm text-(--ion-color-step-700)">
        Учётная запись создана
      </p>
      <IonList inset>
        <IonItem>
          <IonLabel>
            <p>Ваш код для входа</p>
            <h2 className="code">{result!.username}</h2>
          </IonLabel>
        </IonItem>
        <IonItem>
          <IonLabel>
            <h2>{result!.school_name}</h2>
            <p>{result!.class_name}</p>
          </IonLabel>
        </IonItem>
      </IonList>
      <div className="ion-padding">
        <IonButton expand="block" routerLink="/login" fill="outline" color="medium">
          Перейти к входу
        </IonButton>
        <IonNote className="hint">
          Назовите свой код {result!.username} учителю — так он поймёт, что вы в системе.
        </IonNote>
      </div>
    </>
  );

  return (
    <IonPage>
      <IonContent className="ion-padding">
        <div className="mx-auto flex h-full max-w-md flex-col justify-center">
          {result ? renderResult() : renderForm()}
        </div>
      </IonContent>
    </IonPage>
  );
}
