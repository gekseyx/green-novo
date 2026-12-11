import { IonButton, IonIcon } from "@ionic/react";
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
    <button type="button" className="watering-back" onClick={onBack}>
      <IonIcon icon={chevronBackOutline} aria-hidden="true" /> Назад
    </button>
    <h1 className="watering-view-title">Заявка на отмену полива</h1>
    <div className="watering-list">
      <div className="watering-history-row"><strong>{name}</strong><span>{place}</span></div>
      <div className="watering-history-row"><span>Отметка сделана</span><strong>{new Date(wateredAt).toLocaleString("ru-RU")}</strong></div>
    </div>
    {sent ? <div role="status" className="watering-empty">
      Заявка отправлена. Автоматическая отмена отметки после рассмотрения пока не подключена.
      <div className="watering-actions"><IonButton onClick={onBack}>Закрыть</IonButton></div>
    </div> : <form className="watering-form" onSubmit={submit}>
      <p role="note">Рассмотрение заявки пока не изменяет запись полива автоматически.</p>
      <fieldset className="watering-form-grid" disabled={request.isPending}>
        <legend>Причина отмены</legend>
        {reasons.map((option) => <label key={option}>
          <input type="radio" name="cancellation-reason" value={option}
            checked={reason === option} onChange={() => setReason(option)} /> {option}
        </label>)}
        <label className="watering-wide">Комментарий{reason === "Другое" ? " (обязательно)" : ""}
          <textarea value={comment} required={reason === "Другое"}
            onChange={(event) => setComment(event.target.value)} />
        </label>
        <label className="watering-wide">Фото (необязательно)
          <input type="file" accept="image/*" onChange={(event) => setPhoto(event.target.files?.[0] ?? null)} />
        </label>
      </fieldset>
      {request.isError && <p role="alert">Не удалось отправить заявку. Попробуйте ещё раз.</p>}
      <div className="watering-actions">
        <IonButton type="submit" disabled={request.isPending || !reason || (reason === "Другое" && !comment.trim())}>Отправить заявку</IonButton>
        <IonButton type="button" fill="outline" disabled={request.isPending} onClick={onBack}>Закрыть</IonButton>
      </div>
    </form>}
  </div>;
}
