import { IonBadge, IonButton, IonNote } from "@ionic/react";

import type { PlantPublicationStatus, PlantStatus } from "../../shared/api/types";
import { plantError } from "./api";

export const publicationLabels: Record<PlantPublicationStatus, string> = {
  draft: "Черновик", pending: "На модерации", published: "Опубликовано",
};

export const roleLabels = { student: "Ученик", teacher: "Учитель", admin: "Администратор" };

export function formatDate(value: string | null): string {
  return value ? new Date(value).toLocaleString("ru-RU") : "Не указана";
}

export function formatDateOnly(value: string | null): string {
  return value ? new Date(value).toLocaleDateString("ru-RU") : "Не указана";
}

export function StatusBadge({ status }: { status: PlantStatus }) {
  return <IonBadge color="light" style={{ borderLeft: `6px solid ${status.color}` }}>{status.name}</IonBadge>;
}

export function PlantError({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <div className="py-2" role="alert">
      <IonNote color="danger">{plantError(error)}</IonNote>
      {retry && <IonButton fill="clear" onClick={retry}>Повторить</IonButton>}
    </div>
  );
}
