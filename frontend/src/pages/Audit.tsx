import { get } from "../api";
import { Async, Card, DataTable, fmtDateTime, Notice, useAsync } from "../components/ui";
import { useI18n } from "../i18n";
import { useOrgId } from "../session";

function eventLabel(t: (k: string) => string, kind: string) {
  const key = "ev" + kind.charAt(0).toUpperCase() + kind.slice(1);
  const label = t(key);
  return label === key ? kind.replace(/_/g, " ") : label;
}

/** Screen 7: assistance event trail, report export and service level. */
export default function Audit() {
  const { t } = useI18n();
  const orgId = useOrgId();
  const events = useAsync(() => get<any[]>(`/api/orgs/${orgId}/ada-events`), [orgId]);
  const sla = useAsync(() => get(`/api/orgs/${orgId}/sla`), [orgId]);

  return (
    <>
      <div className="row between">
        <h1>{t("navAudit")}</h1>
        <a className="btn" href={`/api/orgs/${orgId}/ada-report.pdf`}>{t("exportAda")}</a>
      </div>
      <Notice tone="info">{t("adaNote")}</Notice>
      <Async state={sla}>
        {(s) => (s.ada_wording?.reviewed
          ? <p className="muted small">{s.ada_wording.status_line}</p>
          : <Notice tone="">{t("adaDraft")}</Notice>)}
      </Async>

      <Card title={t("slaTitle")}>
        <Async state={sla}>
          {(s) => (
            <>
              <dl className="kv">
                <dt>{t("uptime")}</dt>
                <dd>{s.uptime_monitored ? <>{s.uptime_pct}% <span className="muted small">({t("uptimeChecks", { n: s.uptime.checks, d: s.uptime.window_days })})</span></> : t("notMonitored")}</dd>
                <dt>{t("soc2")}</dt><dd>{s.soc2 === "not started" ? t("soc2NotStarted") : t("soc2Progress", { n: s.soc2_detail.implemented_or_verified, total: s.soc2_detail.total })}</dd>
              </dl>
              <p className="muted small">{t("slaNote")}</p>
            </>
          )}
        </Async>
      </Card>

      <Card title={t("adaTitle")}>
        <Async state={events}>
          {(rows) => (
            <DataTable
              rows={rows}
              rowKey={(r) => r.id}
              columns={[
                { header: t("when"), cell: (r) => fmtDateTime(r.at) },
                { header: t("event"), cell: (r) => <>{eventLabel(t, r.kind)} {r.sample && <span className="pill warn">{t("sampleData")}</span>}</> },
                { header: t("worker"), cell: (r) => r.worker ?? "—" },
                { header: t("details"), cell: (r) => r.detail },
              ]}
            />
          )}
        </Async>
      </Card>
    </>
  );
}
