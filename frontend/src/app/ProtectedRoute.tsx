import { IonSpinner } from "@ionic/react";
import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";

import { useAuthStore } from "../shared/stores/auth";

/** Пропускает внутрь только авторизованных; пока профиль грузится — индикатор. */
export function ProtectedRoute({ children }: { children: ReactNode }) {
  const status = useAuthStore((state) => state.status);

  if (status === "loading") {
    return (
      <div className="flex h-dvh items-center justify-center">
        <IonSpinner name="crescent" />
      </div>
    );
  }
  if (status === "guest") return <Navigate to="/login" replace />;
  return <>{children}</>;
}
