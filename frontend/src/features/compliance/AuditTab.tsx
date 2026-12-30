import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { apiFetchBlob, apiGet } from "../../lib/api";
import {
  ChoiceChip,
  FieldError,
  FieldLabel,
  LoadError,
  PageSkeleton,
  cardClass,
  fieldClass,
  outlineBtn,
  primaryBtn,
} from "../weather/ui";
import type { AuditPack } from "./auditTypes";
import { DEFAULT_START, seasonOf, seasonText } from "../seasons/seasons";

export const AUDIT_SECTIONS = [
  "cover",
  "readiness",
  "spray",
  "fertiliser",
  "irrigation",
  "documents",
  "lab",
  "water",
  "equipment",
  "people",
  "farmMap",
  "ipm",
  "protocols",
] as const;

export function AuditTab({
  farmId,
  today,
  lang,
}: {
  farmId: string;
  today: string;
  lang: string;
}) {
  const { t } = useTranslation();
  // The pack covers a farm season, September to August (D-142).
  const year = seasonOf(today, DEFAULT_START);
  const [season, setSeason] = useState(year);
  const [language, setLanguage] = useState(lang);
  const [ggn, setGgn] = useState("");
  const [zipError, setZipError] = useState<string | undefined>();
  const [zipping, setZipping] = useState(false);
  const query = useQuery({
    queryKey: ["audit-pack", farmId, season],
    queryFn: () =>
      apiGet<AuditPack>(
        `/v1/farms/${farmId}/compliance/audit-pack?season=${season}`,
      ),
  });

  function openPrint() {
    const params = new URLSearchParams({
      season: String(season),
      lang: language,
    });
    if (ggn.trim() !== "") params.set("ggn", ggn.trim());
    window.open(`/compliance/audit-pack/print?${params.toString()}`, "_blank");
  }

  async function downloadZip() {
    setZipping(true);
    setZipError(undefined);
    try {
      const blob = await apiFetchBlob(
        `/v1/farms/${farmId}/compliance/audit-pack/attachments.zip?season=${season}`,
      );
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `audit-${season}-attachments.zip`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch {
      setZipError("compliance.audit.zipError");
    } finally {
      setZipping(false);
    }
  }

  const r = query.data?.readiness;
  const rows: [string, string][] =
    r === undefined
      ? []
      : [
          [
            t("compliance.audit.r.records"),
            `${r.records_total - r.records_incomplete} / ${r.records_total}`,
          ],
          [t("compliance.audit.r.documents"), String(r.documents_expired)],
          [
            t("compliance.audit.r.qualifications"),
            String(r.qualifications_expired),
          ],
          [t("compliance.audit.r.permits"), String(r.permits_expired)],
          [t("compliance.audit.r.equipment"), String(r.equipment_failed)],
          [t("compliance.audit.r.files"), String(r.files)],
          [
            t("compliance.audit.r.selfAssessment"),
            t("compliance.audit.r.notLoaded"),
          ],
        ];

  return (
    <div className="grid grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] gap-4">
      <div className="flex flex-col gap-4">
        <section className={cardClass}>
          <h2 className="mb-3 text-[15px] font-bold">
            {t("compliance.audit.build")}
          </h2>
          <div className="flex flex-col gap-4">
            <div>
              <FieldLabel label={t("compliance.audit.season")} tag="required" />
              <select
                className={fieldClass}
                dir="ltr"
                value={season}
                onChange={(e) => setSeason(Number(e.target.value))}
              >
                {[year, year - 1, year - 2, year - 3].map((y) => (
                  <option key={y} value={y}>
                    {seasonText(y, DEFAULT_START)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <FieldLabel
                label={t("compliance.audit.language")}
                tag="optional"
              />
              <div className="flex gap-2">
                {(["ar", "fr", "en"] as const).map((l) => (
                  <ChoiceChip
                    key={l}
                    selected={language === l}
                    onClick={() => setLanguage(l)}
                  >
                    {t(`compliance.audit.languages.${l}`)}
                  </ChoiceChip>
                ))}
              </div>
            </div>
            <div>
              <FieldLabel label={t("compliance.audit.ggn")} tag="optional" />
              <input
                className={fieldClass}
                dir="ltr"
                value={ggn}
                onChange={(e) => setGgn(e.target.value)}
              />
              <p className="mt-1 text-[12px] text-mut">
                {t("compliance.audit.ggnHint")}
              </p>
            </div>
          </div>
        </section>
        <section className={cardClass}>
          <h2 className="text-[15px] font-bold">
            {t("compliance.audit.contents")}
          </h2>
          <p className="mb-2 text-[12px] text-mut">
            {t("compliance.audit.contentsSub")}
          </p>
          <ol>
            {AUDIT_SECTIONS.map((key, index) => (
              <li
                key={key}
                className="flex items-center gap-3 border-b border-line py-2.5 last:border-b-0"
              >
                <span className="flex size-7 items-center justify-center rounded-lg bg-[#D8F3DC] text-[12px] font-bold text-pri">
                  {index + 1}
                </span>
                <div>
                  <p className="font-semibold">
                    {t(`compliance.audit.sections.${key}`)}
                  </p>
                  <p className="text-[12px] text-mut">
                    {t(`compliance.audit.sectionHints.${key}`)}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      </div>
      <div className="flex flex-col gap-4">
        <section className={cardClass}>
          <div className="flex items-center justify-between">
            <h2 className="text-[15px] font-bold">
              {t("compliance.audit.readiness")}
            </h2>
            <span className="rounded-full bg-[#D8F3DC] px-2 py-0.5 text-[12px] font-semibold text-pri">
              {t("compliance.calculated")}
            </span>
          </div>
          {query.isPending ? (
            <PageSkeleton />
          ) : query.isError ? (
            <LoadError onRetry={() => void query.refetch()} />
          ) : (
            <dl className="mt-2 text-[13px]">
              {rows.map(([label, value]) => (
                <div
                  key={label}
                  className="flex justify-between gap-3 border-b border-line py-2.5 last:border-b-0"
                >
                  <dt className="text-mut">{label}</dt>
                  <dd className="text-end font-semibold">{value}</dd>
                </div>
              ))}
            </dl>
          )}
        </section>
        <section className={cardClass}>
          <h2 className="mb-3 text-[15px] font-bold">
            {t("compliance.audit.export")}
          </h2>
          <button
            type="button"
            className={`${primaryBtn} w-full`}
            onClick={openPrint}
          >
            {t("compliance.audit.exportPdf")}
          </button>
          <button
            type="button"
            className={`${outlineBtn} mt-2 w-full`}
            disabled={zipping}
            onClick={() => void downloadZip()}
          >
            {t("compliance.audit.exportZip")}
          </button>
          <FieldError message={zipError} />
          <p className="mt-2 text-[12px] text-mut">
            {t("compliance.audit.exportNote")}
          </p>
        </section>
      </div>
    </div>
  );
}
