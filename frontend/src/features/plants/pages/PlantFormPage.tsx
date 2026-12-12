import {
  IonButton, IonCheckbox, IonContent, IonHeader, IonIcon, IonInput, IonNote,
  IonPage, IonSelect, IonSelectOption, IonSpinner, IonTextarea, IonToolbar, useIonRouter, useIonViewWillEnter,
} from "@ionic/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { mapOutline } from "ionicons/icons";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";

import type { Plant, PlantWrite } from "../../../shared/api/types";
import { SectionTitle } from "../../../shared/components/SectionTitle";
import { useAuthStore } from "../../../shared/stores/auth";
import { fetchPlant, fetchReferences, plantError, savePlant } from "../api";
import { CoordinatePickerModal } from "../CoordinatePickerModal";
import { formatDate, PlantError } from "../presentation";

type References = Awaited<ReturnType<typeof fetchReferences>>;
type FormValues = Omit<PlantWrite,
  "status_id" | "latitude" | "longitude" | "soil_moisture_target_percent" | "last_pruning_at"
> & {
  status_id: number | null;
  latitude: string;
  longitude: string;
  soil_moisture_target_percent: string;
  last_pruning_at: string;
};

function localDate(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "";
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${String(date.getFullYear()).padStart(4, "0")}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** date-only контрол → локальная полночь в ISO для DateTimeField API. */
function localDateToISO(value: string): string | null {
  const parts = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!parts) return null;
  const year = Number(parts[1]);
  const month = Number(parts[2]);
  const day = Number(parts[3]);
  const date = new Date(0);
  date.setHours(0, 0, 0, 0);
  date.setFullYear(year, month - 1, day);
  if (date.getFullYear() !== year || date.getMonth() + 1 !== month || date.getDate() !== day) return null;
  return date.toISOString();
}

type FieldErrors = Partial<Record<keyof FormValues, string>>;

function invalidClass(error: string | undefined): string | undefined {
  return error ? "ion-invalid ion-touched" : undefined;
}

function formValues(plant: Plant | undefined, references: References): FormValues {
  return {
    name: plant?.name ?? "",
    species_id: plant?.species?.id ?? null,
    status_id: plant?.status.id ?? references.statuses[0]?.id ?? null,
    phenophase_id: plant?.phenophase?.id ?? null,
    place_description: plant?.place_description ?? "",
    planting_date: localDate(plant?.planting_date ?? null),
    last_pruning_at: localDate(plant?.last_pruning_at ?? null),
    latitude: plant ? String(plant.latitude) : "",
    longitude: plant ? String(plant.longitude) : "",
    soil_type: plant?.soil_type ?? "",
    soil_moisture_target_percent: plant?.soil_moisture_target_percent == null
      ? "" : String(plant.soil_moisture_target_percent),
    use_weather_forecast: plant?.use_weather_forecast ?? true,
  };
}

