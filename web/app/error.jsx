"use client";

import { useEffect } from "react";

export default function ErrorPage({ error, reset }) {
  useEffect(() => {
    console.error("tiberius route error", error);
  }, [error]);

  return (
    <main className="error-shell" role="alert">
      <section className="error-window">
        <div className="error-window-bar">
          <span className="error-lights"><i /><i /><i /></span>
          <span>tiberius</span>
          <span className="error-bar-code">ERR / 500</span>
        </div>
        <div className="error-window-body">
          <div className="error-symbol" aria-hidden="true">!</div>
          <p className="eyebrow">Something went wrong</p>
          <h1>Terminal interrupted</h1>
          <p className="error-copy">
            A critical interface error prevented this view from rendering. Your browser-local watchlist has not been cleared.
          </p>
          {error?.digest ? (
            <div className="error-reference">
              <span>Reference</span>
              <code>{error.digest}</code>
            </div>
          ) : null}
          <button type="button" onClick={() => reset()}>Reload tiberius <span aria-hidden="true">↻</span></button>
          <p className="error-foot">Market data keeps updating once the view reloads.</p>
        </div>
      </section>
    </main>
  );
}
