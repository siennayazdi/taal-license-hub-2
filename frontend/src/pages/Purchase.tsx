import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { get, post } from "../api";
import { Async, Card, Field, money, Notice, useAction, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { useOrgId, useSession } from "../session";
import { flattenDepartments } from "./Dashboard";

export function useQuote(path: string, ready: boolean) {
  const [quote, setQuote] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!ready) { setQuote(null); return; }
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const q = await get(path);
        if (!cancelled) { setQuote(q); setError(null); }
      } catch (e: any) {
        if (!cancelled) { setQuote(null); setError(e.message); }
      }
    }, 250);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [path, ready]);
  return { quote, error };
}

export function CostLines({ q }: { q: any }) {
  const { t } = useI18n();
  return (
    <dl className="kv">
      <dt>{t("tier")}</dt><dd>{q.tier_name}</dd>
      <dt>{t("year1")}</dt><dd>{money(q.year1_investment)}</dd>
      <dt>{t("recurring")}</dt><dd>{money(q.recurring_year2_plus)}</dd>
      {q.setup_fee > 0 && <><dt>{t("setupFee")}</dt><dd>{money(q.setup_fee)}</dd></>}
      {q.term_discount_pct > 0 && <><dt>{t("termDiscount")}</dt><dd>{q.term_discount_pct}%</dd></>}
      <dt>{t("vat")} ({Math.round(q.vat_rate * 100)}%)</dt><dd>{money(q.vat)}</dd>
      <dt><strong>{t("totalDue")}</strong></dt><dd><strong>{money(q.total_due)}</strong></dd>
    </dl>
  );
}

