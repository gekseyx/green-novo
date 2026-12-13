import { IonAlert, IonButton, IonButtons, IonChip, IonContent, IonHeader, IonIcon, IonInput, IonItem, IonLabel, IonList, IonPage, IonSearchbar, IonSegment, IonSegmentButton, IonTextarea, IonTitle, IonToolbar, useIonViewWillLeave } from "@ionic/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { calendarClearOutline, chevronBackOutline, chevronForwardOutline, leafOutline } from "ionicons/icons";
import { isAxiosError } from "axios";
import { useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { fetchPlants } from "../../plants/api";
import { useAuthStore } from "../../../shared/stores/auth";
import { assignScheduleFromNorm, cancelWatering, createSchedule, fetchAllWateringLogs, markPlantWatered, updateSchedule } from "../api";
import { WeatherForecast } from "../components/WeatherForecast";
import { CancelWateringRequest } from "../components/CancelWateringRequest";
import { plannedOn, type Schedule } from "../model/watering";
import type { Plant } from "../../../shared/api/types";
import { useSchedules } from "../useSchedules";
import "../components/watering.css";

type View = "list" | "detail" | "history" | "edit" | "calendar" | "cancel-request" | "cancel-direct";
type FormMode = { kind: "create" } | { kind: "edit"; scheduleId: number };
type WateringAction = {
  action: "water" | "assign" | "edit" | "create" | "cancel";
  plantId: number;
  navigationVersion: number;
  scheduleId?: number;
  logId?: number;
  reason?: string;
  interval: string;
  volume: string;
  notes: string;
};
const labels = { in_schedule: "В норме", watering_today: "Поливать сегодня", overdue: "Просрочено", just_watered: "Недавно полито" };

function LiveCalendar({ plants, schedules, onBack, onOpen }: { plants: Plant[]; schedules: Schedule[]; onBack: () => void; onOpen: (id: number) => void }) {
  const [month, setMonth] = useState(() => new Date(new Date().getFullYear(), new Date().getMonth(), 1));
  const [selected, setSelected] = useState(() => new Date());
  const first = (new Date(month.getFullYear(), month.getMonth(), 1).getDay() + 6) % 7;
  const days = Array.from({ length: new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate() }, (_, i) => new Date(month.getFullYear(), month.getMonth(), i + 1));
  const same = (a: Date, b: Date) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
  const events = schedules.filter((item) => plannedOn(item, selected));
  const move = (delta: number) => { const next = new Date(month.getFullYear(), month.getMonth() + delta, 1); setMonth(next); setSelected(next); };
  return <div className="watering-view">
    <IonButton className="watering-back" fill="clear" onClick={onBack}><IonIcon slot="start" icon={chevronBackOutline} />Назад</IonButton>
    <h1 className="watering-view-title">Календарь полива</h1>
    <div className="watering-calendar">
      <div className="watering-calendar-toolbar"><strong>{month.toLocaleDateString("ru-RU", { month: "long", year: "numeric" })}</strong><IonButton fill="clear" aria-label="Предыдущий месяц" onClick={() => move(-1)}><IonIcon slot="icon-only" icon={chevronBackOutline} /></IonButton><IonButton fill="clear" aria-label="Следующий месяц" onClick={() => move(1)}><IonIcon slot="icon-only" icon={chevronForwardOutline} /></IonButton></div>
      <div className="watering-calendar-grid">{["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"].map((day) => <span key={day} className="watering-weekday">{day}</span>)}{Array.from({ length: first }, (_, i) => <span key={`empty-${i}`} />)}{days.map((day) => <IonButton fill="clear" key={day.toISOString()} aria-label={day.toLocaleDateString("ru-RU")} aria-pressed={same(day, selected)} className={`watering-calendar-day ${schedules.some((item) => plannedOn(item, day)) ? "planned" : ""} ${same(day, selected) ? "selected" : ""}`} onClick={() => setSelected(day)}>{day.getDate()}</IonButton>)}</div>
      <IonChip color="primary">Полив по плану</IonChip><h2 className="watering-calendar-date">{selected.toLocaleDateString("ru-RU", { day: "numeric", month: "long", weekday: "long" })}</h2>
      {events.length ? <IonList>{events.map((item) => { const plant = plants.find((p) => String(p.id) === item.plantId); return plant ? <IonItem button key={item.id} onClick={() => onOpen(plant.id)}><IonLabel><h3>{plant.name}</h3><p>{plant.place_description}</p></IonLabel></IonItem> : null; })}</IonList> : <div className="watering-empty">На этот день поливов нет</div>}
    </div>
  </div>;
}

function errorText(error: unknown) {
  if (isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.join(" ");
  }
  return "Не удалось выполнить действие. Попробуйте ещё раз.";
}

// Реальные данные паспортизации и полива; локальные фикстуры здесь не используются.
export function LiveWateringPage({ tabPress }: { tabPress: number }) {
  const user = useAuthStore((state) => state.user);
  const queryClient = useQueryClient();
  const schedulesQuery = useSchedules();
  const plantsQuery = useQuery({ queryKey: ["watering-plants", user?.id], queryFn: ({ signal }) => fetchPlants("active", signal), enabled: Boolean(user) });
  const [view, setView] = useState<View>("list");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [filter, setFilter] = useState<"today" | "all">("today");
  const [search, setSearch] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [interval, setInterval] = useState("");
  const [volume, setVolume] = useState("");
  const [notes, setNotes] = useState("");
  const [cancelTarget, setCancelTarget] = useState<{ plantId: number; wateredAt: string } | null>(null);
  const [cancelReason, setCancelReason] = useState("");
  const [formMode, setFormMode] = useState<FormMode | null>(null);
  const navigationVersion = useRef(0);

  // Отложенные ответы не должны менять экран после ухода с вкладки.
  useIonViewWillLeave(() => { navigationVersion.current += 1; });
  useLayoutEffect(() => {
    navigationVersion.current += 1;
    setView("list");
    setSelectedId(null);
    setError(null);
    setConfirm(false);
  }, [tabPress]);
  const plants = plantsQuery.data ?? [];
  const schedules = schedulesQuery.data ?? [];
  const plant = plants.find((item) => item.id === selectedId);
  const schedule = schedules.find((item) => item.plant === selectedId);
  const lastWateredAt = [schedule?.last_watered_at, plant?.last_watering_at]
    .filter((value): value is string => typeof value === "string" && Number.isFinite(Date.parse(value)))
    .sort((a, b) => Date.parse(b) - Date.parse(a))[0] ?? null;
  const recentlyWatered = Boolean(lastWateredAt && Date.now() - new Date(lastWateredAt).getTime() < 24 * 60 * 60 * 1000);
  const canEdit = user?.role === "teacher";
  const canWater = Boolean(plant && (user?.role === "teacher" || (user?.role === "student" && (!plant.responsible_user || String(plant.responsible_user.user_id) === String(user.id)))));
  const logs = useQuery({ queryKey: ["watering-logs", user?.id, selectedId], queryFn: ({ signal }) => fetchAllWateringLogs(selectedId!, signal), enabled: (view === "history" || view === "cancel-direct") && selectedId !== null });
  const targetLog = cancelTarget && logs.data?.find((log) => !log.cancelled_at && Date.parse(log.watered_at) === Date.parse(cancelTarget.wateredAt));
  const refresh = async () => { await Promise.all([queryClient.invalidateQueries({ queryKey: ["watering-schedules"] }), queryClient.invalidateQueries({ queryKey: ["watering-plants"] }), queryClient.invalidateQueries({ queryKey: ["watering-logs"] })]); };
  const mutation = useMutation({ mutationFn: async (request: WateringAction) => {
    if (request.action === "water") return markPlantWatered(request.plantId);
    if (request.action === "assign") return assignScheduleFromNorm(request.plantId);
    if (request.action === "cancel") {
      if (request.logId == null || !request.reason?.trim()) throw new Error("Укажите причину отмены.");
      return cancelWatering(request.plantId, request.logId, request.reason.trim());
    }
    const days = Number(request.interval), amount = request.volume.trim() === "" ? null : Number(request.volume);
    if (!Number.isInteger(days) || days < 1 || (amount !== null && (!Number.isInteger(amount) || amount < 0))) throw new Error("Проверьте интервал и объём воды.");
    if (request.action === "create") return createSchedule({ plant: request.plantId, interval_days: days, water_amount_ml: amount, notes: request.notes });
    if (request.scheduleId == null) throw new Error("Расписание не найдено");
    return updateSchedule(request.scheduleId, { interval_days: days, water_amount_ml: amount, notes: request.notes });
  }, onSuccess: async (_result, request) => {
    await refresh();
    if (request.navigationVersion === navigationVersion.current) { setView("detail"); setError(null); }
  }, onError: (err, request) => {
    if (request.navigationVersion === navigationVersion.current) setError(err instanceof Error && !isAxiosError(err) ? err.message : errorText(err));
  } });
  const due = schedules.filter((item) => item.status === "watering_today" || item.status === "overdue");
  const shown = schedules.filter((item) => (filter === "all" || item.status === "watering_today" || item.status === "overdue") && plants.some((p) => p.id === item.plant && p.name.toLocaleLowerCase("ru").includes(search.toLocaleLowerCase("ru"))));
  const missing = plants.filter((item) => !schedules.some((s) => s.plant === item.id) && item.name.toLocaleLowerCase("ru").includes(search.toLocaleLowerCase("ru")));
  function navigate(nextView: View) { navigationVersion.current += 1; setError(null); setView(nextView); }
  const back = () => navigate(view === "detail" || view === "calendar" ? "list" : "detail");
  function open(id: number) { setSelectedId(id); navigate("detail"); }
  function edit() { if (!schedule) return; setFormMode({ kind: "edit", scheduleId: schedule.id }); setInterval(String(schedule.interval_days)); setVolume(schedule.water_amount_ml == null ? "" : String(schedule.water_amount_ml)); setNotes(schedule.notes); navigate("edit"); }
  function create() { setFormMode({ kind: "create" }); setInterval(plant?.species?.watering_interval_days?.toString() ?? ""); setVolume(plant?.species?.watering_norm_ml?.toString() ?? ""); setNotes(""); navigate("edit"); }
  function perform(action: WateringAction["action"], scheduleId?: number) {
    if (!plant) return;
    mutation.mutate({ action, plantId: plant.id, navigationVersion: navigationVersion.current, scheduleId, interval, volume, notes });
  }
  function submit(event: FormEvent) { event.preventDefault(); if (formMode) perform(formMode.kind, formMode.kind === "edit" ? formMode.scheduleId : undefined); }
  function openCancellation() {
    if (!plant || !lastWateredAt) return;
    setCancelTarget({ plantId: plant.id, wateredAt: lastWateredAt });
    setCancelReason("");
    navigate("cancel-direct");
  }
  function submitCancellation(event: FormEvent) {
    event.preventDefault();
    if (!plant || !cancelTarget || cancelTarget.plantId !== plant.id || !targetLog || logs.isFetching || !cancelReason.trim()) return;
    mutation.mutate({ action: "cancel", plantId: plant.id, navigationVersion: navigationVersion.current, logId: targetLog.id, reason: cancelReason, interval, volume, notes });
  }
  const calendarSchedules = schedules.filter((item) => item.plant && item.next_watering_date).map((item) => ({ id: String(item.id), plantId: String(item.plant), interval: item.interval_days, volume: item.water_amount_ml ?? 0, next: `${item.next_watering_date}T12:00:00`, last: item.last_watered_at, time: "", notes: item.notes, soil: "", moisture: "", weather: item.weather_adjustment_enabled, logs: [] }));

  return <IonPage><IonHeader><IonToolbar color="primary"><IonTitle>Полив</IonTitle><IonButtons slot="end"><IonButton aria-label="Календарь полива" title="Календарь полива" onClick={() => navigate("calendar")}><IonIcon slot="icon-only" icon={calendarClearOutline} /></IonButton></IonButtons></IonToolbar></IonHeader><IonContent className="ion-padding">
    {(plantsQuery.isPending || schedulesQuery.isPending) ? <div className="watering-view" role="status">Загрузка...</div> : (plantsQuery.isError || schedulesQuery.isError) ? <div className="watering-view" role="alert">Не удалось загрузить данные. <IonButton fill="clear" onClick={() => { void plantsQuery.refetch(); void schedulesQuery.refetch(); }}>Повторить</IonButton></div> : <>
      {view === "list" && <div className="watering-view">
        <div className="watering-section-heading"><h1>Расписания полива</h1><span>{schedules.length} объектов</span></div>
        <section className="watering-summary" role={due.length ? "status" : undefined}><span>Сегодня</span><strong>{due.length ? `Нужно полить: ${due.length}` : "На сегодня всё полито"}</strong></section>
        <IonSegment className="watering-filters" value={filter} onIonChange={(event) => { if (event.detail.value === "today" || event.detail.value === "all") setFilter(event.detail.value); }}>
          <IonSegmentButton value="today"><IonLabel>Сегодня</IonLabel></IonSegmentButton><IonSegmentButton value="all"><IonLabel>Все</IonLabel></IonSegmentButton>
        </IonSegment>
        <WeatherForecast />
        <IonSearchbar className="watering-search" aria-label="Поиск растения" placeholder="Поиск растения" value={search} onIonInput={(event) => setSearch(event.detail.value ?? "")} />
        {shown.length ? <IonList className="watering-list">{shown.map((item) => { const p = plants.find((plantItem) => plantItem.id === item.plant)!; return <IonItem button key={item.id} onClick={() => open(p.id)}><IonIcon slot="start" icon={leafOutline} color="primary" /><IonLabel><h3>{p.name}</h3><p>{p.place_description} · Каждые {item.interval_days} дн.</p></IonLabel></IonItem>; })}</IonList> : <div className="watering-empty">Нет расписаний по выбранному фильтру</div>}
        {missing.length > 0 && <section className="watering-missing"><h2>Требуют настройки ({missing.length})</h2><IonList className="watering-list">{missing.map((p) => <IonItem button key={p.id} onClick={() => open(p.id)}><IonIcon slot="start" icon={leafOutline} color="primary" /><IonLabel><h3>{p.name}</h3><p>{p.place_description}</p></IonLabel><IonChip slot="end" color="danger">Нет расписания</IonChip></IonItem>)}</IonList></section>}
      </div>}
      {view === "calendar" && <LiveCalendar plants={plants} schedules={calendarSchedules} onBack={() => navigate("list")} onOpen={open} />}
      {view === "detail" && plant && <div className="watering-view">
        <IonButton className="watering-back" fill="clear" onClick={back}><IonIcon slot="start" icon={chevronBackOutline} />Назад</IonButton>
        <div className="watering-detail-heading"><h1>{plant.name}</h1>{schedule && canEdit && <IonButton fill="clear" onClick={edit}>Изменить</IonButton>}</div>
        <div className="watering-list"><div className="watering-history-row"><span>Место</span><strong>{plant.place_description}</strong></div>
          {schedule ? <><div className="watering-history-row"><span>Интервал</span><strong>Каждые {schedule.interval_days} дн.</strong></div><div className="watering-history-row"><span>Объём воды</span><strong>{schedule.water_amount_ml == null ? "Не указан" : `${schedule.water_amount_ml} мл`}</strong></div><div className="watering-history-row"><span>Статус</span><strong>{schedule.status ? labels[schedule.status] : "Нет даты"}</strong></div><div className="watering-history-row"><span>Следующий полив</span><strong>{schedule.next_watering_date ?? "Не указан"}</strong></div></> : <div className="watering-empty">Нет расписания</div>}
        </div>
        <div className="watering-actions">
          {canWater && (recentlyWatered ? <IonButton color="danger" disabled={mutation.isPending} onClick={() => user?.role === "student" ? navigate("cancel-request") : openCancellation()}>{user?.role === "student" ? "Заявка на отмену" : "Отменить полив"}</IonButton> : <IonButton disabled={mutation.isPending} onClick={() => setConfirm(true)}>Отметить полив</IonButton>)}
          {!schedule && canWater && <IonButton fill="outline" disabled={mutation.isPending} onClick={() => canEdit ? create() : perform("assign")}>Назначить расписание</IonButton>}
          <IonButton fill="outline" onClick={() => navigate("history")}>Журнал поливов</IonButton>
        </div>
      </div>}
      {view === "cancel-request" && plant && lastWateredAt && <CancelWateringRequest key={`${plant.id}-${lastWateredAt}`} plantId={plant.id} name={plant.name} place={plant.place_description} wateredAt={lastWateredAt} onBack={() => navigate("detail")} />}
      {view === "cancel-direct" && plant && cancelTarget && <div className="watering-view">
        <IonButton className="watering-back" fill="clear" onClick={back}><IonIcon slot="start" icon={chevronBackOutline} />Назад</IonButton>
        <h1>Отмена полива</h1>
        <IonList className="watering-list"><IonItem><IonLabel><h3>{plant.name}</h3><p>{plant.place_description}</p></IonLabel></IonItem><IonItem><IonLabel>Отметка сделана</IonLabel><IonLabel slot="end">{new Date(cancelTarget.wateredAt).toLocaleString("ru-RU")}</IonLabel></IonItem></IonList>
        <form className="watering-form" onSubmit={submitCancellation}>
          <IonTextarea label="Причина отмены" labelPlacement="stacked" fill="outline" required value={cancelReason} onIonInput={(event) => setCancelReason(event.detail.value ?? "")} />
          {logs.isError ? <p role="alert">Не удалось загрузить журнал. <IonButton fill="clear" onClick={() => void logs.refetch()}>Повторить</IonButton></p> : !logs.isFetching && !targetLog ? <p role="alert">Отметка изменилась или недоступна. Вернитесь к растению и обновите данные.</p> : null}
          <div className="watering-actions"><IonButton type="submit" color="danger" disabled={mutation.isPending || logs.isFetching || logs.isError || !targetLog || !cancelReason.trim()}>Отменить полив</IonButton><IonButton fill="outline" disabled={mutation.isPending} onClick={back}>Назад</IonButton></div>
        </form>
      </div>}
      {view === "history" && plant && <div className="watering-view"><IonButton className="watering-back" fill="clear" onClick={back}><IonIcon slot="start" icon={chevronBackOutline} />Назад</IonButton><h1>Журнал поливов</h1><p>{plant.name}</p>{logs.isPending ? <p>Загрузка...</p> : logs.isError ? <p role="alert">Не удалось загрузить журнал. <IonButton fill="clear" onClick={() => void logs.refetch()}>Повторить</IonButton></p> : logs.data.length ? <IonList className="watering-list">{logs.data.map((item) => <IonItem key={item.id}><IonLabel><h3>{new Date(item.watered_at).toLocaleString("ru-RU")}</h3><p>Пользователь №{item.watered_by}</p>{item.cancelled_at && <><p>Отменено: {new Date(item.cancelled_at).toLocaleString("ru-RU")}</p>{item.cancelled_by != null && <p>Отменил: пользователь №{item.cancelled_by}</p>}<p>Причина: {item.cancellation_reason}</p></>}</IonLabel></IonItem>)}</IonList> : <div className="watering-empty">Записей пока нет</div>}</div>}
      {view === "edit" && plant && canEdit && <div className="watering-view">
        <IonButton className="watering-back" fill="clear" onClick={back}><IonIcon slot="start" icon={chevronBackOutline} />Назад</IonButton><h1>{formMode?.kind === "edit" ? "Редактировать расписание" : "Назначить расписание"}</h1>
        <form className="watering-form" onSubmit={submit}><div className="watering-form-grid">
          <IonInput label="Растение" labelPlacement="stacked" value={plant.name} readonly />
          <IonInput label="Место" labelPlacement="stacked" value={plant.place_description} readonly />
          <IonInput label="Интервал полива, дней" labelPlacement="stacked" type="number" min="1" step="1" required value={interval} onIonInput={(e) => setInterval(String(e.detail.value ?? ""))} />
          <IonInput label="Объём воды, мл" labelPlacement="stacked" type="number" min="0" step="1" value={volume} onIonInput={(e) => setVolume(String(e.detail.value ?? ""))} />
          <IonTextarea className="watering-wide" label="Заметки" labelPlacement="stacked" fill="outline" value={notes} onIonInput={(e) => setNotes(String(e.detail.value ?? ""))} />
        </div><div className="watering-actions"><IonButton type="submit" disabled={mutation.isPending}>Сохранить</IonButton><IonButton fill="outline" onClick={back}>Отмена</IonButton></div></form>
      </div>}
    </>}
  </IonContent><IonAlert isOpen={Boolean(error)} header="Ошибка" message={error ?? ""} buttons={["Закрыть"]} onDidDismiss={() => setError(null)} /><IonAlert isOpen={confirm} header="Отметить полив?" message={plant ? `Подтвердите полив растения «${plant.name}».` : ""} buttons={[{ text: "Отмена", role: "cancel" }, { text: "Да, полили", handler: () => perform("water") }]} onDidDismiss={() => setConfirm(false)} /></IonPage>;
}
