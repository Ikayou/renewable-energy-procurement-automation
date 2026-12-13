import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import { PriceChart } from "./PriceChart";

type Observation = {
  supplier: string;
  currency: string;
  vat_percent: number;
  observed_at: string;
};

type Delivery = { min_days: number; max_days: number; unit: string; expected_date?: string; text: string };

type Offer = Observation & {
  unit_price_net: string;
  unit_price_gross: string;
  total_net: string;
  total_gross: string;
  shipping_net: string | null;
  shipping_note: string;
  landed_total_net: string | null;
  landed_total_gross: string | null;
  delivery: Delivery | null;
  availability: string;
  product_url: string;
};

type Signal = {
  status: "AT_LOW" | "NEAR_LOW" | "ABOVE_LOW" | "INSUFFICIENT_HISTORY" | "NO_OFFER";
  days: number;
  current_unit_net?: string;
  low_unit_net?: string;
  high_unit_net?: string;
  percent_above_low?: string;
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

const signalText: Record<Signal["status"], { icon: string; label: string }> = {
  AT_LOW: { icon: "▼", label: "Auf dem 30-Tage-Tief" },
  NEAR_LOW: { icon: "▽", label: "Nahe am 30-Tage-Tief" },
  ABOVE_LOW: { icon: "▲", label: "Über dem 30-Tage-Tief" },
  INSUFFICIENT_HISTORY: { icon: "…", label: "Noch zu wenig Preisverlauf (mindestens 7 Tage)" },
  NO_OFFER: { icon: "–", label: "Kein verfügbares Angebot" },
};

function money(amount: string, currency: string) {
  return new Intl.NumberFormat("de-DE", { style: "currency", currency }).format(Number(amount));
}

function deliveryLabel(delivery: Delivery | null) {
  if (!delivery) return "keine Angabe";
  const days = delivery.min_days === delivery.max_days
    ? String(delivery.min_days) : `${delivery.min_days}–${delivery.max_days}`;
  const expected = delivery.expected_date
    ? ` (${new Date(delivery.expected_date).toLocaleDateString("de-DE")})` : "";
  return `${days} ${delivery.unit}${expected}`;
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
  const [data, setData] = useState<{ offers: Offer[]; prices: Price[]; run: Run | null; signal: Signal }>();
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
      get<Signal>(`/api/price-signal?${params}`, controller.signal),
    ]).then(([offers, prices, run, signal]) => {
      if (!controller.signal.aborted) setData({ offers, prices, run, signal });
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
        <section className="panel signal" aria-labelledby="signal-title">
          <h2 id="signal-title">Kaufzeitpunkt</h2>
          <p className={`signal-status ${data.signal.status.toLowerCase()}`}>
            <span aria-hidden="true">{signalText[data.signal.status].icon}</span> {signalText[data.signal.status].label}
          </p>
          {data.signal.low_unit_net && <p className="signal-detail">
            Günstigster Netto-Stückpreis heute <strong>{money(data.signal.current_unit_net!, "EUR")}</strong> ·
            Tief der letzten {data.signal.days} Tage {money(data.signal.low_unit_net, "EUR")} (+{Number(data.signal.percent_above_low).toLocaleString("de-DE")} %) ·
            Hoch {money(data.signal.high_unit_net!, "EUR")}
          </p>}
          <p className="hint">Grundlage ist der Artikelpreis ohne Versand für die gewählte Menge.</p>
        </section>
        <section>
          <h2>Aktuelle Angebote</h2>
          {data.offers.length ? <div className="panel scroll" tabIndex={0} role="region" aria-label="Aktuelle Angebote">
            <table>
              <thead><tr>{["Lieferant", "Netto / Stk.", "Ware netto", "Versand netto", "Gesamt netto inkl. Versand", "Gesamt brutto inkl. Versand", "MwSt.", "Verfügbarkeit", "Lieferzeit", "Erfasst"].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
              <tbody>{data.offers.map(offer => <tr key={offer.supplier}>
                <th scope="row"><a href={offer.product_url} target="_blank" rel="noreferrer">{offer.supplier}</a></th>
                <td>{money(offer.unit_price_net, offer.currency)}</td>
                <td>{money(offer.total_net, offer.currency)}</td>
                <td>{offer.shipping_net === null ? "unbekannt" : money(offer.shipping_net, offer.currency)}
                  <small>{offer.shipping_note}</small></td>
                <td className="total">{offer.landed_total_net === null ? "–" : money(offer.landed_total_net, offer.currency)}</td>
                <td>{offer.landed_total_gross === null ? "–" : money(offer.landed_total_gross, offer.currency)}</td>
                <td>{offer.vat_percent} %</td><td>{offer.availability}</td>
                <td title={offer.delivery?.text}>{deliveryLabel(offer.delivery)}</td>
                <td>{date.format(new Date(offer.observed_at))}</td>
              </tr>)}</tbody>
            </table>
          </div> : <p className="panel empty">Für diese Artikelnummer und Menge liegen keine Angebote vor.</p>}
          {data.offers.length > 0 && <p className="hint">Sortiert nach Nettogesamtpreis inkl. Versand. Versandkosten sind Schätzungen nach den veröffentlichten Versandbedingungen; verbindlich ist der Warenkorb des Lieferanten.</p>}
        </section>
        <section>
          <h2>Preisverlauf</h2>
          {data.prices.length > 0 && <div className="panel chart-panel">
            <p className="hint">Netto-Stückpreis ohne Versand für {query!.quantity} Stück</p>
            <PriceChart prices={data.prices} />
          </div>}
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
