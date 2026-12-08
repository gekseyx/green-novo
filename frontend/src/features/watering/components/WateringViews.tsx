import { IonButton, IonChip, IonIcon } from "@ionic/react";
import { useState, type FormEvent } from "react";
import { calendarClearOutline, checkmarkOutline, chevronBackOutline, chevronForwardOutline, createOutline, leaf, leafOutline, locationOutline, settingsOutline, waterOutline } from "ionicons/icons";
import { WeatherForecast } from "./WeatherForecast";
import { formatDate as dateLabel, formatDateTime as dateTimeLabel, getStatus as scheduleStatus, plannedOn } from "../model/watering";
import type { Plant, Schedule, ScheduleValues } from "../model/watering";
import "./watering.css";

type ScheduleEntry = { plant: Plant; schedule: Schedule };

const dayKey = (value: Date | string) => {
  const d = new Date(value);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
const statusText = { today: "Поливать сегодня", overdue: "Просрочено", normal: "В норме", just: "Только что полили" };
const statusColor = { today: "warning", overdue: "danger", normal: "success", just: "success" };
function PlantIcon() { return <span className="watering-plant-icon"><IonIcon icon={leafOutline} aria-hidden="true" /></span>; }
function Back({ onClick }: { onClick: () => void }) { return <button type="button" className="watering-back" onClick={onClick}><IonIcon icon={chevronBackOutline} aria-hidden="true" /> Назад</button>; }

// Главный экран полива: фильтры, поиск и растения без расписания.
export function WateringList({ plants, schedules, onOpen, onAssign, filter, setFilter, query, setQuery, sort, setSort }: { plants: Plant[]; schedules: Schedule[]; onOpen: (id: string) => void; onAssign: (id: string) => void; filter: "today" | "all"; setFilter: (value: "today" | "all") => void; query: string; setQuery: (value: string) => void; sort: string; setSort: (value: string) => void }) {
  const entries = schedules.flatMap(schedule => {
    const plant = plants.find(p => p.id === schedule.plantId);
    return plant ? [{ plant, schedule }] : [];
  });
  const due = entries.filter(({ schedule }) => ["today", "overdue"].includes(scheduleStatus(schedule))).length;
  const done = entries.filter(({ schedule }) => scheduleStatus(schedule) === "just").length;
  const shown = entries.filter(({ plant, schedule }) => (filter === "all" || scheduleStatus(schedule) === "today") && plant.name.toLocaleLowerCase("ru").includes(query.toLocaleLowerCase("ru"))).sort((a, b) => sort === "name" ? a.plant.name.localeCompare(b.plant.name, "ru") : sort === "interval" ? a.schedule.interval - b.schedule.interval : new Date(a.schedule.next).getTime() - new Date(b.schedule.next).getTime());
  const missing = plants.filter(p => p.status !== "dead" && !schedules.some(s => s.plantId === p.id) && p.name.toLocaleLowerCase("ru").includes(query.toLocaleLowerCase("ru")));
  return <div className="watering-view">
    <div className="watering-section-heading"><h1>Расписания полива</h1><span>{entries.length} объектов</span></div>
    <section className="watering-summary"><span>Сегодня · {dateLabel(new Date().toISOString())}</span><strong>{due ? `Нужно полить: ${due}` : "На сегодня всё полито"}</strong><span>Растения под вашим уходом</span><div className="watering-progress"><span style={{ width: `${due + done ? Math.round(done / (due + done) * 100) : 0}%` }} /></div><small>Выполнено {done} из {due + done}</small></section>
    <div className="watering-filters">{([ ["today", "Сегодня"], ["all", "Все"] ] as const).map(([value, label]) => <IonChip key={value} className={`watering-filter ${filter === value ? "selected" : ""}`} onClick={() => setFilter(value)} role="button" tabIndex={0} aria-pressed={filter === value} onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setFilter(value); } }}>{label}</IonChip>)}</div>
    <WeatherForecast />
    <div className="watering-search"><input aria-label="Поиск растения" placeholder="Поиск растения" value={query} onChange={e => setQuery(e.target.value)} /><select aria-label="Сортировка" value={sort} onChange={e => setSort(e.target.value)}><option value="date">По дате полива</option><option value="name">По растению</option><option value="interval">По интервалу</option></select></div>
    <div className="watering-list">{shown.length ? shown.map(({ plant, schedule }) => <button className="watering-row" key={schedule.id} onClick={() => onOpen(plant.id)}><PlantIcon /><span className="watering-row-label"><strong>{plant.name}</strong><small>{plant.place} · Каждые {schedule.interval} дн.</small></span><IonIcon icon={chevronForwardOutline} aria-hidden="true" /></button>) : <div className="watering-empty">Нет расписаний по выбранному фильтру</div>}</div>
    {missing.length > 0 && <section className="watering-missing"><h2>Требуют настройки ({missing.length})</h2>{missing.map(plant => <div className="watering-missing-row" key={plant.id}><button className="watering-missing-plant" onClick={() => onOpen(plant.id)}><PlantIcon /><span><strong>{plant.name}</strong><small>{plant.place}</small><IonChip color="danger" className="watering-status">! Нет расписания</IonChip></span></button><IonChip className="watering-assign" role="button" tabIndex={0} onClick={() => onAssign(plant.id)} onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onAssign(plant.id); } }}>Назначить</IonChip></div>)}</section>}
  </div>;
}

