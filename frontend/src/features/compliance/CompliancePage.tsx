import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { useAuth } from "../../app/auth";
import { Drawer } from "../../components/Drawer";
import {
  ApiError,
  apiFetchBlob,
  apiGet,
  apiSend,
  apiUpload,
} from "../../lib/api";
import { activeLang, type BlockListItem } from "../blocks/types";
import { formatMediumDate } from "../weather/format";
import { AuditTab } from "./AuditTab";
import { FarmMapTab } from "./FarmMapTab";
import { WaterTab } from "./WaterTab";
import {
  ChoiceChip,
  FieldError,
  FieldLabel,
  LoadError,
  PageHeader,
  PageSkeleton,
  cardClass,
  fieldClass,
  outlineBtn,
  primaryBtn,
} from "../weather/ui";
import { DateInput } from "../../components/DateInput"

type RecordType = "document" | "lab_analysis" | "equipment_check";
type Tab =
  | "overview"
  | "documents"
  | "self_assessment"
  | "lab"
  | "water"
  | "equipment"
  | "farm_map"
  | "audit_pack";

type ComplianceRecord = {
  id: string;
  record_type: RecordType;
  kind: string;
  title: string;
  block_id: string | null;
  block_name: string | null;
  record_date: string | null;
  due_on: string | null;
  due_soon: boolean;
  overdue: boolean;
  result: "pass" | "fail" | null;
  provider: string | null;
  version_label: string | null;
  notes: string | null;
  has_file: boolean;
  version: number;
};
type RecordList = {
  summary: { count: number; due_30d: number; overdue: number; failed: number };
  records: ComplianceRecord[];
};

const KINDS: Record<RecordType, string[]> = {
  document: [
    "procedure",
    "risk_assessment",
    "plan",
    "permit",
    "analysis",
    "certificate",
    "invoice",
    "other",
  ],
  lab_analysis: ["soil", "water", "leaf", "fruit_residue", "other"],
  equipment_check: [
    "sprayer_calibration",
    "scale_calibration",
    "spreader_calibration",
    "irrigation_system",
    "other",
  ],
};
const TAB_TYPE: Partial<Record<Tab, RecordType>> = {
  documents: "document",
  lab: "lab_analysis",
  equipment: "equipment_check",
};
const PHASE2_TABS: Tab[] = ["self_assessment"];

function Tile({
  label,
  value,
  calculated = false,
}: {
  label: string;
  value: string;
  calculated?: boolean;
}) {
  const { t } = useTranslation();
  return (
    <div className="rounded-xl bg-white/70 p-3">
      <p className="flex items-center gap-2 text-[12px] text-mut">
        {label}
        {calculated ? (
          <span className="rounded-full bg-mint px-2 py-0.5 text-[12px] font-semibold text-pri">
            {t("weather.calculated")}
          </span>
        ) : null}
      </p>
      <p className="mt-1 text-[20px] font-bold" dir="ltr">
        {value}
      </p>
    </div>
  );
}

