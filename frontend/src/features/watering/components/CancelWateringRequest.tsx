import { IonAlert, IonButton, IonIcon, IonItem, IonLabel, IonList, IonRadio, IonRadioGroup, IonTextarea } from "@ionic/react";
import { useMutation } from "@tanstack/react-query";
import { chevronBackOutline } from "ionicons/icons";
import { useState, type FormEvent } from "react";
import { api } from "../../../shared/api/client";

type Props = {
  plantId: number;
  name: string;
  place: string;
  wateredAt: string;
  onBack: () => void;
};

const reasons = [
  "Нажал по ошибке / не то растение",
  "Полив не проводился",
  "Другое",
] as const;

// Отправляем заявку в модуль паспортизации. Подтверждение пока не меняет журнал полива.
export function CancelWateringRequest({ plantId, name, place, wateredAt, onBack }: Props) {
  const [reason, setReason] = useState<string>("");
  const [comment, setComment] = useState("");
  const [photo, setPhoto] = useState<File | null>(null);
  const [sent, setSent] = useState(false);
  const request = useMutation({
    mutationFn: async () => {
      const body = new FormData();
      body.append("type", "watering_cancel");
      body.append("plant", String(plantId));
      body.append("problem_description", [reason, comment.trim(), `Отметка: ${wateredAt}`].filter(Boolean).join("\n"));
      if (photo) body.append("photo_file", photo);
      await api.post("/plants/requests/", body);
    },
    onSuccess: () => setSent(true),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (reason && (reason !== "Другое" || comment.trim())) request.mutate();
  }

  return <div className="watering-view">
    <IonButton type="button" fill="clear" className="watering-back" onClick={onBack}>
      <IonIcon slot="start" icon={chevronBackOutline} aria-hidden="true" /> Назад
    </IonButton>
    <h1 className="watering-view-title">Заявка на отмену полива</h1>
    <IonList className="watering-list">
      <IonItem><IonLabel><strong>{name}</strong><p>{place}</p></IonLabel></IonItem>
      <IonItem><IonLabel>Отметка сделана</IonLabel><IonLabel slot="end">{new Date(wateredAt).toLocaleString("ru-RU")}</IonLabel></IonItem>
    </IonList>
    {sent ? <div role="status" className="watering-empty">
      Заявка отправлена. Автоматическая отмена отметки после рассмотрения пока не подключена.
      <div className="watering-actions"><IonButton onClick={onBack}>Закрыть</IonButton></div>
    </div> : <form className="watering-form" onSubmit={submit}>
      <p role="note">Рассмотрение заявки пока не изменяет запись полива автоматически.</p>
      <fieldset className="watering-form-grid" disabled={request.isPending}>
        <legend>Причина отмены</legend>
        <IonRadioGroup className="watering-wide" value={reason} onIonChange={(event) => setReason(event.detail.value)}>
          <IonList>
            {reasons.map((option) => <IonItem key={option}>
              <IonRadio value={option} disabled={request.isPending} labelPlacement="end">{option}</IonRadio>
            </IonItem>)}
          </IonList>
        </IonRadioGroup>
        <IonTextarea className="watering-wide" label={`Комментарий${reason === "Другое" ? " (обязательно)" : ""}`}
          labelPlacement="stacked" fill="outline" value={comment} required={reason === "Другое"}
          disabled={request.isPending} onIonInput={(event) => setComment(event.detail.value ?? "")} />
        <label className="watering-wide">Фото (необязательно)
          <input type="file" accept="image/*" onChange={(event) => setPhoto(event.target.files?.[0] ?? null)} />
        </label>
      </fieldset>
      <div className="watering-actions">
        <IonButton type="submit" disabled={request.isPending || !reason || (reason === "Другое" && !comment.trim())}>Отправить заявку</IonButton>
        <IonButton type="button" fill="outline" disabled={request.isPending} onClick={onBack}>Закрыть</IonButton>
      </div>
    </form>}
    <IonAlert isOpen={request.isError} header="Ошибка" message="Не удалось отправить заявку. Попробуйте ещё раз." buttons={["Закрыть"]} onDidDismiss={() => request.reset()} />
  </div>;
}
