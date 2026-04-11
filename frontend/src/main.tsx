
  import { createRoot } from "react-dom/client";
  import { ConvexProvider } from "convex/react";
  import App from "./app/App.tsx";
  import "./styles/index.css";
  import { convexClient } from "./lib/convex.ts";

  const root = document.getElementById("root")!;

  if (convexClient) {
    createRoot(root).render(
      <ConvexProvider client={convexClient}>
        <App />
      </ConvexProvider>
    );
  } else {
    console.warn("VITE_CONVEX_URL is not set — running without Convex.");
    createRoot(root).render(<App />);
  }
  