function PlantForm({ plant, references, unavailable, refreshSpecies, refreshing }: {
  plant?: Plant;
  references: References;
  unavailable: boolean;
  refreshSpecies: () => void;
  refreshing: boolean;
}) {
  const user = useAuthStore((state) => state.user);
  const router = useIonRouter();
  const queryClient = useQueryClient();
  const submitting = useRef(false);
  const dirtyFields = useRef(new Set<keyof FormValues>());
  const [errors, setErrors] = useState<string[]>([]);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [pickerOpen, setPickerOpen] = useState(false);
  const [values, setValues] = useState(() => formValues(plant, references));
  const baseline = useRef(values);
  useEffect(() => {
    if (dirtyFields.current.size === 0) {
      baseline.current = formValues(plant, references);
      setValues(baseline.current);
    } else if (plant?.species && !dirtyFields.current.has("species_id")) {
      baseline.current.species_id = plant.species.id;
      setValues((current) => ({ ...current, species_id: plant.species!.id }));
    }
  }, [plant, references]);
  const setValue = <K extends keyof FormValues>(field: K, value: FormValues[K]) => {
    if (value === baseline.current[field]) dirtyFields.current.delete(field);
    else dirtyFields.current.add(field);
    setFieldErrors((current) => {
      if (!current[field]) return current;
      const next = { ...current };
      delete next[field];
      return next;
    });
    setValues((current) => ({ ...current, [field]: value }));
  };
  const mutation = useMutation({
    networkMode: "always",
    mutationKey: ["plants", user?.id, "save", plant?.id ?? "new"],
    mutationFn: (payload: Partial<PlantWrite>) => savePlant(payload, plant?.id),
    onSuccess: (saved) => {
      dirtyFields.current.clear();
      baseline.current = formValues(plant ? saved : undefined, references);
      setValues(baseline.current);
      setErrors([]);
      setFieldErrors({});
      void queryClient.invalidateQueries({ queryKey: ["plants", user?.id] });
      if (useAuthStore.getState().user?.id === user?.id) {
        router.push(`/plants/${saved.id}`, plant ? "back" : "forward", plant ? "replace" : "push");
      }
    },
    onSettled: () => { submitting.current = false; },
  });
  const busy = mutation.isPending;
  const unknownSpecies = plant?.species === null;
  const cancelLink = plant ? `/plants/${plant.id}` : "/plants";

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (submitting.current || busy || unavailable || !user || plant?.archived_at) return;
    const problems: string[] = [];
    const nextFieldErrors: FieldErrors = {};
    const addProblem = (field: keyof FormValues, message: string) => {
      problems.push(message);
      nextFieldErrors[field] = message;
    };
    const name = values.name.trim();
    const place = values.place_description.trim();
    const soil = values.soil_type.trim();
    const latitude = Number(values.latitude);
    const longitude = Number(values.longitude);
    const moisture = values.soil_moisture_target_percent.trim() === ""
      ? null : Number(values.soil_moisture_target_percent);
    const plantingDate = localDateToISO(values.planting_date);
    const pruningDate = values.last_pruning_at ? localDateToISO(values.last_pruning_at) : null;

    if (!name || name.length > 200) addProblem("name", "Укажите название растения: от 1 до 200 символов.");
    if (!place) addProblem("place_description", "Укажите описание места посадки.");
    if (!plantingDate) addProblem("planting_date", "Укажите корректную дату посадки.");
    if (!values.latitude.trim() || !Number.isFinite(latitude) || latitude < -90 || latitude > 90) {
      addProblem("latitude", "Укажите широту числом от −90 до 90.");
    }
    if (!values.longitude.trim() || !Number.isFinite(longitude) || longitude < -180 || longitude > 180) {
      addProblem("longitude", "Укажите долготу числом от −180 до 180.");
    }
    if (soil.length > 100) addProblem("soil_type", "Тип почвы должен содержать не более 100 символов.");
    if (moisture !== null && (!Number.isInteger(moisture) || moisture < 0 || moisture > 100)) {
      addProblem("soil_moisture_target_percent", "Целевая влажность должна быть целым числом от 0 до 100 или оставаться пустой.");
    }
    if (values.last_pruning_at && !pruningDate) addProblem("last_pruning_at", "Укажите корректную дату кронирования.");
    if (values.status_id === null || !references.statuses.some((item) => item.id === values.status_id)) {
      addProblem("status_id", "Выберите состояние растения из справочника.");
    }
    if ((!plant || dirtyFields.current.has("species_id")) && !unknownSpecies && values.species_id !== null && !references.species.some((item) => item.id === values.species_id)) {
      addProblem("species_id", "Выберите вид из справочника или вариант «Вид не подтверждён».");
    }
    if (values.phenophase_id !== null && !references.phenophases.some((item) => item.id === values.phenophase_id)) {
      addProblem("phenophase_id", "Выберите фенофазу из справочника или оставьте её не указанной.");
    }
    setErrors(problems);
    setFieldErrors(nextFieldErrors);
    mutation.reset();
    if (problems.length || !plantingDate || values.status_id === null) return;

    submitting.current = true;
    const payload: PlantWrite = {
      name,
      species_id: unknownSpecies ? null : values.species_id,
      status_id: values.status_id,
      phenophase_id: values.phenophase_id,
      place_description: place,
      planting_date: plantingDate,
      last_pruning_at: pruningDate,
      latitude,
      longitude,
      soil_type: soil,
      soil_moisture_target_percent: moisture,
      use_weather_forecast: values.use_weather_forecast,
    };
    mutation.mutate(plant
      ? Object.fromEntries(Object.entries(payload).filter(([field]) => dirtyFields.current.has(field as keyof FormValues)))
      : payload);
  };

  return (
    <>
    <form onSubmit={handleSubmit} noValidate className="space-y-3">
      <IonNote className="hint">Поля со звёздочкой обязательны. Даты указываются без времени.</IonNote>
      <IonInput label="Название *" labelPlacement="stacked" fill="outline"
        className={invalidClass(fieldErrors.name)} errorText={fieldErrors.name}
        required maxlength={200} value={values.name} disabled={busy}
        onIonInput={(event) => setValue("name", event.detail.value ?? "")} />
      <IonTextarea label="Описание места посадки *" labelPlacement="stacked" fill="outline"
        className={invalidClass(fieldErrors.place_description)} errorText={fieldErrors.place_description}
        required autoGrow value={values.place_description} disabled={busy}
        onIonInput={(event) => setValue("place_description", event.detail.value ?? "")} />
      <IonInput label="Дата посадки *" labelPlacement="stacked" fill="outline"
        className={invalidClass(fieldErrors.planting_date)} errorText={fieldErrors.planting_date}
        type="date" required value={values.planting_date} disabled={busy}
        onIonInput={(event) => setValue("planting_date", event.detail.value ?? "")} />
      <div className="plant-coordinates">
        <IonInput label="Широта *" labelPlacement="stacked" fill="outline"
          className={invalidClass(fieldErrors.latitude)} errorText={fieldErrors.latitude}
          type="number" inputmode="decimal" min={-90} max={90} step="any" required
          value={values.latitude} disabled={busy}
          onIonInput={(event) => setValue("latitude", event.detail.value ?? "")} />
        <IonInput label="Долгота *" labelPlacement="stacked" fill="outline"
          className={invalidClass(fieldErrors.longitude)} errorText={fieldErrors.longitude}
          type="number" inputmode="decimal" min={-180} max={180} step="any" required
          value={values.longitude} disabled={busy}
          onIonInput={(event) => setValue("longitude", event.detail.value ?? "")} />
        <IonButton type="button" fill="outline" className="plant-coordinates__button" disabled={busy}
          onClick={() => setPickerOpen(true)}>
          <IonIcon aria-hidden="true" slot="start" icon={mapOutline} />
          Указать на карте
        </IonButton>
      </div>
      <IonSelect label="Вид растения" labelPlacement="stacked" fill="outline"
        className={invalidClass(fieldErrors.species_id)} errorText={fieldErrors.species_id}
        value={values.species_id ?? ""} disabled={busy || unknownSpecies}
        cancelText="Отмена" okText="Выбрать"
        onIonChange={(event) => setValue("species_id", event.detail.value === "" ? null : Number(event.detail.value))}>
        <IonSelectOption value="">Вид не подтверждён</IonSelectOption>
        {plant?.species && !references.species.some((species) => species.id === plant.species?.id) && (
          <IonSelectOption value={plant.species.id} disabled>{plant.species.name} (в архиве)</IonSelectOption>
        )}
        {references.species.map((species) => (
          <IonSelectOption key={species.id} value={species.id}>{species.name}</IonSelectOption>
        ))}
      </IonSelect>
      <div>
        {(user?.role === "student" || user?.role === "teacher") && <IonButton type="button" fill="clear" disabled={busy}
          routerLink={`/plants/requests/new?type=new_species${plant ? `&plant=${plant.id}` : ""}`}>Запросить новый вид</IonButton>}
        <IonButton type="button" fill="clear" disabled={busy || refreshing} onClick={refreshSpecies}>Обновить виды</IonButton>
      </div>
      {unknownSpecies && (
        <IonNote className="hint">Вид этого растения не подтверждён. Назначить известный вид можно только после одобрения заявки, не через редактирование паспорта.</IonNote>
      )}
      <IonSelect label="Состояние *" labelPlacement="stacked" fill="outline"
        className={invalidClass(fieldErrors.status_id)} errorText={fieldErrors.status_id}
        placeholder="Выберите состояние" value={values.status_id ?? ""} disabled={busy}
        cancelText="Отмена" okText="Выбрать"
        onIonChange={(event) => setValue("status_id", event.detail.value === "" ? null : Number(event.detail.value))}>
        {references.statuses.map((status) => (
          <IonSelectOption key={status.id} value={status.id}>{status.name}</IonSelectOption>
        ))}
      </IonSelect>
      <IonSelect label="Фенофаза" labelPlacement="stacked" fill="outline"
        className={invalidClass(fieldErrors.phenophase_id)} errorText={fieldErrors.phenophase_id}
        value={values.phenophase_id ?? ""} disabled={busy} cancelText="Отмена" okText="Выбрать"
        onIonChange={(event) => setValue("phenophase_id", event.detail.value === "" ? null : Number(event.detail.value))}>
        <IonSelectOption value="">Не указана</IonSelectOption>
        {references.phenophases.map((phase) => (
          <IonSelectOption key={phase.id} value={phase.id}>{phase.name}</IonSelectOption>
        ))}
      </IonSelect>
      <IonInput label="Тип почвы" labelPlacement="stacked" fill="outline"
        className={invalidClass(fieldErrors.soil_type)} errorText={fieldErrors.soil_type}
        maxlength={100} value={values.soil_type} disabled={busy}
        onIonInput={(event) => setValue("soil_type", event.detail.value ?? "")} />
      <IonInput label="Целевая влажность почвы, %" labelPlacement="stacked" fill="outline"
        className={invalidClass(fieldErrors.soil_moisture_target_percent)} errorText={fieldErrors.soil_moisture_target_percent}
        type="number" inputmode="numeric" min={0} max={100} step="1"
        value={values.soil_moisture_target_percent} disabled={busy}
        onIonInput={(event) => setValue("soil_moisture_target_percent", event.detail.value ?? "")} />
      <IonInput label="Дата последнего кронирования" labelPlacement="stacked" fill="outline"
        className={invalidClass(fieldErrors.last_pruning_at)} errorText={fieldErrors.last_pruning_at}
        type="date" value={values.last_pruning_at} disabled={busy}
        onIonInput={(event) => setValue("last_pruning_at", event.detail.value ?? "")} />
      <IonCheckbox checked={values.use_weather_forecast} disabled={busy} labelPlacement="end"
        onIonChange={(event) => setValue("use_weather_forecast", event.detail.checked)}>
        Учитывать прогноз погоды
      </IonCheckbox>
      {plant && <>
        <IonInput label="Дата последнего полива" labelPlacement="stacked" fill="outline"
          readonly value={formatDate(plant.last_watering_at)} />
        <IonNote className="hint">Обновляется по журналу поливов. В паспорте не редактируется.</IonNote>
        <IonInput label="Дата последней подкормки" labelPlacement="stacked" fill="outline"
          readonly value={formatDate(plant.last_fertilizing_at)} />
        <IonNote className="hint">Обновляется по записям об удобрениях в дневнике. В паспорте не редактируется.</IonNote>
      </>}
      {errors.length > 0 && (
        <div role="alert">
          <IonNote color="danger">
            <strong>Проверьте заполнение паспорта:</strong>
            <ul>{errors.map((error) => <li key={error}>{error}</li>)}</ul>
          </IonNote>
        </div>
      )}
      {mutation.isError && <div role="alert"><IonNote color="danger">{plantError(mutation.error)}</IonNote></div>}
      <IonButton type="submit" expand="block" disabled={busy || unavailable}>
        {busy ? <><IonSpinner name="dots" /> Сохранение…</> : "Сохранить паспорт"}
      </IonButton>
      <IonButton expand="block" fill="clear" color="medium" routerLink={cancelLink} routerDirection="back" disabled={busy}>
        Отмена
      </IonButton>
    </form>
    <CoordinatePickerModal
      isOpen={pickerOpen}
      latitude={values.latitude}
      longitude={values.longitude}
      onDismiss={() => setPickerOpen(false)}
      onSelect={(latitude, longitude) => {
        setValue("latitude", String(latitude));
        setValue("longitude", String(longitude));
        setPickerOpen(false);
      }}
    />
    </>
  );
}

