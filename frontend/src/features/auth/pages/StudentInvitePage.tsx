import {
  IonBackButton,
  IonButton,
  IonButtons,
  IonContent,
  IonHeader,
  IonIcon,
  IonInput,
  IonItem,
  IonList,
  IonNote,
  IonPage,
  IonSelect,
  IonSelectOption,
  IonSpinner,
  IonTitle,
  IonToolbar,
  useIonToast,
} from "@ionic/react";
import QRCode from "qrcode";
import { copyOutline, shareSocialOutline } from "ionicons/icons";
import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { fetchTeacherClasses } from "../../../shared/api/auth";
import type { TeacherClass } from "../../../shared/api/types";
import { useAuthStore } from "../../../shared/stores/auth";

// TODO(команда бота): отправка ссылки ученикам напрямую через бота Max.

function buildInviteLink(classId: string): string {
  // Ссылка регистрации строится от UUID класса (unguessable), см. модель SchoolClass.
  return `${window.location.origin}/register/student/${classId}`;
}

/**
 * Форма учителя: выбор класса → ссылка регистрации учеников (QR + шеринг в Max).
 * Доступна учителям; вход с профиля.
 */
export function StudentInvitePage() {
  const user = useAuthStore((state) => state.user);
  const [selectedId, setSelectedId] = useState<string | undefined>(undefined);
  const [qr, setQr] = useState<string | null>(null);
  const [toast] = useIonToast();

  const { data: classes, isPending, isError } = useQuery({
    queryKey: ["teacher-classes"],
    queryFn: fetchTeacherClasses,
    enabled: user?.role === "teacher",
  });

  const selected = useMemo(
    () => classes?.find((c) => c.id === selectedId) ?? null,
    [classes, selectedId],
  );
  const link = selected ? buildInviteLink(selected.id) : "";

  useEffect(() => {
    if (!selected) {
      setQr(null);
      return;
    }
    QRCode.toDataURL(buildInviteLink(selected.id), { margin: 1, width: 240 })
      .then(setQr)
      .catch(() => setQr(null));
  }, [selected]);

  const copyLink = async () => {
    await navigator.clipboard.writeText(link);
    void toast({ message: "Ссылка скопирована", duration: 2000, color: "primary" });
  };

  const shareLink = async () => {
    // Шеринг средствами устройства: в списке будет Max, если он установлен.
    if (navigator.share) {
      try {
        await navigator.share({ title: "Укоренись в Новороссийске — регистрация ученика", url: link });
        return;
      } catch {
        return; // пользователь закрыл шит
      }
    }
    await navigator.clipboard.writeText(link);
    void toast({
      message: "Ссылка скопирована — вставьте её в чат Max",
      duration: 2500,
      color: "primary",
    });
  };

  return (
    <IonPage>
      <IonHeader>
        <IonToolbar color="primary">
          <IonButtons slot="start">
            <IonBackButton defaultHref="/profile" />
          </IonButtons>
          <IonTitle>Регистрация учеников</IonTitle>
        </IonToolbar>
      </IonHeader>
      <IonContent>
        {isPending && (
          <div className="ion-padding">
            <IonSpinner name="crescent" />
          </div>
        )}
        {isError && <IonNote className="ion-padding">Не удалось загрузить классы</IonNote>}
        {user && user.role !== "teacher" && (
          <IonNote className="ion-padding">Форма доступна только учителям.</IonNote>
        )}
        {classes && (
          <>
            <IonList inset>
              <IonItem>
                <IonSelect
                  label="Класс"
                  labelPlacement="stacked"
                  fill="outline"
                  placeholder="Выберите класс"
                  value={selectedId}
                  onIonChange={(event) => setSelectedId(event.detail.value)}
                >
                  {classes.map((c: TeacherClass) => (
                    <IonSelectOption key={c.id} value={c.id}>
                      {c.name} ({c.school_name})
                    </IonSelectOption>
                  ))}
                </IonSelect>
              </IonItem>
            </IonList>

            {selected && (
              <>
                <IonList inset>
                  <IonItem>
                    <IonInput
                      label="Ссылка для учеников"
                      labelPlacement="stacked"
                      fill="outline"
                      readonly
                      value={link}
                    >
                      <IonButton
                        aria-label="Скопировать ссылку"
                        fill="clear"
                        color="medium"
                        slot="end"
                        onClick={copyLink}
                      >
                        <IonIcon aria-hidden="true" slot="icon-only" icon={copyOutline} />
                      </IonButton>
                    </IonInput>
                  </IonItem>
                </IonList>

                <div className="qr-card">
                  {qr ? (
                    <img src={qr} alt="QR-код ссылки регистрации" />
                  ) : (
                    <IonSpinner name="crescent" />
                  )}
                  <IonNote>Ученик сканирует QR или переходит по ссылке</IonNote>
                </div>

                <div className="ion-padding">
                  <IonButton expand="block" onClick={shareLink}>
                    <IonIcon aria-hidden="true" slot="start" icon={shareSocialOutline} />
                    Поделиться в Max
                  </IonButton>
                  <IonNote className="hint hint--button">
                    Ученик откроет форму, где класс уже выбран, и задаст пароль.
                  </IonNote>
                </div>
              </>
            )}
          </>
        )}
      </IonContent>
    </IonPage>
  );
}
