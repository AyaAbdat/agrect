import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Drawer } from "../../components/Drawer";
import { ApiError, apiGet, apiSend, apiUpload } from "../../lib/api";
import { formatNumber } from "../../lib/format";
import {
  asNumber,
  decimalInput,
  formatMediumDate,
  isDecimal,
  wireDecimal,
} from "../weather/format";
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
import { FILE_ACCEPT, openFile } from "./files";
import { DateInput } from "../../components/DateInput"

type Source = {
  id: string;
  name: string;
  kind: string;
  ec_ds_m: string | null;
  permit_needed: "yes" | "no" | "unsure" | null;
  permit_expires_on: string | null;
  expires_in_days: number | null;
  allowed_m3: string | null;
  allowed_per: "year" | "season" | "month" | null;
  conditions: string | null;
  has_file: boolean;
  period_from: string | null;
  period_to: string | null;
  used_m3: string | null;
  left_m3: string | null;
  blocks: string[];
  pumps: number;
  version: number;
};
type WaterList = { today: string; sources: Source[]; water_analyses: number };
const KINDS = ["borehole", "well", "basin", "canal", "network", "other"];

export function WaterTab({
  farmId,
  lang,
  onOpenLab,
}: {
  farmId: string;
  lang: string;
  onOpenLab: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [newName, setNewName] = useState("");
  const [newKind, setNewKind] = useState("borehole");
  const [addError, setAddError] = useState<string | undefined>();
  const [needed, setNeeded] = useState<Source["permit_needed"]>(null);
  const [expires, setExpires] = useState("");
  const [allowed, setAllowed] = useState("");
  const [per, setPer] = useState<Source["allowed_per"]>(null);
  const [conditions, setConditions] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState(false);
  const key = ["compliance-water", farmId];
  const query = useQuery({
    queryKey: key,
    queryFn: () =>
      apiGet<WaterList>(`/v1/farms/${farmId}/compliance/water-sources`),
  });

  function pick(source: Source) {
    setSelected(source.id);
    setNeeded(source.permit_needed);
    setExpires(source.permit_expires_on ?? "");
    setAllowed(decimalInput(source.allowed_m3));
    setPer(source.allowed_per);
    setConditions(source.conditions ?? "");
    setErrors({});
    setSaved(false);
  }

  async function addSource() {
    if (newName.trim() === "") {
      setAddError("compliance.water.nameRequired");
      return;
    }
    try {
      await apiSend("POST", `/v1/farms/${farmId}/water-sources`, {
        name: newName.trim(),
        kind: newKind,
      });
      setAdding(false);
      setNewName("");
      await queryClient.invalidateQueries({ queryKey: key });
    } catch {
      setAddError("compliance.water.saveError");
    }
  }

  async function savePermit(source: Source) {
    if (allowed.trim() !== "" && !isDecimal(allowed)) {
      setErrors({ allowed_m3: "compliance.water.number" });
      return;
    }
    try {
      const out = await apiSend<Source>(
        "PATCH",
        `/v1/farms/${farmId}/compliance/water-sources/${source.id}/permit`,
        {
          permit_needed: needed,
          permit_expires_on: expires === "" ? null : expires,
          allowed_m3: allowed.trim() === "" ? null : wireDecimal(allowed),
          allowed_per: per,
          conditions: conditions.trim() === "" ? null : conditions.trim(),
        },
        { "If-Match": String(source.version) },
      );
      setSaved(true);
      setErrors({});
      queryClient.setQueryData<WaterList>(key, (old) =>
        old === undefined
          ? old
          : {
              ...old,
              sources: old.sources.map((s) => (s.id === out.id ? out : s)),
            },
      );
    } catch (err: unknown) {
      if (err instanceof ApiError && err.fields)
        setErrors(err.fields as Record<string, string>);
      else
        setErrors({
          form:
            err instanceof ApiError && err.status === 409
              ? "compliance.water.conflict"
              : "compliance.water.saveError",
        });
    }
  }

  async function uploadPermit(source: Source, file: File) {
    const form = new FormData();
    form.append("file", file);
    try {
      await apiUpload(
        `/v1/farms/${farmId}/compliance/water-sources/${source.id}/permit/file`,
        form,
        undefined,
        {
          method: "PUT",
          headers: { "If-Match": String(source.version) },
        },
      );
      await queryClient.invalidateQueries({ queryKey: key });
    } catch (err: unknown) {
      const code =
        err instanceof ApiError
          ? (err.fields as Record<string, string> | null)?.file
          : undefined;
      setErrors({ file: code ?? "compliance.water.saveError" });
    }
  }

  if (query.isPending) return <PageSkeleton />;
  if (query.isError) return <LoadError onRetry={() => void query.refetch()} />;
  const { sources, water_analyses } = query.data;
  const current = sources.find((s) => s.id === selected) ?? null;
  const m3 = (value: string | null) =>
    value === null ? "—" : `${formatNumber(asNumber(value), 0, lang)} m³`;

  return (
    <div className="grid grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] gap-4">
      <div className="flex flex-col gap-4">
        <section className={cardClass}>
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-[15px] font-bold">
              {t("compliance.water.title")}
            </h2>
            <button
              type="button"
              className={primaryBtn}
              onClick={() => setAdding(true)}
            >
              {t("compliance.water.add")}
            </button>
          </div>
          <table className="w-full text-[13px]">
            <thead className="text-[12px] uppercase tracking-wide text-mut">
              <tr className="border-b border-line">
                <th className="py-2 text-start">
                  {t("compliance.water.cols.name")}
                </th>
                <th className="py-2 text-start">
                  {t("compliance.water.cols.kind")}
                </th>
                <th className="py-2 text-start">
                  {t("compliance.water.cols.permit")}
                </th>
                <th className="py-2 text-start">
                  {t("compliance.water.cols.expires")}
                </th>
                <th className="py-2 text-start">
                  {t("compliance.water.cols.used")}
                </th>
              </tr>
            </thead>
            <tbody>
              {sources.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center">
                    <p className="font-semibold">
                      {t("compliance.water.empty")}
                    </p>
                    <p className="text-[12px] text-mut">
                      {t("compliance.water.emptyText")}
                    </p>
                  </td>
                </tr>
              ) : (
                sources.map((s) => (
                  <tr
                    key={s.id}
                    className={`cursor-pointer border-b border-line last:border-b-0 ${s.id === selected ? "bg-[#F2F8F4]" : ""}`}
                    onClick={() => pick(s)}
                  >
                    <td className="py-2.5 font-semibold text-pri">{s.name}</td>
                    <td className="py-2.5">{t(`station.kinds.${s.kind}`)}</td>
                    <td className="py-2.5">
                      {s.permit_needed === null
                        ? "—"
                        : t(`compliance.water.needed.${s.permit_needed}`)}
                    </td>
                    <td
                      className={`py-2.5 ${s.expires_in_days !== null && s.expires_in_days < 0 ? "font-semibold text-red" : ""}`}
                    >
                      {s.permit_expires_on === null
                        ? "—"
                        : formatMediumDate(s.permit_expires_on, lang)}
                    </td>
                    <td className="py-2.5" dir="ltr">
                      {s.used_m3 === null
                        ? "—"
                        : `${m3(s.used_m3)} / ${m3(s.allowed_m3)}`}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </section>
        <section className={cardClass}>
          <h2 className="text-[15px] font-bold">
            {t("compliance.water.permitTitle")}
          </h2>
          {current === null ? (
            <p className="mt-1 text-[13px] text-mut">
              {t("compliance.water.permitHint")}
            </p>
          ) : (
            <form
              className="mt-3 grid grid-cols-2 gap-4"
              onSubmit={(e) => {
                e.preventDefault();
                void savePermit(current);
              }}
            >
              <p className="col-span-2 font-semibold">{current.name}</p>
              <div className="col-span-2">
                <FieldLabel
                  label={t("compliance.water.fields.needed")}
                  tag="optional"
                />
                <div className="flex gap-2">
                  {(["yes", "no", "unsure"] as const).map((v) => (
                    <ChoiceChip
                      key={v}
                      selected={needed === v}
                      onClick={() => setNeeded(needed === v ? null : v)}
                    >
                      {t(`compliance.water.needed.${v}`)}
                    </ChoiceChip>
                  ))}
                </div>
              </div>
              <div>
                <FieldLabel
                  label={t("compliance.water.fields.document")}
                  tag="optional"
                />
                <div className="flex items-center gap-2">
                  <label
                    className={`${outlineBtn} inline-flex cursor-pointer items-center`}
                  >
                    {current.has_file
                      ? t("compliance.water.replace")
                      : t("compliance.water.attach")}
                    <input
                      type="file"
                      accept={FILE_ACCEPT}
                      className="hidden"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) void uploadPermit(current, file);
                        e.target.value = "";
                      }}
                    />
                  </label>
                  {current.has_file ? (
                    <button
                      type="button"
                      className="text-[13px] font-semibold text-pri"
                      onClick={() =>
                        void openFile(
                          `/v1/farms/${farmId}/compliance/water-sources/${current.id}/permit/file`,
                        )
                      }
                    >
                      {t("compliance.water.view")}
                    </button>
                  ) : null}
                </div>
                <FieldError message={errors.file} />
              </div>
              <div>
                <FieldLabel
                  label={t("compliance.water.fields.expires")}
                  tag="optional"
                />
                <DateInput
                  className={fieldClass}
                  value={expires}
                  onChange={(e) => setExpires(e.target.value)}
                />
              </div>
              <div>
                <FieldLabel
                  label={t("compliance.water.fields.allowed")}
                  tag="optional"
                />
                <input
                  className={fieldClass}
                  inputMode="decimal"
                  dir="ltr"
                  value={allowed}
                  onChange={(e) => setAllowed(e.target.value)}
                />
                <FieldError message={errors.allowed_m3} />
              </div>
              <div>
                <FieldLabel
                  label={t("compliance.water.fields.per")}
                  tag="optional"
                />
                <div className="flex gap-2">
                  {(["year", "season", "month"] as const).map((v) => (
                    <ChoiceChip
                      key={v}
                      selected={per === v}
                      onClick={() => setPer(per === v ? null : v)}
                    >
                      {t(`compliance.water.per.${v}`)}
                    </ChoiceChip>
                  ))}
                </div>
              </div>
              <div className="col-span-2">
                <FieldLabel
                  label={t("compliance.water.fields.conditions")}
                  tag="optional"
                />
                <textarea
                  className={`${fieldClass} h-20 py-2`}
                  value={conditions}
                  onChange={(e) => setConditions(e.target.value)}
                />
              </div>
              <div className="col-span-2 flex items-center justify-end gap-3">
                {saved ? (
                  <span className="text-[12px] font-semibold text-pri">
                    {t("compliance.water.saved")}
                  </span>
                ) : null}
                <FieldError message={errors.form} />
                <button type="submit" className={primaryBtn}>
                  {t("compliance.water.save")}
                </button>
              </div>
            </form>
          )}
        </section>
      </div>
      <div className="flex flex-col gap-4">
        <section className={cardClass}>
          <div className="flex items-start justify-between">
            <div>
              <h2 className="text-[15px] font-bold">
                {t("compliance.water.useTitle")}
              </h2>
              <p className="text-[12px] text-mut">
                {current?.name ?? t("compliance.water.useSub")}
              </p>
            </div>
            <span className="rounded-full bg-[#D8F3DC] px-2 py-0.5 text-[12px] font-semibold text-pri">
              {t("compliance.calculated")}
            </span>
          </div>
          <dl className="mt-2 text-[13px]">
            {[
              [t("compliance.water.used"), m3(current?.used_m3 ?? null)],
              [t("compliance.water.allowed"), m3(current?.allowed_m3 ?? null)],
              [t("compliance.water.left"), m3(current?.left_m3 ?? null)],
              [
                t("compliance.water.expiresIn"),
                current?.expires_in_days == null
                  ? "—"
                  : t("compliance.water.days", {
                      count: current.expires_in_days,
                    }),
              ],
            ].map(([label, value]) => (
              <div
                key={label}
                className="flex justify-between border-b border-line py-2.5 last:border-b-0"
              >
                <dt className="text-mut">{label}</dt>
                <dd className="font-semibold" dir="ltr">
                  {value}
                </dd>
              </div>
            ))}
          </dl>
          <p className="mt-2 text-[12px] text-mut">
            {current !== null && current.pumps === 0
              ? t("compliance.water.noPump")
              : current !== null && current.blocks.length > 0
                ? t("compliance.water.usedFrom", {
                    blocks: current.blocks.join(", "),
                  })
                : t("compliance.water.usedNote")}
          </p>
          {current !== null && current.pumps === 0 ? (
            <Link
              to="/station"
              className="mt-2 inline-block text-[12px] font-semibold text-pri"
            >
              {t("compliance.openStation")}
            </Link>
          ) : null}
        </section>
        <section className={cardClass}>
          <h2 className="mb-2 text-[15px] font-bold">
            {t("compliance.water.analyses")}
          </h2>
          <p className="mb-3 text-[12px] text-mut">
            {t("compliance.water.analysesCount", { count: water_analyses })}
          </p>
          <button
            type="button"
            className={`${outlineBtn} w-full`}
            onClick={onOpenLab}
          >
            {t("compliance.water.openAnalyses")}
          </button>
        </section>
      </div>
      <Drawer
        open={adding}
        onOpenChange={setAdding}
        crumb={t("compliance.tabs.water")}
        title={t("compliance.water.add")}
      >
        <div className="flex flex-col gap-4">
          <div>
            <FieldLabel
              label={t("compliance.water.cols.name")}
              tag="required"
            />
            <input
              className={fieldClass}
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
            />
          </div>
          <div>
            <FieldLabel
              label={t("compliance.water.cols.kind")}
              tag="required"
            />
            <div className="flex flex-wrap gap-2">
              {KINDS.map((k) => (
                <ChoiceChip
                  key={k}
                  selected={newKind === k}
                  onClick={() => setNewKind(k)}
                >
                  {t(`station.kinds.${k}`)}
                </ChoiceChip>
              ))}
            </div>
          </div>
          <p className="text-[12px] text-mut">
            {t("compliance.water.sharedNote")}
          </p>
          <FieldError message={addError} />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              className={outlineBtn}
              onClick={() => setAdding(false)}
            >
              {t("compliance.cancel")}
            </button>
            <button
              type="button"
              className={primaryBtn}
              onClick={() => void addSource()}
            >
              {t("compliance.water.add")}
            </button>
          </div>
        </div>
      </Drawer>
    </div>
  );
}
