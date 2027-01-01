import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { limitAnimationRate } from "./animationRate.ts";
import { App } from "./App.tsx";
import "./style.css";
import "./appearance.css";
import "./backdrop.css";
import "./animations.css";

limitAnimationRate();
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
