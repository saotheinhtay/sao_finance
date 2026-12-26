import React from "react";
import ReactDOM from "react-dom/client";

function App() {
  return (
    <main>
      <h1>SAO Finance</h1>
      <p>Platform foundation is ready for the first product modules.</p>
    </main>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
