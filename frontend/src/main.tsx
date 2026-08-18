import { createRoot } from "react-dom/client";
import { Refine } from "@refinedev/core";
import "antd/dist/reset.css";
import App from "./App";

const container = document.getElementById("root")!;
createRoot(container).render(
  <Refine>
    <App />
  </Refine>,
);