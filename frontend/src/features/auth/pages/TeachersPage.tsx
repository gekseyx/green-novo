import {
  IonBadge,
  IonContent,
  IonHeader,
  IonItem,
  IonLabel,
  IonList,
  IonListHeader,
  IonNote,
  IonPage,
  IonSearchbar,
  IonSpinner,
  IonToolbar,
} from "@ionic/react";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { fetchTeachers } from "../../../shared/api/auth";
import type { TeacherListItem } from "../../../shared/api/types";
import { SectionTitle } from "../../../shared/components/SectionTitle";

export const TEACHER_STATUS_LABEL: Record<string, string> = {
  pending: "На согласовании",
  approved: "Утверждён",
  rejected: "Отклонён",
};

/** Имя учителя для списков: «Фамилия Имя», без него — код T0000. */
export function teacherName(teacher: { first_name: string; last_name: string; username: string }) {
  const name = `${teacher.last_name} ${teacher.first_name}`.trim();
  return name || teacher.username;
}

function TeacherItem({ teacher }: { teacher: TeacherListItem }) {
  return (
    <IonItem button detail routerLink={`/teachers/${teacher.id}`}>
      <IonLabel>
        <h2>{teacherName(teacher)}</h2>
        <p>
          {teacher.username} · {teacher.schools.map((s) => s.name).join(", ") || "Нет школы"}
        </p>
      </IonLabel>
      {teacher.moderation_status !== "approved" && (
        <IonBadge color={teacher.moderation_status === "rejected" ? "danger" : "warning"}>
          {TEACHER_STATUS_LABEL[teacher.moderation_status]}
        </IonBadge>
      )}
    </IonItem>
  );
}

/**
 * Раздел «Преподаватели»: в верхней части — кандидаты «на согласовании»,
 * ниже — остальные учителя с поиском по коду, ФИО и email. Видят администратор
 * и ответственные учителя школ (SC-01).
 */
export function TeachersPage() {
  const [search, setSearch] = useState("");
  const { data: teachers, isPending, isError } = useQuery({
    queryKey: ["teachers"],
    queryFn: () => fetchTeachers(),
  });

  const needle = search.trim().toLowerCase();
  const filtered = (teachers ?? []).filter((t) => {
    if (!needle) return true;
    return [t.username, t.first_name, t.last_name, t.email ?? ""]
      .join(" ")
      .toLowerCase()
      .includes(needle);
  });
  const pending = filtered.filter((t) => t.moderation_status === "pending");
  const rest = filtered.filter((t) => t.moderation_status !== "pending");

  return (
    <IonPage>
      <IonHeader>
        <IonToolbar color="primary">
          <SectionTitle title="Преподаватели" />
        </IonToolbar>
      </IonHeader>
      <IonContent>
        {isPending && (
          <div className="ion-padding">
            <IonSpinner name="crescent" />
          </div>
        )}
        {isError && <IonNote className="ion-padding">Не удалось загрузить список</IonNote>}
        {teachers && (
          <>
            <IonSearchbar
              placeholder="Код, ФИО или email"
              value={search}
              debounce={200}
              onIonInput={(event) => setSearch(event.detail.value ?? "")}
            />
            {pending.length > 0 && (
              <IonList inset>
                <IonListHeader>
                  На согласовании ({pending.length})
                </IonListHeader>
                {pending.map((t) => (
                  <TeacherItem key={t.id} teacher={t} />
                ))}
              </IonList>
            )}
            <IonList inset>
              {pending.length === 0 && rest.length === 0 && (
                <IonItem lines="none">
                  <IonNote>
                    {needle ? "Никого не найдено" : "Учителей в системе пока нет"}
                  </IonNote>
                </IonItem>
              )}
              {rest.length > 0 && pending.length === 0 && (
                <IonListHeader>Учителя</IonListHeader>
              )}
              {rest.map((t) => (
                <TeacherItem key={t.id} teacher={t} />
              ))}
            </IonList>
          </>
        )}
      </IonContent>
    </IonPage>
  );
}
