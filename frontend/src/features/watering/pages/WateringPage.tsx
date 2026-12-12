import { IonAlert, IonButton, IonButtons, IonContent, IonHeader, IonIcon, IonPage, IonTitle, IonToast, IonToggle, IonToolbar } from "@ionic/react";
import { calendarClearOutline, chevronBackOutline } from "ionicons/icons";
import { useState } from "react";
import { PlantDetail, ScheduleForm, WateringCalendar, WateringHistory, WateringList } from "../components/WateringViews";
import { scheduleForPlant, useWatering, type ScheduleValues } from "../model/watering";

type View = "list" | "detail" | "form" | "history" | "calendar" | "settings";

export function WateringPage() {
  const { plants, schedules, notifications, setNotifications, saveSchedule, markWatered, error, clearError } = useWatering();
  const [view, setView] = useState<View>("list");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detailOrigin, setDetailOrigin] = useState<"list" | "calendar">("list");
  const [confirmWatering, setConfirmWatering] = useState(false);
  const [filter, setFilter] = useState<"today" | "all">("today");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState("date");
  const plant = plants.find((item) => item.id === selectedId);
  const schedule = selectedId ? scheduleForPlant(schedules, selectedId) : undefined;

  function openPlant(id: string, origin: "list" | "calendar" = "list") {
    setSelectedId(id);
    setDetailOrigin(origin);
    setView("detail");
  }

  function openForm(id: string) {
    setSelectedId(id);
    setDetailOrigin("list");
    setView("form");
  }

  function save(values: ScheduleValues) {
    if (selectedId && saveSchedule(selectedId, values)) {
      setFilter("all");
      setView("detail");
    }
  }

  function water() {
    if (selectedId && markWatered(selectedId)) {
      if (!schedule) setFilter("all");
      setView("detail");
    }
    setConfirmWatering(false);
  }

  return (
    <IonPage>
      <IonHeader>
        <IonToolbar color="primary">
          <IonTitle>Полив</IonTitle>
          <IonButtons slot="end">
            <IonButton aria-label="Календарь полива" title="Календарь полива" onClick={() => setView("calendar")}>
              <IonIcon slot="icon-only" icon={calendarClearOutline} />
            </IonButton>
          </IonButtons>
        </IonToolbar>
      </IonHeader>
      <IonContent className="ion-padding">
        {view === "list" && <WateringList plants={plants} schedules={schedules} onOpen={openPlant} onAssign={openForm} filter={filter} setFilter={setFilter} query={query} setQuery={setQuery} sort={sort} setSort={setSort} />}
        {view === "detail" && plant && <PlantDetail plant={plant} schedule={schedule} onBack={() => setView(detailOrigin)} onEdit={() => setView("form")} onWater={() => setConfirmWatering(true)} onHistory={() => setView("history")} onAssign={() => setView("form")} />}
        {view === "form" && plant && <ScheduleForm key={`${plant.id}-${schedule?.id ?? "new"}`} plant={plant} schedule={schedule} onBack={() => setView("detail")} onSave={save} />}
        {view === "history" && plant && schedule && <WateringHistory plant={plant} schedule={schedule} onBack={() => setView("detail")} />}
        {view === "calendar" && <WateringCalendar plants={plants} schedules={schedules} onBack={() => setView("list")} onOpen={(id) => openPlant(id, "calendar")} onSettings={() => setView("settings")} />}
        {view === "settings" && <div className="watering-view"><IonButton fill="clear" className="watering-back" onClick={() => setView("calendar")}><IonIcon slot="start" icon={chevronBackOutline} />Назад</IonButton><h1 className="watering-view-title">Настройки уведомлений</h1><div className="watering-settings"><IonToggle checked={notifications} onIonChange={(event) => setNotifications(event.detail.checked)}>Напоминания о поливе</IonToggle></div></div>}
      </IonContent>
      <IonAlert
        isOpen={confirmWatering}
        header="Отметить полив?"
        message={plant ? schedule ? `Подтвердите, что растение «${plant.name}» полито.` : `Для растения «${plant.name}» будет создано расписание по норме: каждые ${plant.interval} дн.` : ""}
        buttons={[{ text: "Отмена", role: "cancel" }, { text: "Да, полили", handler: water }]}
        onDidDismiss={() => setConfirmWatering(false)}
      />
      <IonToast isOpen={Boolean(error)} message={error ?? ""} duration={4000} onDidDismiss={clearError} />
    </IonPage>
  );
}
