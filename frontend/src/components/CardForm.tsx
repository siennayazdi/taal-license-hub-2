import { loadStripe, Stripe, StripeCardElement } from "@stripe/stripe-js";
import { useEffect, useRef, useState } from "react";
import { useI18n } from "../i18n";

/**
 * Collects a card with Stripe's own secure field. The card number goes from the browser straight to Stripe;
 * this app only ever receives a token ("pm_...") and passes it to our server.
 */
export default function CardForm({ publishableKey, label, busy, onToken }: {
  publishableKey: string; label: string; busy: boolean; onToken: (token: string) => void;
}) {
  const { t } = useI18n();
  const mount = useRef<HTMLDivElement>(null);
  const stripe = useRef<Stripe | null>(null);
  const card = useRef<StripeCardElement | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [working, setWorking] = useState(false);

  useEffect(() => {
    let cancelled = false;
    loadStripe(publishableKey).then((s) => {
      if (cancelled || !s || !mount.current) { if (!s) setError(t("cardUnavailable")); return; }
      stripe.current = s;
      card.current = s.elements().create("card", { hidePostalCode: true });
      card.current.mount(mount.current);
      card.current.on("ready", () => setReady(true));
    }).catch(() => setError(t("cardUnavailable")));
    return () => { cancelled = true; card.current?.destroy(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [publishableKey]);

  async function submit() {
    if (!stripe.current || !card.current) return;
    setWorking(true); setError(null);
    const { paymentMethod, error: err } = await stripe.current.createPaymentMethod({ type: "card", card: card.current, billing_details: { name: label } });
    setWorking(false);
    if (err || !paymentMethod) { setError(err?.message ?? t("cardUnavailable")); return; }
    onToken(paymentMethod.id);
  }

  return (
    <>
      <div ref={mount} className="card" style={{ padding: ".8rem" }} aria-label={t("cardDetails")} />
      {error && <div className="notice bad" role="alert">{error}</div>}
      <button className="btn" disabled={!ready || busy || working || !label.trim()} onClick={submit}>{t("addCard")}</button>
    </>
  );
}
