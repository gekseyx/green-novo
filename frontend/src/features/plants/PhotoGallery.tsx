import {
  IonButton, IonButtons, IonCheckbox, IonContent, IonHeader, IonModal,
  IonNote, IonSpinner, IonTitle, IonToolbar,
} from "@ionic/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";

import type { Plant, PlantPhoto } from "../../shared/api/types";
import { useAuthStore } from "../../shared/stores/auth";
import { fetchPlantPhotoContent, uploadPlantPhoto, type PlantPhotoUpload } from "./api";
import { formatDate, PlantError } from "./presentation";

const PHOTO_LIMIT = 10;
const MAX_FILE_SIZE = 10 * 1024 * 1024;
const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

function fileProblem(file: File | null): string | null {
  if (!file) return null;
  if (!IMAGE_TYPES.includes(file.type)) return "Выберите изображение JPEG, PNG или WebP.";
  if (file.size > MAX_FILE_SIZE) return "Размер фотографии не должен превышать 10 МиБ.";
  return null;
}

function PhotoImage({ photo, userId, thumbnail = false, onOpen }: {
  photo: PlantPhoto;
  userId: string;
  thumbnail?: boolean;
  onOpen?: () => void;
}) {
  const image = useQuery({
    queryKey: ["plants", userId, "photo", photo.id, thumbnail ? "thumbnail" : "full"],
    queryFn: ({ signal }) => fetchPlantPhotoContent(photo.id, thumbnail, signal),
    networkMode: "always",
    retry: false,
    gcTime: 0,
  });
  const [source, setSource] = useState<{ blob: Blob; url: string } | null>(null);
  const [decodeError, setDecodeError] = useState(false);
  useEffect(() => {
    if (!image.data) return;
    const url = URL.createObjectURL(image.data);
    setSource({ blob: image.data, url });
    setDecodeError(false);
    return () => URL.revokeObjectURL(url);
  }, [image.data]);
  const url = source?.blob === image.data ? source?.url : undefined;
  const retry = () => {
    if (!image.isFetching) void image.refetch();
  };

  if (image.isError) return <PlantError error={image.error} retry={retry} />;
  if (decodeError) return (
    <div role="alert">
      <IonNote color="danger">Не удалось отобразить фотографию.</IonNote>
      <IonButton fill="clear" disabled={image.isFetching} onClick={retry}>Повторить</IonButton>
    </div>
  );
  if (!url) return <IonSpinner aria-label={thumbnail ? "Загрузка миниатюры" : "Загрузка фотографии"} />;

  const content = <img src={url} alt={`Фотография растения от ${formatDate(photo.taken_at ?? photo.created_at)}`}
    onError={() => setDecodeError(true)}
    style={{ display: "block", width: "100%", ...(thumbnail
      ? { aspectRatio: "4 / 3", objectFit: "cover", borderRadius: 8 }
      : { maxHeight: "75vh", objectFit: "contain" }) }} />;
  return thumbnail ? (
    <button type="button" onClick={onOpen} aria-label={`Открыть фотографию от ${formatDate(photo.taken_at ?? photo.created_at)}`}
      style={{ display: "block", width: "100%", padding: 0, border: 0, background: "transparent", cursor: "pointer" }}>
      {content}
    </button>
  ) : content;
}

