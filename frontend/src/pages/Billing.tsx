import { useEffect, useState } from "react";
import { del, get, patch, post, upload } from "../api";
import CardForm from "../components/CardForm";
import { Async, Card, confirmChange, DataTable, Field, fmtDate, money, Notice, StatusPill, useAction, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { useOrgId, useSession } from "../session";

/** Screen 5: payment methods, billing contact and tax, invoices and purchase orders. */
export default function Billing() {
  const { t } = useI18n();
  const orgId = useOrgId();
  const { canManage, isStaff } = useSession();
  const billing = useAsync(() => get(`/api/orgs/${orgId}/billing`), [orgId]);
  const invoices = useAsync(() => get<any[]>(`/api/orgs/${orgId}/invoices`), [orgId]);
  const pos = useAsync(() => get<any[]>(`/api/orgs/${orgId}/purchase-orders`), [orgId]);

  const config = useAsync(() => get(`/api/payments/config`), []);
  const [form, setForm] = useState({ billing_contact_name: "", billing_contact_email: "", tax_id: "" });
  const [label, setLabel] = useState("");
  const save = useAction();
  const pm = useAction();
  const renew = useAction();
  const file = useAction();
  const payInvoice = useAction();

  useEffect(() => {
    const b = billing.data;
    if (b) setForm({ billing_contact_name: b.billing_contact_name ?? "", billing_contact_email: b.billing_contact_email ?? "", tax_id: b.tax_id ?? "" });
  }, [billing.data]);

  return (
    <>
      <h1>{t("navBilling")}</h1>
      <Async state={billing}>
        {(b) => (
          <>
            <Notice tone="info">{t("payNote")}</Notice>

            <Card title={t("paymentMethods")}>
              {pm.error && <Notice tone="bad">{pm.error}</Notice>}
              {b.payment_methods.map((m: any) => (
                <div key={m.id} className="row between" style={{ minHeight: 44 }}>
                  <span>{m.label} · {m.kind === "card" ? t("card") : t("ach")} ····{m.last4} {m.is_default && <span className="pill">default</span>} {m.chargeable && <span className="pill ok">{t("byCard")}</span>}</span>
                  {canManage && <button className="btn small secondary" onClick={async () => { if (!confirmChange(t("confirmChange"))) return; await pm.run(() => del(`/api/orgs/${orgId}/payment-methods/${m.id}`)); void billing.reload(); }}>{t("remove")}</button>}
                </div>
              ))}
              {canManage && (
                <>
                  <hr />
                  <Field label={t("name")}><input type="text" value={label} onChange={(e) => setLabel(e.target.value)} /></Field>
                  {config.data?.provider === "stripe" && config.data.publishable_key && (
                    <CardForm publishableKey={config.data.publishable_key} label={label} busy={pm.busy} onToken={async (token) => {
                      const r = await pm.run(() => post(`/api/orgs/${orgId}/payment-methods`, { label, provider_token: token }));
                      if (r) { setLabel(""); void billing.reload(); }
                    }} />
                  )}
                </>
              )}
            </Card>

            <Card title={t("billingContact")}>
              {save.error && <Notice tone="bad">{save.error}</Notice>}
              {save.ok && <Notice tone="ok">{save.ok}</Notice>}
              <div className="grid two">
                <Field label={t("contactName")}><input type="text" disabled={!canManage} value={form.billing_contact_name} onChange={(e) => setForm({ ...form, billing_contact_name: e.target.value })} /></Field>
                <Field label={t("contactEmail")}><input type="email" disabled={!canManage} value={form.billing_contact_email} onChange={(e) => setForm({ ...form, billing_contact_email: e.target.value })} /></Field>
                <Field label={t("taxId")}><input type="text" disabled={!canManage} value={form.tax_id} onChange={(e) => setForm({ ...form, tax_id: e.target.value })} /></Field>
              </div>
              <Field label={t("vatCert")} hint={t("vatCertNote")}>
                <div>
                  {file.error && <Notice tone="bad">{file.error}</Notice>}
                  <p className="small">{b.has_vat_certificate ? <>{t("currentFile")}: <a href={`/api/orgs/${orgId}/vat-certificate`}>{b.vat_certificate_name}</a></> : t("noFile")}</p>
                  {canManage && (
                    <div className="row">
                      <input type="file" accept="application/pdf,image/png,image/jpeg" aria-label={t("uploadFile")} disabled={file.busy}
                        onChange={async (e) => { const f = e.target.files?.[0]; if (!f) return; await file.run(() => upload(`/api/orgs/${orgId}/vat-certificate`, f), t("saved")); e.target.value = ""; void billing.reload(); }} />
                      {b.has_vat_certificate && <button className="btn small secondary" disabled={file.busy} onClick={async () => { if (!confirmChange(t("confirmChange"))) return; await file.run(() => del(`/api/orgs/${orgId}/vat-certificate`)); void billing.reload(); }}>{t("remove")}</button>}
                    </div>
                  )}
                </div>
              </Field>
              <p className="muted small">{t("vat")}: {Math.round(b.vat_rate * 100)}% {b.vat_exempt && "(exempt)"}</p>
              {isStaff && (
                <label className="check">
                  <input type="checkbox" checked={b.vat_exempt} onChange={async (e) => { await save.run(() => patch(`/api/orgs/${orgId}/billing`, { vat_exempt: e.target.checked })); void billing.reload(); }} />
                  VAT exempt
                </label>
              )}
              {canManage && <button className="btn" disabled={save.busy} onClick={async () => { await save.run(() => patch(`/api/orgs/${orgId}/billing`, form), t("saved")); void billing.reload(); }}>{t("save")}</button>}
              <hr />
              <label className="check">
                <input type="checkbox" disabled={!canManage || renew.busy} checked={b.auto_renew} onChange={async (e) => { await renew.run(() => patch(`/api/orgs/${orgId}/billing`, { auto_renew: e.target.checked })); void billing.reload(); }} />
                {t("autoRenew")}
              </label>
              <p className="muted small">{t("autoRenewNote")}</p>
            </Card>
          </>
        )}
      </Async>

      <Card title={t("invoices")}>
        {payInvoice.error && <Notice tone="bad">{payInvoice.error}</Notice>}
        <Async state={invoices}>
          {(rows) => (
            <DataTable
              rows={rows}
              rowKey={(r) => r.id}
              columns={[
                { header: t("invoiceNumber"), cell: (r) => <strong>{r.number}</strong> },
                { header: t("when"), cell: (r) => fmtDate(r.issued_at) },
                { header: t("total"), cell: (r) => money(r.total, r.currency) },
                { header: t("status"), cell: (r) => <StatusPill status={r.status} label={r.status} /> },
                { header: t("download"), className: "actions", cell: (r) => (
                  <div className="row">
                    {canManage && r.status === "issued" && billing.data?.payment_methods.some((m: any) => m.chargeable) && (
                      <button className="btn small" disabled={payInvoice.busy} onClick={async () => { if (!confirmChange(t("confirmChange"))) return; await payInvoice.run(() => post(`/api/invoices/${r.id}/pay`, {})); void invoices.reload(); }}>{t("payNow")}</button>
                    )}
                    <a className="btn small secondary" href={`/api/invoices/${r.id}/pdf`}>{t("pdf")}</a>
                  </div>
                ) },
              ]}
            />
          )}
        </Async>
      </Card>

      <Card title={t("purchaseOrders")}>
        <Async state={pos}>
          {(rows) => (
            <DataTable
              rows={rows}
              rowKey={(r) => r.id}
              columns={[
                { header: t("poNumber"), cell: (r) => <strong>{r.po_number}</strong> },
                { header: t("budgetCode"), cell: (r) => r.budget_code ?? "—" },
                { header: t("total"), cell: (r) => money(r.amount) },
                { header: t("status"), cell: (r) => <StatusPill status={r.status} label={r.status} /> },
                ...(isStaff ? [{
                  header: t("actions"), className: "actions",
                  cell: (r: any) => r.status === "pending" ? (
                    <div className="row">
                      <button className="btn small" onClick={async () => { if (confirmChange(t("confirmChange"))) { await post(`/api/purchase-orders/${r.id}/approve`); void pos.reload(); void invoices.reload(); } }}>Approve</button>
                      <button className="btn small danger" onClick={async () => { if (confirmChange(t("confirmChange"))) { await post(`/api/purchase-orders/${r.id}/reject`); void pos.reload(); void invoices.reload(); } }}>Reject</button>
                    </div>
                  ) : null,
                }] : []),
              ]}
            />
          )}
        </Async>
      </Card>
    </>
  );
}