// Карточка растения с расписанием или предупреждением о его отсутствии.
export function PlantDetail({ plant, schedule, onBack, onEdit, onWater, onHistory, onAssign }: { plant: Plant; schedule?: Schedule; onBack: () => void; onEdit: () => void; onWater: () => void; onHistory: () => void; onAssign: () => void }) {
  const days = Array.from({ length: 11 }, (_, i) => { const d = new Date(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() + i - 5); return d; });
  const facts = schedule ? [{ label: "Место", value: plant.place, icon: locationOutline }, { label: "Интервал полива", value: `Каждые ${schedule.interval} дн.`, icon: calendarClearOutline }, { label: "Объём воды", value: `${schedule.volume} мл`, icon: waterOutline }] : [{ label: "Место", value: plant.place, icon: locationOutline }];
  return <div className="watering-view"><Back onClick={onBack} /><div className="watering-detail-heading"><h1>{plant.name}</h1>{schedule && <IonButton fill="clear" aria-label="Редактировать расписание" title="Редактировать расписание" onClick={onEdit}><IonIcon slot="icon-only" icon={createOutline} /></IonButton>}</div><div className="watering-hero"><IonIcon icon={leaf} aria-hidden="true" /></div>
    <div className="watering-facts">{facts.map(f => <div className="watering-fact" key={f.label}><span><IonIcon icon={f.icon} aria-hidden="true" />{f.label}</span><strong>{f.value}</strong></div>)}{schedule && <><div className="watering-fact"><span><IonIcon icon={leafOutline} aria-hidden="true" />Статус</span><IonChip color={statusColor[scheduleStatus(schedule)]} className="watering-status">{statusText[scheduleStatus(schedule)]}</IonChip></div>{(schedule.soil || schedule.moisture || schedule.notes) && <div className="watering-optional">{schedule.soil && <div className="watering-fact"><span>Тип почвы</span><strong>{schedule.soil}</strong></div>}{schedule.moisture && <div className="watering-fact"><span>Минимальная влажность</span><strong>{schedule.moisture}%</strong></div>}{schedule.notes && <div className="watering-fact"><span>Заметки</span><strong>{schedule.notes}</strong></div>}</div>}</>}</div>
    {schedule ? <><section className="watering-timeline"><div className="watering-timeline-heading"><strong>Полив</strong><span>−5 дней … +5 дней</span></div><div className="watering-timeline-days" tabIndex={0} role="region" aria-label="Даты полива">{days.map(d => { const complete = schedule.logs.some(log => dayKey(log.at) === dayKey(d)); return <div className="watering-timeline-day" key={dayKey(d)}><small>{d.toLocaleDateString("ru-RU", { weekday: "short" })}</small><span className={`watering-timeline-date ${plannedOn(schedule, d) ? "planned" : ""} ${complete ? "completed" : ""} ${dayKey(d) === dayKey(new Date()) ? "current" : ""}`}>{d.getDate()}</span><span className="watering-timeline-marker">{complete ? <IonIcon icon={checkmarkOutline} /> : plannedOn(schedule, d) ? <IonIcon icon={waterOutline} /> : null}</span></div>; })}</div><div className="watering-timeline-legend"><span><IonIcon icon={waterOutline} /> Полив по плану</span><span><IonIcon icon={checkmarkOutline} /> Выполнено</span></div></section><div className="watering-actions"><IonButton onClick={onWater}>Отметить полив</IonButton><IonButton fill="outline" onClick={onHistory}>Журнал поливов</IonButton></div></> : <><div className="watering-warning"><strong>Нет расписания полива</strong><p>Растение может пересохнуть.</p></div><div className="watering-actions"><IonButton onClick={onAssign}>Назначить расписание</IonButton><IonButton fill="outline" onClick={onWater}>Отметить полив</IonButton></div></>}
  </div>;
}

