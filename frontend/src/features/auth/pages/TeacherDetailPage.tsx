import {
  IonBackButton,
  IonButton,
  IonButtons,
  IonContent,
  IonHeader,
  IonItem,
  IonLabel,
  IonList,
  IonNote,
  IonPage,
  IonSpinner,
  IonTitle,
  IonToolbar,
  useIonAlert,
  useIonToast,
} from "@ionic/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "react-router-dom";

import { approveTeacher, fetchTeacher, rejectTeacher } from "../../../shared/api/auth";
import type { TeacherListItem } from "../../../shared/api/types";
import { TEACHER_STATUS_LABEL, teacherName } from "./TeachersPage";

function decisionLine(teacher: TeacherListItem): string | null {
  const decision = teacher.decision;
  if (!decision) return null;
  const who = decision.by ? `${decision.by.name ?? decision.by.username}` : "";
  const when = new Date(decision.at).toLocaleString("ru-RU");
  const base = `${decision.outcome === "approved" ? "Утвердил" : "Отклонил"}: ${who}, ${when}`;
  return decision.reason ? `${base} — «${decision.reason}»` : base;
}

/**
 * Карточка учителя: данные кандидата и решение модерации (SC-01).
 * Кандидату на согласовании — «Утвердить»/«Отклонить», отклонённому —
 * только «Утвердить» (пересмотр решения).
 */
export function TeacherDetailPage() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();
  const [confirm] = useIonAlert();
  const [toast] = useIonToast();

  const { data: teacher, isPending, isError } = useQuery({
    queryKey: ["teacher", id],
    queryFn: () => fetchTeacher(Number(id)),
  });

  const decisionMutation = useMutation({
    mutationFn: ({ action, reason }: { action: "approve" | "reject"; reason?: string }) =>
      action === "approve"
        ? approveTeacher(Number(id))
        : rejectTeacher(Number(id), reason ?? ""),
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ["teacher", id] });
      void queryClient.invalidateQueries({ queryKey: ["teachers"] });
      void toast({
        message: `Учётная запись ${TEACHER_STATUS_LABEL[updated.moderation_status].toLowerCase()}`,
        duration: 2000,
        color: "primary",
      });
    },
    onError: () => {
      void toast({ message: "Не удалось сохранить решение", duration: 2500, color: "danger" });
    },
  });

  const askApprove = (teacher_: TeacherListItem) =>
    void confirm({
      header: "Утвердить?",
      message: `${teacherName(teacher_)} (${teacher_.username}) получит доступ к платформе.`,
      buttons: [
        { text: "Отмена", role: "cancel" },
        {
          text: "Утвердить",
          handler: () => decisionMutation.mutate({ action: "approve" }),
        },
      ],
    });

  const askReject = () =>
    void confirm({
      header: "Отклонить?",
      message: "Вход учителю будет закрыт. Причина отказа — необязательно.",
      inputs: [{ name: "reason", type: "text", placeholder: "Причина отказа" }],
      buttons: [
        { text: "Отмена", role: "cancel" },
        {
          text: "Отклонить",
          role: "destructive",
          handler: (data: Record<string, string>) =>
            decisionMutation.mutate({ action: "reject", reason: data.reason }),
        },
      ],
    });

  const name = teacher ? `${teacher.last_name} ${teacher.first_name}`.trim() : "";

  return (
    <IonPage>
      <IonHeader>
        <IonToolbar color="primary">
          <IonButtons slot="start">
            <IonBackButton defaultHref="/teachers" />
          </IonButtons>
          <IonTitle>Учитель</IonTitle>
        </IonToolbar>
      </IonHeader>
      <IonContent className="ion-padding">
        {isPending && (
          <div>
            <IonSpinner name="crescent" />
          </div>
        )}
        {isError && <IonNote className="block">Не удалось загрузить карточку</IonNote>}
        {teacher && (
          <>
            <IonList inset>
              <IonItem>
                <IonLabel>
                  <h2>{name || teacher.username}</h2>
                  <p>
                    {teacher.username} · {TEACHER_STATUS_LABEL[teacher.moderation_status]}
                    {teacher.email_verified ? "" : " · email не подтверждён"}
                  </p>
                </IonLabel>
              </IonItem>
              <IonItem>
                <IonLabel>
                  <h2>{teacher.email ?? "—"}</h2>
                  <p>Email</p>
                </IonLabel>
              </IonItem>
              <IonItem>
                <IonLabel>
                  <h2>{teacher.schools.map((s) => s.name).join(", ") || "—"}</h2>
                  <p>Школы</p>
                </IonLabel>
              </IonItem>
              {teacher.classes.length > 0 && (
                <IonItem>
                  <IonLabel>
                    <h2>{teacher.classes.map((c) => `${c.name} (${c.school})`).join(", ")}</h2>
                    <p>Классы/группы</p>
                  </IonLabel>
                </IonItem>
              )}
              <IonItem>
                <IonLabel>
                  <h2>{new Date(teacher.date_joined).toLocaleString("ru-RU")}</h2>
                  <p>Зарегистрирован</p>
                </IonLabel>
              </IonItem>
              {decisionLine(teacher) && (
                <IonItem lines="none">
                  <IonLabel>
                    <p>{decisionLine(teacher)}</p>
                  </IonLabel>
                </IonItem>
              )}
            </IonList>

            {teacher.can_moderate && teacher.moderation_status !== "approved" && (
              <div className="flex flex-col gap-2 py-2">
                <IonButton
                  expand="block"
                  disabled={decisionMutation.isPending}
                  onClick={() => askApprove(teacher)}
                >
                  Утвердить
                </IonButton>
                {teacher.moderation_status === "pending" && (
                  <IonButton
                    expand="block"
                    fill="outline"
                    color="danger"
                    disabled={decisionMutation.isPending}
                    onClick={askReject}
                  >
                    Отклонить
                  </IonButton>
                )}
              </div>
            )}
          </>
        )}
      </IonContent>
    </IonPage>
  );
}