function PhotoUploadForm({ plantId, userId, count }: { plantId: number; userId: string; count: number }) {
  const queryClient = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const dateInput = useRef<HTMLInputElement>(null);
  const submitting = useRef(false);
  const [file, setFile] = useState<File | null>(null);
  const [takenAt, setTakenAt] = useState("");
  const [hasChildren, setHasChildren] = useState(false);
  const [consent, setConsent] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const mutation = useMutation({
    mutationKey: ["plants", userId, "upload-photo", plantId],
    networkMode: "always",
    retry: false,
    mutationFn: (payload: PlantPhotoUpload) => uploadPlantPhoto(plantId, payload),
    onSuccess: (photo) => {
      queryClient.setQueriesData<Plant>({ queryKey: ["plants", userId, "detail", plantId] }, (current) => current ? {
        ...current, photos: [...(current.photos ?? []).filter((item) => item.id !== photo.id), photo],
      } : current);
      setFile(null); setTakenAt(""); setHasChildren(false); setConsent(false); setValidationError(null);
      if (fileInput.current) fileInput.current.value = "";
      void queryClient.invalidateQueries({ queryKey: ["plants", userId] });
    },
    onSettled: () => { submitting.current = false; },
  });
  const fileError = fileProblem(file);
  const needsConsent = hasChildren && !consent;
  const atLimit = count >= PHOTO_LIMIT;
  const busy = mutation.isPending;

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (submitting.current || busy || atLimit || needsConsent) return;
    const problem = fileProblem(file);
    if (!file || problem) {
      setValidationError(problem ?? "Выберите фотографию.");
      return;
    }
    const date = takenAt ? new Date(takenAt) : null;
    if (dateInput.current?.validity.badInput || (date && !Number.isFinite(date.getTime()))) {
      setValidationError("Укажите корректные дату и время съёмки или оставьте поле пустым.");
      return;
    }
    setValidationError(null);
    submitting.current = true;
    mutation.mutate({ file, ...(date ? { taken_at: date.toISOString() } : {}), has_children: hasChildren, consent });
  };

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-3">
      <h3>Добавить фото</h3>
      <p><IonNote>JPEG, PNG или WebP, не более 10 МиБ. Максимум {PHOTO_LIMIT} фотографий.</IonNote></p>
      <label style={{ display: "block" }}>
        Фотография *
        <input ref={fileInput} type="file" accept={IMAGE_TYPES.join(",")} required disabled={busy || atLimit}
          style={{ display: "block", width: "100%", marginTop: 8 }}
          onChange={(event) => setFile(event.currentTarget.files?.[0] ?? null)} />
      </label>
      {fileError && <p role="alert"><IonNote color="danger">{fileError}</IonNote></p>}
      <label style={{ display: "block" }}>
        Дата и время съёмки (необязательно)
        <input ref={dateInput} type="datetime-local" value={takenAt} disabled={busy || atLimit}
          style={{ display: "block", maxWidth: "100%", padding: 8, marginTop: 8, border: "1px solid var(--ion-color-medium)", borderRadius: 4 }}
          onChange={(event) => setTakenAt(event.currentTarget.value)} />
      </label>
      <p><IonNote>Время указано в вашем часовом поясе. Без даты используется время добавления.</IonNote></p>
      <div><IonCheckbox checked={hasChildren} disabled={busy || atLimit} labelPlacement="end"
        onIonChange={(event) => setHasChildren(event.detail.checked)}>На фотографии есть дети</IonCheckbox></div>
      <div><IonCheckbox checked={consent} disabled={busy || atLimit} labelPlacement="end"
        onIonChange={(event) => setConsent(event.detail.checked)} className="ion-text-wrap">
        Получено согласие законных представителей детей на размещение фотографии
      </IonCheckbox></div>
      {needsConsent && <p role="alert"><IonNote color="danger">Для фотографии с детьми необходимо согласие их законных представителей. Без согласия загрузка недоступна.</IonNote></p>}
      {atLimit && <p role="status"><IonNote>Достигнут лимит: {PHOTO_LIMIT} фотографий. Добавление недоступно.</IonNote></p>}
      {validationError && <p role="alert"><IonNote color="danger">{validationError}</IonNote></p>}
      {mutation.isError && <PlantError error={mutation.error} />}
      {mutation.isSuccess && <p role="status"><IonNote color="success">Фотография добавлена.</IonNote></p>}
      <IonButton type="submit" expand="block" disabled={busy || !file || !!fileError || needsConsent || atLimit}>
        {busy ? "Загрузка…" : "Добавить фото"}
      </IonButton>
    </form>
  );
}

export function PhotoGallery({ plant }: { plant: Plant }) {
  const user = useAuthStore((state) => state.user);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const photos = (plant.photos ?? []).filter((photo) => !photo.archived_at).sort((a, b) =>
    new Date(b.taken_at ?? b.created_at).getTime() - new Date(a.taken_at ?? a.created_at).getTime() || b.id - a.id,
  );
  const selected = photos.find((photo) => photo.id === selectedId);

  return (
    <section className="ion-padding" aria-label="Фотографии растения">
      <h2>Фотографии ({photos.length}/{PHOTO_LIMIT})</h2>
      {photos.length === 0 && <p><IonNote>Фотографий пока нет.</IonNote></p>}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))", gap: 16 }}>
        {user && photos.map((photo) => <figure key={`${user.id}:${photo.id}`} style={{ margin: 0 }}>
          <PhotoImage photo={photo} userId={user.id} thumbnail onOpen={() => setSelectedId(photo.id)} />
          <figcaption><IonNote>{formatDate(photo.taken_at ?? photo.created_at)}</IonNote></figcaption>
        </figure>)}
      </div>
      {plant.archived_at
        ? <p><IonNote>Растение в архиве. Просмотр и загрузка фотографий недоступны.</IonNote></p>
        : user && <PhotoUploadForm key={`${user.id}:${plant.id}`} plantId={plant.id} userId={user.id} count={photos.length} />}
      <IonModal isOpen={!!selected && !!user} onDidDismiss={() => setSelectedId(null)}>
        <IonHeader><IonToolbar>
          <IonTitle>Фотография растения</IonTitle>
          <IonButtons slot="end"><IonButton onClick={() => setSelectedId(null)}>Закрыть</IonButton></IonButtons>
        </IonToolbar></IonHeader>
        <IonContent className="ion-padding">
          {selected && user && <>
            <PhotoImage key={`${user.id}:${selected.id}`} photo={selected} userId={user.id} />
            <p><IonNote>{formatDate(selected.taken_at ?? selected.created_at)}</IonNote></p>
          </>}
        </IonContent>
      </IonModal>
    </section>
  );
}
