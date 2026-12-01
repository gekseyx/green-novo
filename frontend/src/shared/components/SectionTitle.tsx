import { IonTitle } from "@ionic/react";

/**
 * Заголовок раздела: круглая мини-версия логотипа слева от текста
 * (docs/06-brandbook.md п. 1). Для тулбаров таб-разделов.
 */
export function SectionTitle({ title }: { title: string }) {
  return (
    <IonTitle>
      <img className="title-mark" src="/logo-circle.png" alt="" />
      {title}
    </IonTitle>
  );
}
