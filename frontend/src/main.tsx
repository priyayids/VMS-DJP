import { StrictMode, lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import "@fontsource/poppins/400.css";
import "@fontsource/poppins/500.css";
import "@fontsource/poppins/600.css";
import "@fontsource/poppins/700.css";
import "./styles.css";
import App from "./App";
import { bootstrapKioskToken } from "./api/kiosk";

bootstrapKioskToken();

// Browsers open a date picker only from its small calendar icon; open it from a click anywhere on the field.
document.addEventListener("click", (e) => {
  const el = e.target;
  if (el instanceof HTMLInputElement && el.type === "date" && !el.disabled && !el.readOnly) {
    try {
      el.showPicker();
    } catch {
      // already open, or the browser refuses (no user gesture): the field still works by typing
    }
  }
});

// Admin is a separate chunk so the kiosk never downloads backoffice code.
const AdminApp = lazy(() => import("./admin/AdminApp"));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route
          path="/admin/*"
          element={
            <Suspense fallback={null}>
              <AdminApp />
            </Suspense>
          }
        />
        <Route path="*" element={<App />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
