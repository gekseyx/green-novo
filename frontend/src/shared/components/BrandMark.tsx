/**
 * Бренд-блок экранов входа/регистрации (docs/06-brandbook.md п. 1, мокапы
 * `.brand`): знак-логотип над названием, по центру; вспомогательный текст —
 * опциональный.
 *
 * full — полноразмерный логотип (440×440, страница входа); по умолчанию —
 * компактная круглая версия 64×64.
 */
export function BrandMark({ text, full = false }: { text?: string; full?: boolean }) {
  return (
    <div className="brand">
      <img
        className={full ? "brand__mark brand__mark--full" : "brand__mark"}
        src={full ? "/logo.png" : "/logo-circle.png"}
        alt="Логотип платформы"
      />
      <div className="brand__name">Укоренись в Новороссийске</div>
      {text && <p className="brand__text">{text}</p>}
    </div>
  );
}
