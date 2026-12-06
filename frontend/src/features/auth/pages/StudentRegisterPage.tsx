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
import { useIonRouter, useIonToast } from "@ionic/react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";

import {
  fetchRegistrationClass,
  joinClass,
  registerStudent,
} from "../../../shared/api/auth";
import { BrandMark } from "../../../shared/components/BrandMark";
import { useAuthStore } from "../../../shared/stores/auth";
import type { StudentRegistrationResult } from "../../../shared/api/types";

/**
 * Публичная страница ссылки класса (SC-05, SC-06): анонимному — форма
 * регистрации с предзаполненными школой и классом, авторизованному ученику —
 * окно подтверждения подключения, остальным ролям — отказ.
 */
export function StudentRegisterPage() {
  const { inviteUuid } = useParams<{ inviteUuid: string }>();
  const router = useIonRouter();
  const [toast] = useIonToast();
  const status = useAuthStore((state) => state.status);
  const user = useAuthStore((state) => state.user);

  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<StudentRegistrationResult | null>(null);

  const { data: schoolClass, isPending, isError } = useQuery({
    queryKey: ["registration-class", inviteUuid],
    queryFn: () => fetchRegistrationClass(inviteUuid!),
    enabled: Boolean(inviteUuid),
    retry: false,
  });

  const joinMutation = useMutation({
    mutationFn: () => joinClass(inviteUuid!),
    onSuccess: (joined) =>
      void toast({
        message:
          joined.status === "already"
            ? "Вы уже подключены к классу"
            : `Вы подключены к классу ${joined.class_name}`,
        duration: 2500,
        color: "primary",
      }),
    onError: () =>
      void toast({ message: "Не удалось подключиться", duration: 2500, color: "danger" }),
  });

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setResult(await registerStudent(inviteUuid!, password));
    } catch (err) {
      const detail = (
        err as { response?: { data?: { password?: string[]; detail?: string; invite_uuid?: string[] } } }
      ).response?.data;
      setError(
        detail?.password?.join(" ") ??
          detail?.invite_uuid?.join(" ") ??
          detail?.detail ??
          "Не удалось создать учётную запись",
      );
    } finally {
      setBusy(false);
    }
  };

  const classInfo = schoolClass && (
    <IonList inset>
      <IonItem>
        <IonLabel>
          <h2>{schoolClass.school_name}</h2>
          <p>Школа</p>
        </IonLabel>
      </IonItem>
      <IonItem>
        <IonLabel>
          <h2>{schoolClass.class_name}</h2>
          <p>Класс/группа</p>
        </IonLabel>
      </IonItem>
    </IonList>
  );

  const renderForm = () => (
    <>
      <BrandMark text="Создание учётной записи ученика" />
      {isPending && <IonSpinner name="crescent" />}
      {isError && <IonNote color="danger">Ссылка недействительна или класс заархивирован.</IonNote>}
      {schoolClass && (
        <form onSubmit={handleSubmit} className="space-y-3">
          {classInfo}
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
          <IonButton
            expand="block"
            fill="clear"
            color="medium"
            routerLink={`/login?next=${encodeURIComponent(window.location.pathname)}`}
          >
            Уже есть учётная запись? Войти
          </IonButton>
        </form>
      )}
    </>
  );

  const renderResult = () => (
    <>
      <BrandMark text="Учётная запись создана" />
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

  // Авторизованный пользователь: ученику — подтверждение подключения, остальным — отказ
  const renderJoin = () => {
    if (user?.role !== "student") {
      return (
        <>
          <BrandMark text="Ссылка класса" />
          {classInfo}
          <IonNote className="ion-padding">Ссылка предназначена для учеников.</IonNote>
          <div className="ion-padding">
            <IonButton expand="block" fill="outline" onClick={() => router.push("/plants", "root")}>
              Перейти в приложение
            </IonButton>
          </div>
        </>
      );
    }
    const joined = joinMutation.data;
    return (
      <>
        <BrandMark text="Подключение к классу" />
        {classInfo}
        {joined ? (
          <>
            <IonNote className="ion-padding">
              {joined.status === "already"
                ? "Вы уже подключены к этому классу."
                : "Вы подключены к классу. Класс появится в вашем профиле."}
            </IonNote>
            <div className="ion-padding">
              <IonButton expand="block" onClick={() => router.push("/plants", "root")}>
                Перейти в приложение
              </IonButton>
            </div>
          </>
        ) : (
          <div className="ion-padding">
            <IonNote className="ion-padding">
              Вы действительно хотите подключиться к классу «{schoolClass?.class_name}»?
            </IonNote>
            <IonButton
              expand="block"
              disabled={joinMutation.isPending || !schoolClass}
              onClick={() => joinMutation.mutate()}
            >
              {joinMutation.isPending ? <IonSpinner name="dots" /> : "Да, подключиться"}
            </IonButton>
            <IonButton
              expand="block"
              fill="outline"
              color="medium"
              onClick={() => router.push("/plants", "root")}
            >
              Отмена
            </IonButton>
          </div>
        )}
      </>
    );
  };

  return (
    <IonPage>
      <IonContent className="ion-padding">
        <div className="mx-auto flex h-full max-w-md flex-col justify-center">
          {status === "loading" && <IonSpinner name="crescent" className="ion-margin-auto" />}
          {status === "guest" && (result ? renderResult() : renderForm())}
          {status === "authed" && renderJoin()}
        </div>
      </IonContent>
    </IonPage>
  );
}