/** Screen 2: four-step purchasing wizard. No live payments: orders become an invoice or a purchase order. */
export default function Purchase() {
  const { t } = useI18n();
  const orgId = useOrgId();
  const { canManage } = useSession();
  const info = useAsync(() => get("/api/pricing/tiers"), []);
  const depts = useAsync(() => get<any[]>(`/api/orgs/${orgId}/departments`), [orgId]);
  const [step, setStep] = useState(1);
  const [seats, setSeats] = useState(10);
  const [term, setTerm] = useState(1);
  const [addons, setAddons] = useState<string[]>([]);
  const [dept, setDept] = useState("");
  const [payment, setPayment] = useState("invoice");
  const billingInfo = useAsync(() => get(`/api/orgs/${orgId}/billing`), [orgId]);
  const hasCard = !!billingInfo.data?.payment_methods?.some((m: any) => m.chargeable);
  const [po, setPo] = useState("");
  const [budget, setBudget] = useState("");
  const [result, setResult] = useState<any>(null);
  const a = useAction();

  const valid = Number.isInteger(seats) && seats >= 1;
  const { quote, error } = useQuote(`/api/orgs/${orgId}/quote?seats=${seats}&term_years=${term}&addons=${addons.join(",")}`, valid);

  const stepNames = [t("step1"), t("step2"), t("step3"), t("step4")];

  async function placeOrder() {
    const r = await a.run(() => post(`/api/orgs/${orgId}/purchases`, {
      seats, term_years: term, addons, department_id: dept ? Number(dept) : null, payment,
      po_number: payment === "po" ? po : null, budget_code: budget || null,
    }));
    if (r) setResult(r);
  }

  if (result) {
    return (
      <>
        <h1>{t("orderPlaced")}</h1>
        <Notice tone="ok">{result.contract_key} · {t("invoiceNumber")} {result.invoice_number}</Notice>
        {result.status === "pending_po" && <Notice tone="">{t("statusPending_po")}</Notice>}
        <div className="row">
          <Link className="btn" to="/portfolio">{t("navPortfolio")}</Link>
          <Link className="btn secondary" to="/billing">{t("navBilling")}</Link>
        </div>
      </>
    );
  }

  return (
    <>
      <h1>{t("navPurchase")}</h1>
      <ol className="steps" aria-label="Steps">
        {stepNames.map((n, i) => <li key={n} className={step === i + 1 ? "on" : step > i + 1 ? "done" : ""} aria-current={step === i + 1 ? "step" : undefined}>{i + 1}. {n}</li>)}
      </ol>
      {!canManage && <Notice tone="bad">Org admin access is needed to buy seats.</Notice>}

      <Async state={info}>
        {(d) => (
          <>
            {step === 1 && (
              <Card title={t("step1")}>
                <div className="tiers">
                  {d.tiers.map((tier: any) => {
                    const on = seats >= tier.min_seats && (tier.max_seats == null || seats <= tier.max_seats);
                    return (
                      <button key={tier.key} type="button" className={"tier" + (on ? " on" : "")} aria-pressed={on} onClick={() => setSeats(tier.min_seats)}>
                        <strong>{tier.name}</strong>
                        <div>{tier.min_seats}–{tier.max_seats ?? "250+"} {t("seats").toLowerCase()}</div>
                        <div className="muted small">{money(d.price_per_seat_month)} {t("perSeatMonth")} + {money(tier.setup_fee)} {t("setupFee").toLowerCase()}</div>
                      </button>
                    );
                  })}
                </div>
              </Card>
            )}

            {step === 2 && (
              <Card title={t("step2")}>
                <Field label={t("seatCount")}>
                  <input type="number" min={1} inputMode="numeric" value={Number.isNaN(seats) ? "" : seats} onChange={(e) => setSeats(parseInt(e.target.value, 10))} />
                </Field>
                <Field label={t("term")}>
                  <select value={term} onChange={(e) => setTerm(Number(e.target.value))}>
                    {[1, 2, 3].map((y) => <option key={y} value={y}>{y} {y === 1 ? t("year") : t("years")}{d.term_discounts[y] ? ` (-${Math.round(d.term_discounts[y] * 100)}%)` : ""}</option>)}
                  </select>
                </Field>
                <Field label={t("department")}>
                  <select value={dept} onChange={(e) => setDept(e.target.value)}>
                    <option value="">—</option>
                    {flattenDepartments(depts.data ?? []).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                  </select>
                </Field>
              </Card>
            )}

            {step === 3 && (
              <Card title={t("step3")}>
                {d.addons.map((ad: any) => (
                  <label key={ad.key} className="check">
                    <input type="checkbox" checked={addons.includes(ad.key)} onChange={(e) => setAddons(e.target.checked ? [...addons, ad.key] : addons.filter((x) => x !== ad.key))} />
                    <span>{ad.name} <span className="muted small">({t("priceNotSet")})</span></span>
                  </label>
                ))}
              </Card>
            )}

            {step === 4 && (
              <Card title={t("step4")}>
                <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
                  <legend>{t("payBy")}</legend>
                  <label className="check"><input type="radio" name="pay" checked={payment === "invoice"} onChange={() => setPayment("invoice")} />{t("byInvoice")}</label>
                  <label className="check"><input type="radio" name="pay" checked={payment === "po"} onChange={() => setPayment("po")} />{t("byPo")}</label>
                  <label className="check"><input type="radio" name="pay" checked={payment === "card"} disabled={!hasCard} onChange={() => setPayment("card")} />{t("byCard")}</label>
                  {!hasCard && <p className="muted small">{t("noChargeable")}</p>}
                </fieldset>
                {payment === "po" && (
                  <>
                    <Field label={t("poNumber")}><input type="text" value={po} onChange={(e) => setPo(e.target.value)} /></Field>
                    <Field label={t("budgetCode")}><input type="text" value={budget} onChange={(e) => setBudget(e.target.value)} /></Field>
                  </>
                )}
                <p className="muted small">{t("payNote")}</p>
                {a.error && <Notice tone="bad">{a.error}</Notice>}
                <button className="btn" style={{ width: "100%" }} disabled={a.busy || !canManage || !quote || (payment === "po" && !po.trim())} onClick={placeOrder}>{t("placeOrder")}</button>
              </Card>
            )}

            <Card title={t("total")}>
              {error && <Notice tone="bad">{error}</Notice>}
              {quote ? <CostLines q={quote} /> : !error && <p className="muted">—</p>}
              {quote?.addons_note && <p className="muted small">{quote.addons_note}</p>}
            </Card>

            <div className="row between">
              <button className="btn secondary" disabled={step === 1} onClick={() => setStep(step - 1)}>{t("back")}</button>
              {step < 4 && <button className="btn" onClick={() => setStep(step + 1)} disabled={!valid}>{t("next")}</button>}
            </div>
          </>
        )}
      </Async>
    </>
  );
}