function RecordForm({
  farmId,
  type,
  blocks,
  onClose,
  onSaved,
}: {
  farmId: string;
  type: RecordType;
  blocks: BlockListItem[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const { t } = useTranslation();
  const [kind, setKind] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [blockId, setBlockId] = useState("");
  const [recordDate, setRecordDate] = useState("");
  const [dueOn, setDueOn] = useState("");
  const [provider, setProvider] = useState("");
  const [versionLabel, setVersionLabel] = useState("");
  const [result, setResult] = useState<"" | "pass" | "fail">("");
  const [notes, setNotes] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [progress, setProgress] = useState<number | null>(null);

  async function submit() {
    const next: Record<string, string> = {};
    if (kind === null) next.kind = "compliance.errors.kindRequired";
    if (title.trim() === "") next.title = "compliance.errors.titleRequired";
    if (Object.keys(next).length > 0) {
      setErrors(next);
      return;
    }
    const form = new FormData();
    form.set("record_type", type);
    form.set("kind", kind ?? "");
    form.set("title", title.trim());
    if (blockId !== "") form.set("block_id", blockId);
    if (recordDate !== "") form.set("record_date", recordDate);
    if (dueOn !== "") form.set("due_on", dueOn);
    if (provider.trim() !== "") form.set("provider", provider.trim());
    if (versionLabel.trim() !== "")
      form.set("version_label", versionLabel.trim());
    if (result !== "") form.set("result", result);
    if (notes.trim() !== "") form.set("notes", notes.trim());
    if (file !== null) form.set("file", file);
    setErrors({});
    setProgress(0);
    try {
      await apiUpload(
        `/v1/farms/${farmId}/compliance/records`,
        form,
        setProgress,
      );
      onSaved();
      onClose();
    } catch (err: unknown) {
      const fields: Record<string, string> = {};
      if (err instanceof ApiError) {
        for (const [field, code] of Object.entries(err.fields)) {
          fields[field] =
            code === "compliance.file_type"
              ? "compliance.errors.fileType"
              : code === "compliance.file_too_large"
                ? "compliance.errors.fileTooLarge"
                : "compliance.errors.save";
        }
      }
      setErrors(
        Object.keys(fields).length > 0
          ? fields
          : { form: "compliance.errors.save" },
      );
    } finally {
      setProgress(null);
    }
  }

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      <div>
        <FieldLabel label={t("compliance.fields.kind")} tag="required" />
        <div className="flex flex-wrap gap-2">
          {KINDS[type].map((option) => (
            <ChoiceChip
              key={option}
              selected={kind === option}
              onClick={() => setKind(option)}
            >
              {t(`compliance.kinds.${type}.${option}`)}
            </ChoiceChip>
          ))}
        </div>
        <FieldError message={errors.kind} />
      </div>
      <label className="block">
        <FieldLabel label={t("compliance.fields.title")} tag="required" />
        <input
          className={fieldClass}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <FieldError message={errors.title} />
      </label>
      <div className="grid grid-cols-2 gap-2.5">
        <label className="block">
          <FieldLabel label={t("compliance.fields.date")} tag="optional" />
          <DateInput
            dir="ltr"
            className={fieldClass}
            value={recordDate}
            onChange={(e) => setRecordDate(e.target.value)}
          />
        </label>
        <label className="block">
          <FieldLabel
            label={
              type === "document"
                ? t("compliance.fields.reviewBy")
                : t("compliance.fields.nextDue")
            }
            tag="optional"
          />
          <DateInput
            dir="ltr"
            className={fieldClass}
            value={dueOn}
            onChange={(e) => setDueOn(e.target.value)}
          />
        </label>
      </div>
      <label className="block">
        <FieldLabel label={t("compliance.fields.scope")} tag="optional" />
        <select
          className={fieldClass}
          value={blockId}
          onChange={(e) => setBlockId(e.target.value)}
        >
          <option value="">{t("compliance.wholeFarm")}</option>
          {blocks.map((block) => (
            <option key={block.id} value={block.id}>
              {block.name}
            </option>
          ))}
        </select>
      </label>
      {type === "document" ? (
        <label className="block">
          <FieldLabel label={t("compliance.fields.version")} tag="optional" />
          <input
            className={fieldClass}
            value={versionLabel}
            onChange={(e) => setVersionLabel(e.target.value)}
          />
        </label>
      ) : (
        <label className="block">
          <FieldLabel
            label={
              type === "lab_analysis"
                ? t("compliance.fields.lab")
                : t("compliance.fields.inspector")
            }
            tag="optional"
          />
          <input
            className={fieldClass}
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
          />
        </label>
      )}
      {type === "equipment_check" ? (
        <div>
          <FieldLabel label={t("compliance.fields.result")} tag="optional" />
          <div className="flex gap-2">
            {(["pass", "fail"] as const).map((value) => (
              <ChoiceChip
                key={value}
                selected={result === value}
                onClick={() => setResult(result === value ? "" : value)}
              >
                {t(`compliance.result.${value}`)}
              </ChoiceChip>
            ))}
          </div>
        </div>
      ) : null}
      <label className="block">
        <FieldLabel label={t("compliance.fields.notes")} tag="optional" />
        <input
          className={fieldClass}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
      </label>
      <label className="block">
        <FieldLabel label={t("compliance.fields.file")} tag="optional" />
        <input
          type="file"
          accept="application/pdf,image/jpeg,image/png,image/webp"
          className="block w-full text-[12px]"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        <p className="mt-1 text-[12px] text-mut">{t("compliance.fileHint")}</p>
        <FieldError message={errors.file} />
      </label>
      {progress !== null ? (
        <div className="h-1.5 overflow-hidden rounded-full bg-[#E5E7EB]">
          <div className="h-full bg-pri" style={{ width: `${progress}%` }} />
        </div>
      ) : null}
      <FieldError message={errors.form} />
      <div className="flex justify-end gap-2">
        <button type="button" className={outlineBtn} onClick={onClose}>
          {t("plans.cancel")}
        </button>
        <button
          type="submit"
          className={primaryBtn}
          disabled={progress !== null}
        >
          {progress !== null ? t("plans.saving") : t("plans.save")}
        </button>
      </div>
    </form>
  );
}

function RegisterTab({ farmId, type }: { farmId: string; type: RecordType }) {
  const { t, i18n } = useTranslation();
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language);
  const queryClient = useQueryClient();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [kindFilter, setKindFilter] = useState<string | null>(null);
  const listQuery = useQuery({
    queryKey: ["compliance", farmId, type],
    queryFn: () =>
      apiGet<RecordList>(`/v1/farms/${farmId}/compliance/records?type=${type}`),
  });
  const blocksQuery = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
  });

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["compliance", farmId] });
  }

  async function openFile(row: ComplianceRecord) {
    const blob = await apiFetchBlob(
      `/v1/farms/${farmId}/compliance/records/${row.id}/file`,
    );
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank", "noopener");
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
  }

  async function remove(row: ComplianceRecord) {
    try {
      await apiSend(
        "DELETE",
        `/v1/farms/${farmId}/compliance/records/${row.id}`,
        undefined,
        {
          "If-Match": String(row.version),
        },
      );
    } finally {
      refresh();
    }
  }

  if (listQuery.isPending) return <PageSkeleton />;
  if (listQuery.isError) return <LoadError onRetry={refresh} />;
  const { summary } = listQuery.data;
  const rows = listQuery.data.records.filter(
    (row) => kindFilter === null || row.kind === kindFilter,
  );
  const date = (value: string | null) =>
    value === null ? "—" : formatMediumDate(value, lang);

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-4 gap-3">
        <Tile
          label={t(`compliance.tiles.${type}`)}
          value={String(summary.count)}
        />
        <Tile
          label={t("compliance.tiles.due30")}
          value={String(summary.due_30d)}
          calculated
        />
        <Tile
          label={t("compliance.tiles.overdue")}
          value={String(summary.overdue)}
          calculated
        />
        {type === "equipment_check" ? (
          <Tile
            label={t("compliance.tiles.failed")}
            value={String(summary.failed)}
            calculated
          />
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <ChoiceChip
          selected={kindFilter === null}
          onClick={() => setKindFilter(null)}
        >
          {t("compliance.allKinds")}
        </ChoiceChip>
        {KINDS[type].map((option) => (
          <ChoiceChip
            key={option}
            selected={kindFilter === option}
            onClick={() => setKindFilter(option)}
          >
            {t(`compliance.kinds.${type}.${option}`)}
          </ChoiceChip>
        ))}
        <button
          type="button"
          className={`${primaryBtn} ms-auto`}
          onClick={() => setDrawerOpen(true)}
        >
          {t(`compliance.add.${type}`)}
        </button>
      </div>
      <section className={cardClass}>
        {rows.length === 0 ? (
          <div className="flex flex-col items-center gap-2 px-6 py-12 text-center">
            <p className="text-[15px] font-bold">
              {t(`compliance.empty.${type}`)}
            </p>
            <p className="max-w-[460px] text-[13px] text-mut">
              {t("compliance.emptyText")}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-[13px]">
              <thead className="text-[12px] uppercase tracking-wide text-mut">
                <tr className="border-b border-line">
                  <th className="py-2 pe-3 text-start">
                    {t("compliance.fields.title")}
                  </th>
                  <th className="py-2 pe-3 text-start">
                    {t("compliance.fields.kind")}
                  </th>
                  <th className="py-2 pe-3 text-start">
                    {t("compliance.fields.scope")}
                  </th>
                  <th className="py-2 pe-3 text-start">
                    {t("compliance.fields.date")}
                  </th>
                  <th className="py-2 pe-3 text-start">
                    {type === "document"
                      ? t("compliance.fields.reviewBy")
                      : t("compliance.fields.nextDue")}
                  </th>
                  <th className="py-2 text-end" />
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr
                    key={row.id}
                    className="border-b border-line align-top last:border-b-0"
                  >
                    <td className="py-2.5 pe-3">
                      <p className="font-semibold">{row.title}</p>
                      <p className="text-[12px] text-mut">
                        {[
                          row.version_label,
                          row.provider,
                          row.result
                            ? t(`compliance.result.${row.result}`)
                            : null,
                        ]
                          .filter((v) => v !== null)
                          .join(" · ")}
                      </p>
                    </td>
                    <td className="py-2.5 pe-3">
                      {t(`compliance.kinds.${type}.${row.kind}`)}
                    </td>
                    <td className="py-2.5 pe-3">
                      {row.block_name ?? t("compliance.wholeFarm")}
                    </td>
                    <td className="py-2.5 pe-3">{date(row.record_date)}</td>
                    <td
                      className={`py-2.5 pe-3 ${row.overdue ? "font-semibold text-red" : row.due_soon ? "font-semibold text-amb" : ""}`}
                    >
                      {date(row.due_on)}
                    </td>
                    <td className="py-2.5 text-end">
                      {row.has_file ? (
                        <button
                          type="button"
                          className="me-3 text-[12px] font-semibold text-pri hover:underline"
                          onClick={() => void openFile(row)}
                        >
                          {t("compliance.openFile")}
                        </button>
                      ) : null}
                      <button
                        type="button"
                        className="text-[12px] font-semibold text-red hover:underline"
                        onClick={() => void remove(row)}
                      >
                        {t("people.delete")}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <Drawer
        open={drawerOpen}
        onOpenChange={setDrawerOpen}
        crumb={t("compliance.title")}
        title={t(`compliance.add.${type}`)}
      >
        {drawerOpen ? (
          <RecordForm
            farmId={farmId}
            type={type}
            blocks={blocksQuery.data ?? []}
            onClose={() => setDrawerOpen(false)}
            onSaved={refresh}
          />
        ) : null}
      </Drawer>
    </div>
  );
}

export function CompliancePage() {
  const { t, i18n } = useTranslation();
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language);
  const { currentFarmId } = useAuth();
  const farmId = currentFarmId ?? "";
  const [tab, setTab] = useState<Tab>("overview");
  const tabs: Tab[] = [
    "overview",
    "documents",
    "self_assessment",
    "lab",
    "water",
    "equipment",
    "farm_map",
    "audit_pack",
  ];
  const counts = useQuery({
    queryKey: ["compliance", farmId, "overview"],
    queryFn: async () => {
      const [docs, labs, checks] = await Promise.all(
        (["document", "lab_analysis", "equipment_check"] as RecordType[]).map(
          (type) =>
            apiGet<RecordList>(
              `/v1/farms/${farmId}/compliance/records?type=${type}`,
            ),
        ),
      );
      return { docs: docs.summary, labs: labs.summary, checks: checks.summary };
    },
    enabled: farmId !== "" && tab === "overview",
  });
  const recordType = TAB_TYPE[tab];

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        crumb={t("nav.farm")}
        title={t("compliance.title")}
        sub={t("compliance.sub")}
      />
      <nav className="flex flex-wrap gap-1 border-b border-line">
        {tabs.map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`-mb-px px-3 py-2 text-[13px] font-semibold ${
              tab === key ? "border-b-2 border-pri text-text" : "text-mut"
            }`}
          >
            {t(`compliance.tabs.${key}`)}
          </button>
        ))}
      </nav>

      {tab === "overview" ? (
        <>
          <div className="rounded-2xl bg-mint px-4 py-3 text-[13px]">
            <p className="font-bold text-pri">
              {t("compliance.criteriaTitle")}
            </p>
            <p>{t("compliance.criteriaText")}</p>
          </div>
          <div className="grid grid-cols-4 gap-3">
            <Tile
              label={t("compliance.tiles.document")}
              value={counts.data ? String(counts.data.docs.count) : "—"}
            />
            <Tile
              label={t("compliance.tiles.lab_analysis")}
              value={counts.data ? String(counts.data.labs.count) : "—"}
            />
            <Tile
              label={t("compliance.tiles.equipment_check")}
              value={counts.data ? String(counts.data.checks.count) : "—"}
            />
            <Tile
              label={t("compliance.tiles.overdueAll")}
              value={
                counts.data
                  ? String(
                      counts.data.docs.overdue +
                        counts.data.labs.overdue +
                        counts.data.checks.overdue,
                    )
                  : "—"
              }
              calculated
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <Link
              to="/records"
              className={`inline-flex items-center ${outlineBtn}`}
            >
              {t("compliance.openRecords")}
            </Link>
            <Link
              to="/team?tab=workers"
              className={`inline-flex items-center ${outlineBtn}`}
            >
              {t("compliance.openPeople")}
            </Link>
          </div>
        </>
      ) : recordType !== undefined ? (
        <RegisterTab key={recordType} farmId={farmId} type={recordType} />
      ) : tab === "water" ? (
        <WaterTab farmId={farmId} lang={lang} onOpenLab={() => setTab("lab")} />
      ) : tab === "farm_map" ? (
        <FarmMapTab farmId={farmId} lang={lang} />
      ) : tab === "audit_pack" ? (
        <AuditTab
          farmId={farmId}
          today={new Date().toISOString().slice(0, 10)}
          lang={lang}
        />
      ) : PHASE2_TABS.includes(tab) ? (
        <section className={`${cardClass} py-12 text-center`}>
          <p className="text-[15px] font-bold">{t(`compliance.tabs.${tab}`)}</p>
          <p className="mt-1 text-[13px] text-mut">
            {t("compliance.phase2Text")}
          </p>
        </section>
      ) : null}
    </div>
  );
}