export function PlantFormPage() {
  const { id } = useParams<{ id?: string }>();
  const user = useAuthStore((state) => state.user);
  const editing = id !== undefined;
  const staff = user?.role === "teacher" || user?.role === "admin";
  const plantId = Number(id);
  const validId = !!id && /^\d+$/.test(id) && Number.isSafeInteger(plantId) && plantId > 0;
  const canCreate = !!user && (
    (user.role === "teacher" && user.profile.schools.length > 0) ||
    (user.role === "student" && user.profile.classes.length > 0)
  );
  const allowed = !!user && (editing ? validId : canCreate);
  const references = useQuery({
    networkMode: "always",
    queryKey: ["plants", user?.id, "references"],
    queryFn: ({ signal }) => fetchReferences(signal),
    enabled: allowed,
  });
  const plant = useQuery({
    networkMode: "always",
    queryKey: ["plants", user?.id, "detail", plantId, staff],
    queryFn: ({ signal }) => fetchPlant(plantId, staff, signal),
    enabled: allowed && editing,
  });
  useIonViewWillEnter(() => {
    if (allowed) {
      void references.refetch();
      if (editing) void plant.refetch();
    }
  }, [allowed, editing, plant.refetch, references.refetch]);
  const archived = editing && !!plant.data?.archived_at;
  const unavailable = references.isError || !references.data?.statuses.length || (editing && plant.isError);
  const backLink = editing && validId ? `/plants/${plantId}` : "/plants";

  return (
    <IonPage>
      <IonHeader>
        <IonToolbar color="primary">
          <SectionTitle title={editing ? "Редактирование паспорта" : "Новое растение"} />
        </IonToolbar>
      </IonHeader>
      <IonContent className="ion-padding">
        <div className="mx-auto max-w-2xl space-y-3">
          <IonButton fill="clear" color="medium" routerLink={backLink} routerDirection="back">Назад</IonButton>
          {!user ? <IonNote>Войдите в учётную запись для работы с паспортом.</IonNote> :
            editing && !validId ? <div role="alert"><IonNote color="danger">Некорректный номер растения.</IonNote></div> :
            !editing && !canCreate ? (
              <IonNote>Создавать растения могут только учителя, связанные со школой, и ученики, состоящие в классе. Для администратора создание недоступно.</IonNote>
            ) : (
              <>
                {(references.isLoading || (editing && plant.isLoading)) && (
                  <div role="status"><IonSpinner name="crescent" /> Загрузка паспорта и справочников…</div>
                )}
                {editing && plant.isError && <PlantError error={plant.error} retry={() => { void plant.refetch(); }} />}
                {references.isError && <PlantError error={references.error} retry={() => { void references.refetch(); }} />}
                {references.data && references.data.statuses.length === 0 && (
                  <div role="alert">
                    <IonNote color="danger">Справочник состояний пуст. Сохранение недоступно.</IonNote>
                    <IonButton fill="clear" onClick={() => { void references.refetch(); }} disabled={references.isFetching}>Повторить</IonButton>
                  </div>
                )}
                {archived ? <IonNote>Растение находится в архиве. Редактирование паспорта недоступно.</IonNote> :
                  references.data && (!editing || plant.data) && (
                    <PlantForm key={`${user.id}:${id ?? "new"}`} plant={editing ? plant.data : undefined}
                      references={references.data} unavailable={unavailable} refreshing={references.isFetching}
                      refreshSpecies={() => { void references.refetch(); if (editing) void plant.refetch(); }} />
                  )}
              </>
            )}
        </div>
      </IonContent>
    </IonPage>
  );
}