// Настройка или изменение расписания, растение и место неизменяемы.
export function ScheduleForm({ plant, schedule, onBack, onSave }: { plant: Plant; schedule?: Schedule; onBack: () => void; onSave: (values: ScheduleValues) => void }) {
  const [interval, setInterval] = useState(String(schedule?.interval ?? plant.interval));
  const [volume, setVolume] = useState(String(schedule?.volume ?? plant.volume));
  const [time, setTime] = useState(schedule?.time ?? "09:00");
  const [soil, setSoil] = useState(schedule?.soil ?? "");
  const [moisture, setMoisture] = useState(schedule?.moisture ?? "");
  const [notes, setNotes] = useState(schedule?.notes ?? "");
  const [weather, setWeather] = useState(schedule?.weather ?? true);
  function submit(e: FormEvent<HTMLFormElement>) { e.preventDefault(); const days = Number(interval), amount = Number(volume); if (!Number.isInteger(days) || days < 1 || volume.trim() === "" || !Number.isFinite(amount) || amount < 0) return; onSave({ interval: days, volume: amount, time, soil, moisture, notes, weather }); }
  return <div className="watering-view"><Back onClick={onBack} /><h1 className="watering-view-title">{schedule ? "Редактировать расписание" : "Новое расписание"}</h1><form className="watering-form" onSubmit={submit}><div className="watering-form-grid"><label>Растение<input value={plant.name} readOnly /></label><label>Кабинет / место<input value={plant.place} readOnly /></label>{!schedule && <div className="watering-norm">Норма из справочника: каждые {plant.interval} дн. · {plant.volume} мл</div>}<label>Интервал полива, дней<input type="number" min="1" step="1" required value={interval} onChange={e => setInterval(e.target.value)} /></label><label>Объём воды, мл<input type="number" min="0" required value={volume} onChange={e => setVolume(e.target.value)} /></label><label>Время напоминания<input type="time" value={time} onChange={e => setTime(e.target.value)} /></label><label>Тип почвы<select value={soil} onChange={e => setSoil(e.target.value)}><option value="">Не указан</option>{["Песчаная", "Супесчаная", "Суглинистая", "Глинистая"].map(type => <option key={type}>{type}</option>)}</select></label><label>Минимальная влажность, %<input type="number" min="0" max="100" value={moisture} onChange={e => setMoisture(e.target.value)} /></label><label className="watering-checkbox"><input type="checkbox" checked={weather} onChange={e => setWeather(e.target.checked)} /> Учитывать погоду</label><label className="watering-wide">Заметки<textarea value={notes} onChange={e => setNotes(e.target.value)} placeholder="Например, поливать у корней" /></label></div><div className="watering-actions"><IonButton type="submit">Сохранить</IonButton><IonButton fill="outline" onClick={onBack}>Отмена</IonButton></div></form></div>;
}

