import {
  IonBackButton,
  IonBadge,
  IonButton,
  IonButtons,
  IonContent,
  IonHeader,
  IonIcon,
  IonInput,
  IonItem,
  IonLabel,
  IonList,
  IonListHeader,
  IonModal,
  IonNote,
  IonPage,
  IonSearchbar,
  IonSpinner,
  IonTitle,
  IonToolbar,
  useIonAlert,
  useIonToast,
} from "@ionic/react";
import QRCode from "qrcode";
import {
  addOutline,
  copyOutline,
  createOutline,
  personAddOutline,
  personRemoveOutline,
  shareSocialOutline,
  trashOutline,
} from "ionicons/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";

import {
  archiveClass,
  attachTeacher,
  createClass,
  detachTeacher,
  fetchSchool,
  fetchTeachers,
  updateClass,
  updateSchool,
} from "../../../shared/api/auth";
import type { SchoolClassItem, TeacherListItem } from "../../../shared/api/types";
import { TEACHER_STATUS_LABEL, teacherName } from "./TeachersPage";

function buildInviteLink(inviteUuid: string): string {
  // Ссылка регистрации строится от invite_uuid класса (unguessable), см. модель SchoolClass.
  return `${window.location.origin}/register/student/${inviteUuid}`;
}

/** Читаемое сообщение об ошибке API для тоста. */
function extractError(error: unknown): string {
  const data = (error as { response?: { data?: Record<string, unknown> } }).response?.data;
  if (!data) return "Не удалось выполнить действие";
  if (typeof data.detail === "string") return data.detail;
  const first = Object.values(data)[0];
  if (Array.isArray(first)) return first.join(" ");
  return "Не удалось выполнить действие";
}

/**
 * Карточка школы: название, ответственный учитель, закреплённые учителя
 * и классы/группы с приглашением учеников (SC-02, SC-03, SC-04).
 * Редактирование — у администратора и ответственного учителя школы.
 */
