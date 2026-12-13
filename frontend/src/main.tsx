import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

type Observation = {
  supplier: string;
  currency: string;
  vat_percent: number;
  observed_at: string;
};

type Offer = Observation & {
  unit_price_net: string;
  unit_price_gross: string;
  total_net: string;
  total_gross: string;
  availability: string;
  product_url: string;
};

type Price = Observation & { net_price: string; gross_price: string };
type Catalog = {
  report_quantity: number;
  products: { model_number: string; name: string }[];
};

type Run = {
  status: "success" | "partial" | "failed";
  finished_at: string;
  failures: { supplier: string; model_number?: string; error: string }[];
};

const date = new Intl.DateTimeFormat("de-DE", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Berlin",
});
const runLabel = {
  success: "Erfolgreich", partial: "Teilweise erfolgreich", failed: "Fehlgeschlagen",
};
const historyDays = 30;
const fallbackCatalog: Catalog = {
  report_quantity: 36,
  products: [{ model_number: "JKM440N-54HL4R-V", name: "Jinko Tiger Neo 440 Wp" }],
};

function money(amount: string, currency: string) {
  return new Intl.NumberFormat("de-DE", { style: "currency", currency }).format(Number(amount));
}

async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(path, { signal });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

function App() {
  const [query, setQuery] = useState<{ model: string; quantity: number; days: number }>();
  const [catalog, setCatalog] = useState<Catalog>();

  useEffect(() => {
    const controller = new AbortController();
    get<Catalog>("/api/catalog", controller.signal)
      .catch(() => fallbackCatalog)
      .then(config => {
        if (controller.signal.aborted) return;
        setCatalog(config);
        setQuery({ model: config.products[0].model_number, quantity: config.report_quantity, days: historyDays });
      });
    return () => controller.abort();
  }, []);
  const [data, setData] = useState<{ offers: Offer[]; prices: Price[]; run: Run | null }>();
  const [error, setError] = useState("");
  useEffect(() => {
    if (!query) return;
    const controller = new AbortController();
    const params = new URLSearchParams({
      model_number: query.model, quantity: String(query.quantity),
    });
    Promise.all([
      get<Offer[]>(`/api/comparison?${params}`, controller.signal),
      get<Price[]>(`/api/history?${params}&days=${query.days}`, controller.signal),
      get<Run | null>("/api/runs/latest", controller.signal),
    ]).then(([offers, prices, run]) => {
      if (!controller.signal.aborted) setData({ offers, prices, run });
    }).catch((failure: Error) => {
      if (!controller.signal.aborted) setError(`Daten konnten nicht geladen werden (${failure.message}).`);
    });
    return () => controller.abort();
  }, [query]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const model = String(values.get("model")).trim().toUpperCase();
    if (!model) return;
    setData(undefined);
    setError("");
    setQuery({ model, quantity: Number(values.get("quantity")), days: Number(values.get("days")) });
  }

  return <>
    <header className="top"><div className="wrap">
      <span className="mark" aria-hidden="true">☀</span> Solarbeschaffung
    </div></header>
    <main className="wrap">
      <h1>Lieferantenvergleich</h1>
      {catalog && <form className="panel filters" onSubmit={submit}>
        <label>Hersteller-Artikelnummer
          <input name="model" list="catalog-models" defaultValue={catalog.products[0].model_number} required maxLength={100} pattern=".*\S.*" />
          <datalist id="catalog-models">
            {catalog.products.map(item => <option key={item.model_number} value={item.model_number}>{item.name}</option>)}
          </datalist>
        </label>
        <label>Bestellmenge
          <input name="quantity" type="number" defaultValue={catalog.report_quantity} required min={1} step={1} />
        </label>
        <label>Preisverlauf
          <select name="days" defaultValue={historyDays}>
            {[7, 30, 90, 365].map(days => <option key={days} value={days}>{days} Tage</option>)}
          </select>
        </label>
        <button>Vergleichen</button>
      </form>}
      {error && <p className="notice" role="alert">{error}</p>}
      {!data && !error && <p role="status">Daten werden geladen …</p>}
      {data && <>
        <p className="run">
          {data.run
            ? <>Letzter Abruf · {date.format(new Date(data.run.finished_at))} · <strong>{runLabel[data.run.status]}</strong></>
            : "Es wurde noch kein Abruf ausgeführt."}
        </p>
        {!!data.run?.failures.length && <ul className="notice">
          {data.run.failures.map(failure => <li key={JSON.stringify([failure.supplier, failure.model_number])}>{[failure.supplier, failure.model_number, failure.error].filter(Boolean).join(" · ")}</li>)}
        </ul>}
        <section>
          <h2>Aktuelle Angebote</h2>
          {data.offers.length ? <div className="panel scroll" tabIndex={0} role="region" aria-label="Aktuelle Angebote">
            <table>
              <thead><tr>{["Lieferant", "Netto / Stk.", "Brutto / Stk.", "Netto gesamt", "Brutto gesamt", "MwSt.", "Verfügbarkeit", "Erfasst"].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
              <tbody>{data.offers.map(offer => <tr key={offer.supplier}>
                <th scope="row"><a href={offer.product_url} target="_blank" rel="noreferrer">{offer.supplier}</a></th>
                <td>{money(offer.unit_price_net, offer.currency)}</td>
                <td>{money(offer.unit_price_gross, offer.currency)}</td>
                <td className="total">{money(offer.total_net, offer.currency)}</td>
                <td>{money(offer.total_gross, offer.currency)}</td>
                <td>{offer.vat_percent} %</td><td>{offer.availability}</td>
                <td>{date.format(new Date(offer.observed_at))}</td>
              </tr>)}</tbody>
            </table>
          </div> : <p className="panel empty">Für diese Artikelnummer und Menge liegen keine Angebote vor.</p>}
        </section>
        <section>
          <h2>Preisverlauf</h2>
          {data.prices.length ? <div className="panel scroll" tabIndex={0} role="region" aria-label="Preisverlauf">
            <table>
              <thead><tr>{["Erfasst", "Lieferant", "Netto / Stk.", "Brutto / Stk.", "MwSt."].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
              <tbody>{data.prices.map((price, index) => <tr key={index}>
                <td>{date.format(new Date(price.observed_at))}</td>
                <th scope="row">{price.supplier}</th>
                <td>{money(price.net_price, price.currency)}</td>
                <td>{money(price.gross_price, price.currency)}</td>
                <td>{price.vat_percent} %</td>
              </tr>)}</tbody>
            </table>
          </div> : <p className="panel empty">In diesem Zeitraum wurden keine passenden Preise erfasst.</p>}
        </section>
      </>}
    </main>
  </>;
}

createRoot(document.getElementById("root")!).render(<App />);