// Журнал поливов выбранного растения.
export function WateringHistory({ plant, schedule, onBack }: { plant: Plant; schedule: Schedule; onBack: () => void }) {
  const [from, setFrom] = useState(""); const [to, setTo] = useState("");
  const logs = [...schedule.logs].filter(log => (!from || dayKey(log.at) >= from) && (!to || dayKey(log.at) <= to)).sort((a, b) => b.at.localeCompare(a.at));
  return <div className="watering-view"><Back onClick={onBack} /><h1 className="watering-view-title">Журнал поливов</h1><p className="watering-muted">{plant.name}</p><div className="watering-date-filters"><label>С <input type="date" value={from} onChange={e => setFrom(e.target.value)} /></label><label>По <input type="date" value={to} onChange={e => setTo(e.target.value)} /></label><IonButton fill="clear" onClick={() => { setFrom(""); setTo(""); }}>Сбросить</IonButton></div><div className="watering-list">{logs.length ? logs.map((log, index) => <div className="watering-history-row" key={`${log.at}-${index}`}><strong>{dateTimeLabel(log.at)}</strong><span>{log.by}</span></div>) : <div className="watering-empty">Записей пока нет</div>}</div></div>;
}

// Календарь с переключением месяцев и выбором дня.
export function WateringCalendar({ plants, schedules, onBack, onOpen, onSettings }: { plants: Plant[]; schedules: Schedule[]; onBack: () => void; onOpen: (id: string) => void; onSettings: () => void }) {
  const [month, setMonth] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const [selected, setSelected] = useState(() => new Date());
  const start = (new Date(month.getFullYear(), month.getMonth(), 1).getDay() + 6) % 7;
  const days = Array.from({ length: new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate() }, (_, i) => new Date(month.getFullYear(), month.getMonth(), i + 1));
  const events: ScheduleEntry[] = schedules.flatMap(schedule => { const plant = plants.find(p => p.id === schedule.plantId); return plant && plannedOn(schedule, selected) ? [{ plant, schedule }] : []; });
  function move(delta: number) { const next = new Date(month.getFullYear(), month.getMonth() + delta, 1); setMonth(next); setSelected(next); }
  return <div className="watering-view"><Back onClick={onBack} /><div className="watering-detail-heading"><h1>Календарь полива</h1><IonButton fill="clear" title="Настройки уведомлений" aria-label="Настройки уведомлений" onClick={onSettings}><IonIcon slot="icon-only" icon={settingsOutline} /></IonButton></div><div className="watering-calendar"><div className="watering-calendar-toolbar"><strong>{month.toLocaleDateString("ru-RU", { month: "long", year: "numeric" })}</strong><IonButton fill="clear" aria-label="Предыдущий месяц" onClick={() => move(-1)}><IonIcon slot="icon-only" icon={chevronBackOutline} /></IonButton><IonButton fill="clear" aria-label="Следующий месяц" onClick={() => move(1)}><IonIcon slot="icon-only" icon={chevronForwardOutline} /></IonButton></div><div className="watering-calendar-grid">{["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"].map(d => <span key={d} className="watering-weekday">{d}</span>)}{Array.from({ length: start }, (_, i) => <span key={`blank-${i}`} />)}{days.map(d => <button key={dayKey(d)} aria-label={d.toLocaleDateString("ru-RU")} aria-pressed={dayKey(d) === dayKey(selected)} className={`watering-calendar-day ${schedules.some(s => plannedOn(s, d)) ? "planned" : ""} ${dayKey(d) === dayKey(selected) ? "selected" : ""}`} onClick={() => setSelected(d)}>{d.getDate()}</button>)}</div><IonChip color="primary">Полив по плану</IonChip><h2 className="watering-calendar-date">{selected.toLocaleDateString("ru-RU", { day: "numeric", month: "long", weekday: "long" })}</h2>{events.length ? events.map(({ plant, schedule }) => <button className="watering-row" key={schedule.id} onClick={() => onOpen(plant.id)}><PlantIcon /><span className="watering-row-label"><strong>{plant.name}</strong><small>{plant.place} · {schedule.volume} мл</small></span><IonIcon icon={chevronForwardOutline} /></button>) : <div className="watering-empty">На этот день поливов нет</div>}</div></div>;
}
