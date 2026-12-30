import { useQueries, useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
import { useAuth } from "../../app/auth";
import { LogoMark } from "../../components/LogoMark";
import { apiGet } from "../../lib/api";
import { formatNumber } from "../../lib/format";
import { cropLabel, type BlockListItem } from "../blocks/types";
import { asNumber, formatMediumDate } from "../weather/format";
import { LoadError, PageSkeleton, primaryBtn } from "../weather/ui";
import { AUDIT_SECTIONS } from "./AuditTab";
import type { AuditPack } from "./auditTypes";
import { DEFAULT_START, seasonBounds, seasonOf, seasonText } from "../seasons/seasons";

type Product = {
  name: string;
  rate: string;
  rate_unit: string;
  total_qty: string;
  total_unit: string;
};
type Spray = {
  operation_id: string;
  date: string;
  blocks: { name: string }[];
  target: string | null;
  products: Product[];
  applicators: string[];
  harvest_from: string | null;
  missing: string[];
  status: "audit_ready" | "incomplete";
};
type Fert = {
  operation_id: string;
  date: string;
  blocks: { name: string }[];
  products: Product[];
  n_kg_ha: string | null;
  p2o5_kg_ha: string | null;
  k2o_kg_ha: string | null;
  status: "audit_ready" | "incomplete";
};
type Irr = {
  event_id: string;
  date: string;
  blocks: { name: string }[];
  duration_min: number;
  depth_mm: string;
  volume_m3: string;
};
type Rec = {
  id: string;
  kind: string;
  title: string;
  record_date: string | null;
  due_on: string | null;
  overdue: boolean;
  result: string | null;
  provider: string | null;
  block_name: string | null;
  has_file: boolean;
};
type Water = {
  sources: {
    id: string;
    name: string;
    kind: string;
    permit_needed: string | null;
    permit_expires_on: string | null;
    allowed_m3: string | null;
    allowed_per: string | null;
    used_m3: string | null;
    has_file: boolean;
  }[];
};
type Features = {
  features: {
    id: string;
    kind: string;
    name: string | null;
    area_ha: string | null;
    notes: string | null;
  }[];
};
type Protocols = {
  protocols: {
    id: string;
    job: string;
    rules: string;
    signoffs: { worker_name: string; signed_on: string }[];
  }[];
};
type Ipm = {
  entries: {
    id: string;
    name: string;
    kind: string;
    trigger: string | null;
    step1: string | null;
    step2: string | null;
    step3: string | null;
    products: { name: string }[];
  }[];
};

function Table({
  head,
  rows,
  empty,
}: {
  head: string[];
  rows: ReactNode[][];
  empty: string;
}) {
  if (rows.length === 0)
    return <p className="py-2 text-[12px] italic">{empty}</p>;
  return (
    <table className="w-full border-collapse text-[12px]">
      <thead>
        <tr>
          {head.map((h) => (
            <th
              key={h}
              className="border border-[#999] bg-[#F1F3F1] px-1.5 py-1 text-start font-semibold"
            >
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((cells, i) => (
          <tr key={i} className="break-inside-avoid">
            {cells.map((c, j) => (
              <td
                key={j}
                className="border border-[#999] px-1.5 py-1 align-top"
              >
                {c}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function AuditPrintPage() {
  const { i18n } = useTranslation();
  const [params] = useSearchParams();
  const { currentFarmId } = useAuth();
  const farmId = currentFarmId ?? "";
  const season = Number(params.get("season") ?? seasonOf(new Date().toISOString().slice(0, 10)));
  const lang = ["ar", "fr", "en"].includes(params.get("lang") ?? "")
    ? (params.get("lang") as string)
    : "fr";
  const ggn = params.get("ggn");
  const t = i18n.getFixedT(lang);
  // The farm season September–August (D-142), as the pack itself.
  const { from, to } = seasonBounds(season, DEFAULT_START);
  const on = farmId !== "";
  const pack = useQuery({
    queryKey: ["audit-pack", farmId, season],
    queryFn: () =>
      apiGet<AuditPack>(
        `/v1/farms/${farmId}/compliance/audit-pack?season=${season}`,
      ),
    enabled: on,
  });
  const blocks = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
    enabled: on,
  });
  const [spray, fert, irr, docs, lab, equip, water, features, protocols] =
    useQueries({
      queries: [
        `/v1/farms/${farmId}/records/spray?from=${from}&to=${to}`,
        `/v1/farms/${farmId}/records/fertiliser?from=${from}&to=${to}`,
        `/v1/farms/${farmId}/records/irrigation?from=${from}&to=${to}`,
        `/v1/farms/${farmId}/compliance/records?type=document`,
        `/v1/farms/${farmId}/compliance/records?type=lab_analysis`,
        `/v1/farms/${farmId}/compliance/records?type=equipment_check`,
        `/v1/farms/${farmId}/compliance/water-sources`,
        `/v1/farms/${farmId}/compliance/features`,
        `/v1/farms/${farmId}/protocols`,
      ].map((path) => ({
        queryKey: ["audit-print", path],
        queryFn: () => apiGet<unknown>(path),
        enabled: on,
      })),
    });
  const activeBlocks = (blocks.data ?? []).filter(
    (b) => b.status !== "archived",
  );
  const ipm = useQueries({
    queries: activeBlocks.map((b) => ({
      queryKey: ["ipm", b.id],
      queryFn: () => apiGet<Ipm>(`/v1/blocks/${b.id}/ipm`),
    })),
  });
  const all = [
    pack,
    blocks,
    spray,
    fert,
    irr,
    docs,
    lab,
    equip,
    water,
    features,
    protocols,
    ...ipm,
  ];
  const loading = all.some((q) => q.isPending);
  const failed = all.some((q) => q.isError);

  useEffect(() => {
    if (!loading && !failed) {
      const timer = window.setTimeout(() => window.print(), 600);
      return () => window.clearTimeout(timer);
    }
    return undefined;
  }, [loading, failed]);

  if (loading) return <PageSkeleton />;
  if (failed || pack.data === undefined)
    return <LoadError onRetry={() => all.forEach((q) => void q.refetch())} />;
  const p = pack.data;
  const date = (v: string | null | undefined) =>
    v ? formatMediumDate(v.slice(0, 10), lang) : "—";
  const num = (v: string | null, d = 1) =>
    v === null ? "—" : formatNumber(asNumber(v), d, lang);
  const products = (list: Product[]) =>
    list
      .map(
        (x) =>
          `${x.name} ${num(x.total_qty, 2)} ${t(`journal.units.${x.total_unit}`, { defaultValue: x.total_unit })}`,
      )
      .join("; ");
  const blockNames = (list: { name: string }[]) =>
    list.map((b) => b.name).join(", ");
  const sprayRows = (spray.data as { records: Spray[] }).records;
  const fertRows = (fert.data as { records: Fert[] }).records;
  const irrRows = (irr.data as { records: Irr[] }).records;
  const recs = (q: typeof docs) => (q.data as { records: Rec[] }).records;
  const fileMark = (has: boolean) =>
    has ? t("compliance.audit.print.attached") : "—";
  const r = p.readiness;
  const n = (key: (typeof AUDIT_SECTIONS)[number]) =>
    AUDIT_SECTIONS.indexOf(key) + 1;
  const H = ({ k }: { k: (typeof AUDIT_SECTIONS)[number] }) => (
    <h2 className="mt-6 mb-2 break-after-avoid border-b-2 border-black pb-1 text-[15px] font-bold">
      {n(k)}. {t(`compliance.audit.sections.${k}`)}
    </h2>
  );

  return (
    <div
      dir={lang === "ar" ? "rtl" : "ltr"}
      lang={lang}
      className="min-h-screen bg-bg px-4 py-6 pt-[max(1.5rem,env(safe-area-inset-top))] text-text print:bg-white print:p-0"
    >
      <div className="mx-auto mb-4 flex max-w-[210mm] justify-end print:hidden">
        <button
          type="button"
          className={primaryBtn}
          onClick={() => window.print()}
        >
          {t("compliance.audit.print.printButton")}
        </button>
      </div>
      <article className="mx-auto max-w-[210mm] rounded-xl border border-line bg-white p-8 text-black print:max-w-none print:rounded-none print:border-0 print:p-0">
        <header className="flex min-h-[60mm] flex-col justify-center gap-3 border-b-2 border-black pb-6">
          <div className="flex items-center gap-2">
            <LogoMark size={30} />
            <span className="text-[14px] font-bold">AGRECT</span>
          </div>
          <p className="text-[12px] font-semibold uppercase tracking-wide">
            {t("compliance.audit.print.kicker")}
          </p>
          <h1 className="text-[26px] font-bold">{p.farm_name}</h1>
          <p className="text-[14px]">
            {t("compliance.audit.print.season", { season: seasonText(p.season, DEFAULT_START) })} ·{" "}
            {date(p.date_from)} → {date(p.date_to)}
          </p>
          {ggn ? (
            <p className="text-[13px]">
              GGN: <span dir="ltr">{ggn}</span>
            </p>
          ) : null}
          <p className="text-[12px]">
            {t("compliance.audit.print.crops")}:{" "}
            {activeBlocks
              .map(
                (b) =>
                  `${b.name} (${cropLabel(b.crop, lang) ?? "—"}${b.net_area_ha ? `, ${num(b.net_area_ha, 2)} ha` : ""})`,
              )
              .join(" · ") || "—"}
          </p>
          <p className="text-[12px]">
            {t("compliance.audit.print.generated", {
              date: date(p.generated_on),
            })}
          </p>
        </header>

        <H k="readiness" />
        <Table
          head={[
            t("compliance.audit.print.item"),
            t("compliance.audit.print.value"),
          ]}
          empty=""
          rows={[
            [
              t("compliance.audit.r.records"),
              `${r.records_total - r.records_incomplete} / ${r.records_total}`,
            ],
            [t("compliance.audit.r.documents"), r.documents_expired],
            [t("compliance.audit.r.qualifications"), r.qualifications_expired],
            [t("compliance.audit.r.permits"), r.permits_expired],
            [t("compliance.audit.r.equipment"), r.equipment_failed],
            [t("compliance.audit.r.files"), r.files],
            [
              t("compliance.audit.r.selfAssessment"),
              t("compliance.audit.r.notLoaded"),
            ],
          ]}
        />

        <H k="spray" />
        <Table
          empty={t("compliance.audit.print.none")}
          head={[
            t("compliance.audit.print.date"),
            t("compliance.audit.print.blocks"),
            t("compliance.audit.print.target"),
            t("compliance.audit.print.products"),
            t("compliance.audit.print.applicators"),
            t("compliance.audit.print.harvestFrom"),
            t("compliance.audit.print.status"),
          ]}
          rows={sprayRows.map((x) => [
            date(x.date),
            blockNames(x.blocks),
            x.target ?? "—",
            products(x.products),
            x.applicators.join(", ") || "—",
            date(x.harvest_from),
            x.status === "audit_ready"
              ? t("compliance.audit.print.complete")
              : t("compliance.audit.print.incomplete"),
          ])}
        />

        <H k="fertiliser" />
        <Table
          empty={t("compliance.audit.print.none")}
          head={[
            t("compliance.audit.print.date"),
            t("compliance.audit.print.blocks"),
            t("compliance.audit.print.products"),
            "N",
            "P₂O₅",
            "K₂O",
            t("compliance.audit.print.status"),
          ]}
          rows={fertRows.map((x) => [
            date(x.date),
            blockNames(x.blocks),
            products(x.products),
            num(x.n_kg_ha),
            num(x.p2o5_kg_ha),
            num(x.k2o_kg_ha),
            x.status === "audit_ready"
              ? t("compliance.audit.print.complete")
              : t("compliance.audit.print.incomplete"),
          ])}
        />
        <p className="mt-1 text-[12px]">{t("compliance.audit.print.kgHa")}</p>

        <H k="irrigation" />
        <Table
          empty={t("compliance.audit.print.none")}
          head={[
            t("compliance.audit.print.date"),
            t("compliance.audit.print.blocks"),
            t("compliance.audit.print.duration"),
            "mm",
            "m³",
          ]}
          rows={irrRows.map((x) => [
            date(x.date),
            blockNames(x.blocks),
            x.duration_min,
            num(x.depth_mm),
            num(x.volume_m3, 0),
          ])}
        />

        {(
          [
            ["documents", docs, "document"],
            ["lab", lab, "lab_analysis"],
          ] as const
        ).map(([key, q, type]) => (
          <section key={key}>
            <H k={key} />
            <Table
              empty={t("compliance.audit.print.none")}
              head={[
                t("compliance.audit.print.title"),
                t("compliance.audit.print.kind"),
                t("compliance.audit.print.date"),
                t("compliance.audit.print.due"),
                t("compliance.audit.print.result"),
                t("compliance.audit.print.file"),
              ]}
              rows={recs(q).map((x) => [
                x.title + (x.block_name ? ` (${x.block_name})` : ""),
                t(`compliance.kinds.${type}.${x.kind}`, {
                  defaultValue: x.kind,
                }),
                date(x.record_date),
                <span className={x.overdue ? "font-bold" : ""}>
                  {date(x.due_on)}
                  {x.overdue ? ` · ${t("compliance.audit.print.expired")}` : ""}
                </span>,
                x.result === null
                  ? "—"
                  : t(`compliance.result.${x.result}`, {
                      defaultValue: x.result,
                    }),
                fileMark(x.has_file),
              ])}
            />
          </section>
        ))}

        <H k="water" />
        <Table
          empty={t("compliance.audit.print.none")}
          head={[
            t("compliance.audit.print.title"),
            t("compliance.audit.print.kind"),
            t("compliance.water.cols.permit"),
            t("compliance.water.cols.expires"),
            t("compliance.audit.print.allowed"),
            t("compliance.audit.print.used"),
            t("compliance.audit.print.file"),
          ]}
          rows={(water.data as Water).sources.map((x) => [
            x.name,
            t(`station.kinds.${x.kind}`),
            x.permit_needed === null
              ? "—"
              : t(`compliance.water.needed.${x.permit_needed}`),
            date(x.permit_expires_on),
            x.allowed_m3 === null
              ? "—"
              : `${num(x.allowed_m3, 0)} m³ / ${t(`compliance.water.per.${x.allowed_per ?? "year"}`)}`,
            x.used_m3 === null ? "—" : `${num(x.used_m3, 0)} m³`,
            fileMark(x.has_file),
          ])}
        />

        {(
          [
            ["equipment", equip, "equipment_check"],
          ] as const
        ).map(([key, q, type]) => (
          <section key={key}>
            <H k={key} />
            <Table
              empty={t("compliance.audit.print.none")}
              head={[
                t("compliance.audit.print.title"),
                t("compliance.audit.print.kind"),
                t("compliance.audit.print.date"),
                t("compliance.audit.print.due"),
                t("compliance.audit.print.result"),
                t("compliance.audit.print.file"),
              ]}
              rows={recs(q).map((x) => [
                x.title + (x.block_name ? ` (${x.block_name})` : ""),
                t(`compliance.kinds.${type}.${x.kind}`, {
                  defaultValue: x.kind,
                }),
                date(x.record_date),
                <span className={x.overdue ? "font-bold" : ""}>
                  {date(x.due_on)}
                  {x.overdue ? ` · ${t("compliance.audit.print.expired")}` : ""}
                </span>,
                x.result === null
                  ? "—"
                  : t(`compliance.result.${x.result}`, {
                      defaultValue: x.result,
                    }),
                fileMark(x.has_file),
              ])}
            />
          </section>
        ))}

        <H k="people" />
        <Table
          empty={t("compliance.audit.print.none")}
          head={[
            t("compliance.audit.print.person"),
            t("compliance.audit.print.kind"),
            t("compliance.audit.print.obtained"),
            t("compliance.audit.print.due"),
            t("compliance.audit.print.status"),
            t("compliance.audit.print.file"),
          ]}
          rows={p.qualifications.map((x) => [
            x.worker_name,
            (x.title ? `${x.title} · ` : "") + t(`people.kinds.${x.kind}`),
            date(x.obtained_on),
            date(x.expires_on),
            x.valid
              ? t("compliance.audit.print.valid")
              : t("compliance.audit.print.expired"),
            fileMark(x.has_file),
          ])}
        />

        <H k="farmMap" />
        <Table
          empty={t("compliance.audit.print.none")}
          head={[
            t("compliance.audit.print.kind"),
            t("compliance.audit.print.title"),
            "ha",
            t("compliance.audit.print.notes"),
          ]}
          rows={(features.data as Features).features.map((x) => [
            t(`compliance.map.kinds.${x.kind}`),
            x.name ?? "—",
            x.area_ha === null ? "—" : num(x.area_ha, 2),
            x.notes ?? "",
          ])}
        />

        <H k="ipm" />
        {activeBlocks.map((b, i) => (
          <div key={b.id} className="mb-2">
            <p className="text-[12px] font-semibold">{b.name}</p>
            <Table
              empty={t("compliance.audit.print.none")}
              head={[
                t("plans.ipm.cols.name"),
                t("plans.ipm.cols.trigger"),
                t("plans.ipm.cols.steps"),
                t("plans.ipm.cols.products"),
              ]}
              rows={(ipm[i]?.data?.entries ?? []).map((x) => [
                x.name,
                x.trigger ?? "—",
                [x.step1, x.step2, x.step3]
                  .map((s, k) => `${k + 1}. ${s ?? "—"}`)
                  .join(" "),
                x.products.map((pr) => pr.name).join(", ") || "—",
              ])}
            />
          </div>
        ))}

        <H k="protocols" />
        <Table
          empty={t("compliance.audit.print.none")}
          head={[
            t("plans.protocols.job"),
            t("plans.protocols.rules"),
            t("plans.protocols.signedOff"),
          ]}
          rows={(protocols.data as Protocols).protocols.map((x) => [
            x.job,
            <span className="whitespace-pre-line">{x.rules}</span>,
            x.signoffs
              .map((s) => `${s.worker_name} (${date(s.signed_on)})`)
              .join(", ") || "—",
          ])}
        />
        <p className="mt-6 text-[12px]">{t("compliance.audit.print.footer")}</p>
      </article>
    </div>
  );
}
