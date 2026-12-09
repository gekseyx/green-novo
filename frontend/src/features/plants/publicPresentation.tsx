import { IonButton } from "@ionic/react";
import { isAxiosError } from "axios";

import type { PublicMapPlant } from "../../shared/api/types";
import { publicStatusColor } from "./publicApi";

export function PublicPlantStatus({ status }: { status: PublicMapPlant["status"] }) {
  return <span className="public-plant-status">
    <span className="public-status-dot" style={{ backgroundColor: publicStatusColor(status.color) }} aria-hidden="true" />
    {status.name}
  </span>;
}

export function PublicPlantError({ error, retry }: { error: unknown; retry: () => void }) {
  const notFound = isAxiosError(error) && error.response?.status === 404;
  return <div role="alert" className="ion-padding">
    <p>{notFound ? "Растение не найдено или недоступно для публикации."
      : "Не удалось загрузить данные. Проверьте подключение и попробуйте ещё раз."}</p>
    {!notFound && <IonButton fill="outline" onClick={retry}>Повторить</IonButton>}
  </div>;
}