export function SchoolDetailPage() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();
  const [confirm] = useIonAlert();
  const [toast] = useIonToast();

  const { data: school, isPending, isError } = useQuery({
    queryKey: ["school", id],
    queryFn: () => fetchSchool(id!),
  });

  const [inviteClass, setInviteClass] = useState<SchoolClassItem | null>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [attachOpen, setAttachOpen] = useState(false);
  const [attachSearch, setAttachSearch] = useState("");

  useEffect(() => {
    if (!inviteClass) {
      setQr(null);
      return;
    }
    QRCode.toDataURL(buildInviteLink(inviteClass.invite_uuid), { margin: 1, width: 240 })
      .then(setQr)
      .catch(() => setQr(null));
  }, [inviteClass]);

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["school", id] });
    void queryClient.invalidateQueries({ queryKey: ["schools"] });
    void queryClient.invalidateQueries({ queryKey: ["me"] });
  };

  const showError = (error: unknown) =>
    void toast({ message: extractError(error), duration: 2500, color: "danger" });

  const run = async (fn: () => Promise<unknown>, success?: string) => {
    try {
      await fn();
      if (success) void toast({ message: success, duration: 2000, color: "primary" });
      invalidate();
      return true;
    } catch (error) {
      showError(error);
      return false;
    }
  };

  // Поиск учителя для закрепления: администратору и ответственному доступен
  // весь список платформы (?scope=all).
  const candidatesQuery = useQuery({
    queryKey: ["teachers", "attach", attachSearch],
    queryFn: () => fetchTeachers({ scope: "all", search: attachSearch || undefined }),
    enabled: attachOpen && (school?.can_edit ?? false),
  });

  const askRenameSchool = () =>
    void confirm({
      header: "Название школы",
      inputs: [{ name: "name", type: "text", value: school?.name }],
      buttons: [
        { text: "Отмена", role: "cancel" },
        {
          text: "Сохранить",
          handler: (data: Record<string, string>) => {
            if (data.name?.trim() && data.name.trim() !== school?.name) {
              void run(() => updateSchool(id!, { name: data.name.trim() }));
            }
            return true;
          },
        },
      ],
    });

  const askSetResponsible = () => {
    const approved = (school?.teachers ?? []).filter(
      (t) => t.moderation_status === "approved",
    );
    if (approved.length === 0) {
      void toast({
        message: "Сначала закрепите и утвердите учителей школы",
        duration: 2500,
        color: "medium",
      });
      return;
    }
    void confirm({
      header: "Ответственный учитель",
      message: "У школы один ответственный; учитель может отвечать за несколько школ.",
      inputs: approved.map((t) => ({
        type: "radio" as const,
        label: `${t.name ?? t.username} (${t.username})`,
        value: String(t.user_id),
        checked: school?.responsible?.user_id === t.user_id,
      })),
      buttons: [
        { text: "Отмена", role: "cancel" },
        {
          text: "Назначить",
          // В radio-алерте обработчик получает само значение выбранной
          // кнопки (строку), а не объект {name: value} (см. getValues()
          // ion-alert в @ionic/core).
          handler: (chosen: unknown) => {
            if (typeof chosen !== "string") {
              void toast({ message: "Выберите учителя", duration: 2000, color: "medium" });
              return false; // не закрывать алерт
            }
            void run(
              () => updateSchool(id!, { responsible_teacher_id: Number(chosen) }),
              "Ответственный назначен",
            );
            return true;
          },
        },
      ],
    });
  };

  const askAttach = (teacher: TeacherListItem) => {
    setAttachOpen(false);
    void run(() => attachTeacher(id!, teacher.id), `${teacherName(teacher)} закреплён`);
  };

  const askDetach = (user_id: number, name: string) =>
    void confirm({
      header: "Открепить учителя?",
      message: `${name} больше не будет числиться в этой школе.`,
      buttons: [
        { text: "Отмена", role: "cancel" },
        {
          text: "Открепить",
          role: "destructive",
          handler: () => void run(() => detachTeacher(id!, user_id), "Учитель откреплён"),
        },
      ],
    });

  const askAddClass = () =>
    void confirm({
      header: "Новый класс/группа",
      inputs: [{ name: "name", type: "text", placeholder: "Например, 7А" }],
      buttons: [
        { text: "Отмена", role: "cancel" },
        {
          text: "Создать",
          handler: (data: Record<string, string>) => {
            if (data.name?.trim()) void run(() => createClass(id!, { name: data.name.trim() }));
            return true;
          },
        },
      ],
    });

  const askRenameClass = (schoolClass: SchoolClassItem) =>
    void confirm({
      header: "Название класса/группы",
      inputs: [{ name: "name", type: "text", value: schoolClass.name }],
      buttons: [
        { text: "Отмена", role: "cancel" },
        {
          text: "Сохранить",
          handler: (data: Record<string, string>) => {
            if (data.name?.trim() && data.name.trim() !== schoolClass.name) {
              void run(() => updateClass(schoolClass.id, { name: data.name.trim() }));
            }
            return true;
          },
        },
      ],
    });

  const askClassTeacher = (schoolClass: SchoolClassItem) => {
    const approved = (school?.teachers ?? []).filter(
      (t) => t.moderation_status === "approved",
    );
    void confirm({
      header: `Ответственный за «${schoolClass.name}»`,
      inputs: [
        // Отмечено текущее состояние: без учителя — «Без ответственного»
        {
          type: "radio" as const,
          label: "Без ответственного",
          value: "0",
          checked: !schoolClass.teacher,
        },
        ...approved.map((t) => ({
          type: "radio" as const,
          label: `${t.name ?? t.username} (${t.username})`,
          value: String(t.user_id),
          checked: schoolClass.teacher?.user_id === t.user_id,
        })),
      ],
      buttons: [
        { text: "Отмена", role: "cancel" },
        {
          text: "Сохранить",
          // В radio-алерте обработчик получает само значение выбранной
          // кнопки (строку), а не объект {name: value} (см. getValues()
          // ion-alert в @ionic/core).
          handler: (chosen: unknown) => {
            if (typeof chosen !== "string") {
              void toast({ message: "Выберите вариант", duration: 2000, color: "medium" });
              return false; // не закрывать алерт
            }
            void run(
              () =>
                updateClass(schoolClass.id, {
                  teacher_id: chosen === "0" ? null : Number(chosen),
                }),
              "Ответственный за класс обновлён",
            );
            return true;
          },
        },
      ],
    });
  };

  const askArchiveClass = (schoolClass: SchoolClassItem) =>
    void confirm({
      header: "В архив?",
      message: `Ссылка приглашения класса «${schoolClass.name}» перестанет действовать; ученики и их записи сохранятся.`,
      buttons: [
        { text: "Отмена", role: "cancel" },
        {
          text: "Архивировать",
          role: "destructive",
          handler: () => void run(() => archiveClass(schoolClass.id), "Класс в архиве"),
        },
      ],
    });

  const copyInvite = async () => {
    if (!inviteClass) return;
    await navigator.clipboard.writeText(buildInviteLink(inviteClass.invite_uuid));
    void toast({ message: "Ссылка скопирована", duration: 2000, color: "primary" });
  };

  const shareInvite = async () => {
    if (!inviteClass) return;
    const link = buildInviteLink(inviteClass.invite_uuid);
    if (navigator.share) {
      try {
        await navigator.share({
          title: "Укоренись в Новороссийске — регистрация ученика",
          url: link,
        });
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
            <IonBackButton defaultHref="/schools" />
          </IonButtons>
          <IonTitle>{school?.name ?? "Школа"}</IonTitle>
        </IonToolbar>
      </IonHeader>
      <IonContent className="ion-padding">
        {isPending && (
          <div>
            <IonSpinner name="crescent" />
          </div>
        )}
        {isError && <IonNote className="block">Не удалось загрузить школу</IonNote>}
        {school && (
          <>
            <IonList inset>
              <IonItem>
                <IonLabel>
                  <h2>{school.name}</h2>
                  <p>{school.can_edit ? "Можно редактировать" : "Только чтение"}</p>
                </IonLabel>
                {school.can_edit && (
                  <IonButton
                    slot="end"
                    fill="clear"
                    color="medium"
                    aria-label="Изменить название"
                    onClick={askRenameSchool}
                  >
                    <IonIcon aria-hidden="true" slot="icon-only" icon={createOutline} />
                  </IonButton>
                )}
              </IonItem>
              <IonItem>
                <IonLabel>
                  <h2>{school.responsible?.name ?? school.responsible?.username ?? "—"}</h2>
                  <p>
                    Ответственный учитель
                    {school.responsible && ` (${school.responsible.username})`}
                  </p>
                </IonLabel>
                {school.can_manage_responsible && (
                  <IonButton
                    slot="end"
                    fill="clear"
                    color="medium"
                    aria-label="Назначить ответственного"
                    onClick={askSetResponsible}
                  >
                    <IonIcon aria-hidden="true" slot="icon-only" icon={createOutline} />
                  </IonButton>
                )}
              </IonItem>
            </IonList>

            <IonList inset>
              <IonListHeader>Учителя</IonListHeader>
              {school.teachers.length === 0 && (
                <IonItem lines="none">
                  <IonNote>Учителей в школе пока нет</IonNote>
                </IonItem>
              )}
              {school.teachers.map((t) => (
                <IonItem key={t.user_id}>
                  <IonLabel>
                    <h2>{t.name ?? t.username}</h2>
                    <p>
                      {t.username}
                      {t.is_responsible ? " · ответственный школы" : ""}
                    </p>
                  </IonLabel>
                  {t.moderation_status !== "approved" && (
                    <IonBadge color={t.moderation_status === "rejected" ? "danger" : "warning"}>
                      {TEACHER_STATUS_LABEL[t.moderation_status]}
                    </IonBadge>
                  )}
                  {school.can_edit && !t.is_responsible && (
                    <IonButton
                      slot="end"
                      fill="clear"
                      color="medium"
                      aria-label={`Открепить ${t.username}`}
                      onClick={() => askDetach(t.user_id, t.name ?? t.username)}
                    >
                      <IonIcon aria-hidden="true" slot="icon-only" icon={personRemoveOutline} />
                    </IonButton>
                  )}
                </IonItem>
              ))}
              {school.can_edit && (
                <IonItem button detail={false} onClick={() => setAttachOpen(true)}>
                  <IonIcon aria-hidden="true" icon={personAddOutline} color="primary" slot="start" />
                  <IonLabel color="primary">Закрепить учителя</IonLabel>
                </IonItem>
              )}
            </IonList>

            <IonList inset>
              <IonListHeader>Классы/группы</IonListHeader>
              {school.classes.length === 0 && (
                <IonItem lines="none">
                  <IonNote>
                    {school.can_edit ? "Классов пока нет" : "Ваших классов в школе нет"}
                  </IonNote>
                </IonItem>
              )}
              {school.classes.map((c) => (
                <IonItem key={c.id}>
                  <IonLabel>
                    <h2>{c.name}</h2>
                    <p>{c.teacher ? `${c.teacher.name ?? c.teacher.username} (${c.teacher.username})` : "Без ответственного"}</p>
                  </IonLabel>
                  {c.can_invite && (
                    <IonButton
                      slot="end"
                      fill="clear"
                      color="primary"
                      aria-label={`Пригласить ученика в ${c.name}`}
                      onClick={() => setInviteClass(c)}
                    >
                      <IonIcon aria-hidden="true" slot="icon-only" icon={personAddOutline} />
                    </IonButton>
                  )}
                  {c.can_edit && (
                    <>
                      <IonButton
                        slot="end"
                        fill="clear"
                        color="medium"
                        aria-label={`Изменить ${c.name}`}
                        onClick={() => askRenameClass(c)}
                      >
                        <IonIcon aria-hidden="true" slot="icon-only" icon={createOutline} />
                      </IonButton>
                      <IonButton
                        slot="end"
                        fill="clear"
                        color="medium"
                        aria-label={`Ответственный за ${c.name}`}
                        onClick={() => askClassTeacher(c)}
                      >
                        <IonIcon aria-hidden="true" slot="icon-only" icon={personAddOutline} />
                      </IonButton>
                      <IonButton
                        slot="end"
                        fill="clear"
                        color="danger"
                        aria-label={`В архив ${c.name}`}
                        onClick={() => askArchiveClass(c)}
                      >
                        <IonIcon aria-hidden="true" slot="icon-only" icon={trashOutline} />
                      </IonButton>
                    </>
                  )}
                </IonItem>
              ))}
              {school.can_edit && (
                <IonItem button detail={false} lines="none" onClick={askAddClass}>
                  <IonIcon aria-hidden="true" icon={addOutline} color="primary" slot="start" />
                  <IonLabel color="primary">Добавить класс/группу</IonLabel>
                </IonItem>
              )}
            </IonList>
          </>
        )}

        {/* Приглашение ученика: ссылка от UUID класса + QR (SC-04) */}
        <IonModal isOpen={inviteClass !== null} onDidDismiss={() => setInviteClass(null)}>
          <IonContent className="ion-padding">
            <div className="mx-auto flex h-full max-w-md flex-col justify-center">
              <h2 className="brand__name">{inviteClass?.name}</h2>
              <IonNote className="ion-padding-bottom">
                {school?.name} · приглашение ученика
              </IonNote>
              <IonInput
                label="Ссылка для учеников"
                labelPlacement="stacked"
                fill="outline"
                readonly
                value={inviteClass ? buildInviteLink(inviteClass.invite_uuid) : ""}
              >
                <IonButton
                  aria-label="Скопировать ссылку"
                  fill="clear"
                  color="medium"
                  slot="end"
                  onClick={copyInvite}
                >
                  <IonIcon aria-hidden="true" slot="icon-only" icon={copyOutline} />
                </IonButton>
              </IonInput>
              <div className="qr-card">
                {qr ? (
                  <img src={qr} alt="QR-код ссылки регистрации" />
                ) : (
                  <IonSpinner name="crescent" />
                )}
                <IonNote>Ученик сканирует QR или переходит по ссылке</IonNote>
              </div>
              <div className="ion-padding">
                <IonButton expand="block" onClick={shareInvite}>
                  <IonIcon aria-hidden="true" slot="start" icon={shareSocialOutline} />
                  Поделиться в Max
                </IonButton>
                <IonNote className="hint hint--button">
                  Ученик по ссылке задаст пароль, а если уже зарегистрирован — подтвердит
                  подключение к классу.
                </IonNote>
                <IonButton
                  expand="block"
                  fill="clear"
                  color="medium"
                  onClick={() => setInviteClass(null)}
                >
                  Закрыть
                </IonButton>
              </div>
            </div>
          </IonContent>
        </IonModal>

        {/* Поиск учителя для закрепления за школой */}
        <IonModal isOpen={attachOpen} onDidDismiss={() => setAttachOpen(false)}>
          <IonHeader>
            <IonToolbar color="primary">
              <IonButtons slot="start">
                <IonButton onClick={() => setAttachOpen(false)}>Закрыть</IonButton>
              </IonButtons>
              <IonTitle>Закрепить учителя</IonTitle>
            </IonToolbar>
          </IonHeader>
          <IonContent className="ion-padding">
            <IonSearchbar
              placeholder="Код, ФИО или email"
              value={attachSearch}
              debounce={200}
              onIonInput={(event) => setAttachSearch(event.detail.value ?? "")}
            />
            <IonList inset>
              {candidatesQuery.isPending && (
                <IonItem lines="none">
                  <IonSpinner name="crescent" />
                </IonItem>
              )}
              {candidatesQuery.data?.length === 0 && (
                <IonItem lines="none">
                  <IonNote>Никого не найдено</IonNote>
                </IonItem>
              )}
              {candidatesQuery.data
                ?.filter((t) => !school?.teachers.some((attached) => attached.user_id === t.id))
                .map((t) => (
                  <IonItem
                    key={t.id}
                    button
                    detail={false}
                    onClick={() => askAttach(t)}
                  >
                    <IonLabel>
                      <h2>{teacherName(t)}</h2>
                      <p>
                        {t.username} · {t.schools.map((s) => s.name).join(", ") || "Нет школы"}
                      </p>
                    </IonLabel>
                    {t.moderation_status !== "approved" && (
                      <IonBadge color="warning">
                        {TEACHER_STATUS_LABEL[t.moderation_status]}
                      </IonBadge>
                    )}
                  </IonItem>
                ))}
            </IonList>
          </IonContent>
        </IonModal>
      </IonContent>
    </IonPage>
  );
}
