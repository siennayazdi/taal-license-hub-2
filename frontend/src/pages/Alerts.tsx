import { useEffect, useState } from "react";
import { get, post, put } from "../api";
import { Async, Card, DataTable, Field, fmtDateTime, Notice, useAction, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { useOrgId, useSession } from "../session";

const RULE_LABEL: Record<string, string> = { capacity: "ruleCapacity", idle: "ruleIdle", expiry: "ruleExpiry" };
const CHANNELS: [string, string][] = [["email", "email_"], ["in_app", "inApp"], ["sms", "sms"], ["whatsapp", "whatsapp"]];

/** Screen 8: alert rules, SOS routing, recent alerts, and the admin activity log. */
export default function Alerts() {
  const { t } = useI18n();
  const orgId = useOrgId();
  const { canManage } = useSession();
  const state = useAsync(() => get(`/api/orgs/${orgId}/alert-rules`), [orgId]);
  const notes = useAsync(() => get<any[]>(`/api/orgs/${orgId}/notifications`), [orgId]);
  const deliveries = useAsync(async () => (canManage ? get<any[]>(`/api/orgs/${orgId}/deliveries?limit=50`) : []), [orgId, canManage]);
  const log = useAsync(async () => (canManage ? get<any[]>(`/api/orgs/${orgId}/admin-log?limit=50`) : []), [orgId, canManage]);
  const [rules, setRules] = useState<any[]>([]);
  const [sos, setSos] = useState<any[]>([]);
  const a = useAction();

  useEffect(() => {
    if (state.data) { setRules(state.data.rules); setSos(state.data.sos_contacts); }
  }, [state.data]);

  const change = (id: number, patch: any) => setRules(rules.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  const changeSos = (i: number, patch: any) => setSos(sos.map((c, j) => (j === i ? { ...c, ...patch } : c)));

  async function saveAll() {
    const r = await a.run(() => put(`/api/orgs/${orgId}/alert-rules`, {
      rules: rules.map(({ id, enabled, threshold, email, in_app, sms, whatsapp }) => ({ id, enabled, threshold, email, in_app, sms, whatsapp })),
      sos_contacts: sos.map(({ name, email, phone, via_sms, via_email, via_whatsapp }) => ({ name, email, phone, via_sms, via_email, via_whatsapp })),
    }), t("saved"));
    if (r) { void state.reload(); void log.reload(); }
  }

  return (
    <>
      <h1>{t("navAlerts")}</h1>
      <Async state={state}>
        {(d) => (
          <>
            <Notice tone="info">{d.delivery_note}</Notice>
            <Card title={t("rules")}>
              {rules.map((r) => (
                <fieldset key={r.id} className="card" style={{ marginBottom: ".6rem" }} disabled={!canManage}>
                  <legend className="small">{t(RULE_LABEL[r.kind])}</legend>
                  <div className="row between">
                    <label className="check"><input type="checkbox" checked={r.enabled} onChange={(e) => change(r.id, { enabled: e.target.checked })} />{t("enabled")}</label>
                    <input type="number" aria-label={t(RULE_LABEL[r.kind])} min={1} max={r.kind === "capacity" ? 100 : 365} value={r.threshold} onChange={(e) => change(r.id, { threshold: Number(e.target.value) })} style={{ width: "6rem" }} />
                  </div>
                  <div className="row">
                    {CHANNELS.map(([key, label]) => (
                      <label key={key} className="check"><input type="checkbox" checked={r[key]} onChange={(e) => change(r.id, { [key]: e.target.checked })} />{t(label)}</label>
                    ))}
                  </div>
                </fieldset>
              ))}
            </Card>

            {canManage && (
              <Card title={t("deliveryLog")}>
                <Async state={deliveries}>
                  {(rows) => (
                    <DataTable rows={rows} rowKey={(r) => r.id} columns={[
                      { header: t("when"), cell: (r) => fmtDateTime(r.at) },
                      { header: t("channel"), cell: (r) => r.channel },
                      { header: t("recipient"), cell: (r) => r.recipient },
                      { header: t("details"), cell: (r) => <>{t(r.status)}{r.detail ? `: ${r.detail}` : ""}</> },
                    ]} />
                  )}
                </Async>
              </Card>
            )}

            <Card title={t("sos")}>
              <p className="muted small">{t("sosHelp")}</p>
              {sos.map((c, i) => (
                <fieldset key={i} className="card" disabled={!canManage}>
                  <div className="grid two">
                    <Field label={t("name")}><input type="text" value={c.name} onChange={(e) => changeSos(i, { name: e.target.value })} /></Field>
                    <Field label={t("email")}><input type="email" value={c.email ?? ""} onChange={(e) => changeSos(i, { email: e.target.value })} /></Field>
                    <Field label={t("phone")}><input type="text" value={c.phone ?? ""} onChange={(e) => changeSos(i, { phone: e.target.value })} /></Field>
                  </div>
                  <div className="row">
                    <label className="check"><input type="checkbox" checked={c.via_sms} onChange={(e) => changeSos(i, { via_sms: e.target.checked })} />{t("sms")}</label>
                    <label className="check"><input type="checkbox" checked={c.via_email} onChange={(e) => changeSos(i, { via_email: e.target.checked })} />{t("email_")}</label>
                    <label className="check"><input type="checkbox" checked={c.via_whatsapp} onChange={(e) => changeSos(i, { via_whatsapp: e.target.checked })} />{t("whatsapp")}</label>
                    <button type="button" className="btn small secondary" onClick={() => setSos(sos.filter((_, j) => j !== i))}>{t("remove")}</button>
                  </div>
                </fieldset>
              ))}
              {canManage && <button className="btn secondary" onClick={() => setSos([...sos, { name: "", email: "", phone: "", via_sms: true, via_email: true, via_whatsapp: true }])}>{t("add")}</button>}
            </Card>

            {a.error && <Notice tone="bad">{a.error}</Notice>}
            {a.ok && <Notice tone="ok">{a.ok}</Notice>}
            {canManage && <button className="btn" style={{ width: "100%", marginBottom: ".9rem" }} disabled={a.busy} onClick={saveAll}>{t("save")}</button>}
          </>
        )}
      </Async>

      <Card title={t("notifications")}>
        <Async state={notes}>
          {(rows) => (
            <DataTable
              empty={t("noAlerts")}
              rows={rows}
              rowKey={(r) => r.id}
              columns={[
                { header: t("when"), cell: (r) => fmtDateTime(r.created_at) },
                { header: t("event"), cell: (r) => <span className="pill">{r.kind}</span> },
                { header: t("details"), cell: (r) => r.message },
                { header: t("actions"), className: "actions", cell: (r) => !r.read ? <button className="btn small secondary" onClick={async () => { await post(`/api/notifications/${r.id}/read`); void notes.reload(); }}>✓</button> : null },
              ]}
            />
          )}
        </Async>
      </Card>

      {canManage && (
        <Card title={t("adminLog")}>
          <Async state={log}>
            {(rows) => (
              <DataTable
                rows={rows}
                rowKey={(r) => r.id}
                columns={[
                  { header: t("when"), cell: (r) => fmtDateTime(r.at) },
                  { header: t("who"), cell: (r) => r.user },
                  { header: t("action"), cell: (r) => r.action },
                  { header: t("target"), cell: (r) => r.target },
                  { header: t("details"), cell: (r) => r.details },
                ]}
              />
            )}
          </Async>
        </Card>
      )}
    </>
  );
}
