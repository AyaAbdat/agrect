import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";
import { useAuth } from "../../app/auth";
import { Drawer } from "../../components/Drawer";
import { ApiError, apiGet, apiSend, apiUpload } from "../../lib/api";
import { activeLang } from "../blocks/types";
import { FILE_ACCEPT, openFile } from "../compliance/files";
import { operationTypeKey } from "../journal/display";
import type { OperationType } from "../journal/types";
import { formatMediumDate } from "../weather/format";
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
import { PersonAttendanceCard } from "./PersonAttendanceCard";
import type { PersonDetail, Qualification, QualificationKind } from "./types";
import { DateInput } from "../../components/DateInput"

const KINDS: QualificationKind[] = [
  "spray_applicator",
  "first_aid",
  "hygiene",
  "health_safety",
  "other",
];

const ERRORS: Record<string, string> = {
  "qualification.date_in_future": "people.errors.dateInFuture",
  "qualification.expiry_before_date": "people.errors.expiryBeforeDate",
  "conflict.version": "people.errors.conflict",
};

function QualificationForm({
  farmId,
  workerId,
  item,
  onClose,
  onSaved,
}: {
  farmId: string;
  workerId: string;
  item: Qualification | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const { t } = useTranslation();
  const [kind, setKind] = useState<QualificationKind | null>(
    item?.kind ?? null,
  );
  const [title, setTitle] = useState(item?.title ?? "");
  const [obtained, setObtained] = useState(item?.obtained_on ?? "");
  const [expires, setExpires] = useState(item?.expires_on ?? "");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  async function submit() {
    const next: Record<string, string> = {};
    if (kind === null) next.kind = "people.errors.kindRequired";
    if (obtained === "") next.obtained_on = "people.errors.dateRequired";
    if (Object.keys(next).length > 0) {
      setErrors(next);
      return;
    }
    setSaving(true);
    setErrors({});
    const body = {
      kind,
      title: title.trim() === "" ? null : title.trim(),
      obtained_on: obtained,
      expires_on: expires === "" ? null : expires,
    };
    try {
      if (item === null) {
        await apiSend(
          "POST",
          `/v1/farms/${farmId}/people/${workerId}/qualifications`,
          body,
        );
      } else {
        await apiSend(
          "PATCH",
          `/v1/farms/${farmId}/qualifications/${item.id}`,
          body,
          {
            "If-Match": String(item.version),
          },
        );
      }
      onSaved();
      onClose();
    } catch (error: unknown) {
      if (error instanceof ApiError) {
        const fields: Record<string, string> = {};
        for (const [field, code] of Object.entries(error.fields)) {
          fields[field] = ERRORS[code] ?? "people.errors.save";
        }
        setErrors(
          Object.keys(fields).length > 0
            ? fields
            : { form: ERRORS[error.code] ?? "people.errors.save" },
        );
      } else {
        setErrors({ form: "people.errors.save" });
      }
    } finally {
      setSaving(false);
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
        <FieldLabel label={t("people.qual.kind")} tag="required" />
        <div className="flex flex-wrap gap-2">
          {KINDS.map((option) => (
            <ChoiceChip
              key={option}
              selected={kind === option}
              onClick={() => setKind(option)}
            >
              {t(`people.kinds.${option}`)}
            </ChoiceChip>
          ))}
        </div>
        <FieldError message={errors.kind} />
      </div>
      <label className="block">
        <FieldLabel label={t("people.qual.title")} tag="optional" />
        <input
          className={fieldClass}
          value={title}
          placeholder={t("people.qual.titlePlaceholder")}
          onChange={(event) => setTitle(event.target.value)}
        />
      </label>
      <div className="grid grid-cols-2 gap-2.5">
        <label className="block">
          <FieldLabel label={t("people.qual.date")} tag="required" />
          <DateInput
            dir="ltr"
            className={fieldClass}
            value={obtained}
            onChange={(event) => setObtained(event.target.value)}
          />
          <FieldError message={errors.obtained_on} />
        </label>
        <label className="block">
          <FieldLabel label={t("people.qual.expires")} tag="optional" />
          <DateInput
            dir="ltr"
            className={fieldClass}
            value={expires}
            onChange={(event) => setExpires(event.target.value)}
          />
          <FieldError message={errors.expires_on} />
        </label>
      </div>
      <div>
        <FieldLabel label={t("people.qual.certificate")} tag="optional" />
        <p className="rounded-xl border border-dashed border-line px-3 py-2.5 text-[12px] text-mut">
          {t("people.qual.certificateLater")}
        </p>
      </div>
      <FieldError message={errors.form} />
      <div className="flex justify-end gap-2">
        <button type="button" className={outlineBtn} onClick={onClose}>
          {t("plans.cancel")}
        </button>
        <button type="submit" className={primaryBtn} disabled={saving}>
          {saving ? t("plans.saving") : t("plans.save")}
        </button>
      </div>
    </form>
  );
}

export function PersonPage() {
  const { t, i18n } = useTranslation();
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language);
  const { workerId = "" } = useParams();
  const { currentFarmId } = useAuth();
  const farmId = currentFarmId ?? "";
  const queryClient = useQueryClient();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editing, setEditing] = useState<Qualification | null>(null);

  const personQuery = useQuery({
    queryKey: ["person", farmId, workerId],
    queryFn: () =>
      apiGet<PersonDetail>(`/v1/farms/${farmId}/people/${workerId}`),
    enabled: farmId !== "" && workerId !== "",
  });

  function refresh() {
    void queryClient.invalidateQueries({
      queryKey: ["person", farmId, workerId],
    });
    void queryClient.invalidateQueries({ queryKey: ["people", farmId] });
    void queryClient.invalidateQueries({ queryKey: ["records", farmId] });
  }

  const [fileError, setFileError] = useState<string | undefined>();

  async function uploadCertificate(item: Qualification, file: File) {
    const form = new FormData();
    form.append("file", file);
    setFileError(undefined);
    try {
      await apiUpload(
        `/v1/farms/${farmId}/qualifications/${item.id}/file`,
        form,
        undefined,
        {
          method: "PUT",
          headers: { "If-Match": String(item.version) },
        },
      );
    } catch (err: unknown) {
      const code =
        err instanceof ApiError
          ? (err.fields as Record<string, string> | null)?.file
          : undefined;
      setFileError(code ?? "people.certificateError");
    } finally {
      refresh();
    }
  }

  async function removeCertificate(item: Qualification) {
    try {
      await apiSend(
        "DELETE",
        `/v1/farms/${farmId}/qualifications/${item.id}/file`,
        undefined,
        {
          "If-Match": String(item.version),
        },
      );
    } finally {
      refresh();
    }
  }

  async function remove(item: Qualification) {
    try {
      await apiSend(
        "DELETE",
        `/v1/farms/${farmId}/qualifications/${item.id}`,
        undefined,
        {
          "If-Match": String(item.version),
        },
      );
    } finally {
      refresh();
    }
  }

  if (personQuery.isPending) return <PageSkeleton />;
  if (personQuery.isError)
    return <LoadError onRetry={() => void personQuery.refetch()} />;
  const person = personQuery.data;
  const date = (value: string | null) =>
    value === null ? "—" : formatMediumDate(value, lang);

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={t("people.crumb")}
        title={person.worker.name}
        sub={t(`team.roles.${person.worker.role}`)}
        actions={
          <Link to="/team" className={`inline-flex items-center ${outlineBtn}`}>
            {t("people.back")}
          </Link>
        }
      />

      <section className={cardClass}>
        <h2 className="mb-2 text-[15px] font-bold">{t("people.details")}</h2>
        <dl className="grid grid-cols-[180px_1fr] gap-y-2 text-[13px]">
          <dt className="text-mut">{t("team.workers.name")}</dt>
          <dd className="font-semibold">{person.worker.name}</dd>
          <dt className="text-mut">{t("team.workers.role")}</dt>
          <dd>{t(`team.roles.${person.worker.role}`)}</dd>
          <dt className="text-mut">{t("team.workers.phone")}</dt>
          <dd dir="ltr" className="text-start">
            {person.worker.phone ?? "—"}
          </dd>
          <dt className="text-mut">{t("people.login")}</dt>
          <dd>{person.login ? t("people.yes") : t("people.noLogin")}</dd>
          <dt className="text-mut">{t("team.workers.active")}</dt>
          <dd>{person.worker.active ? t("people.yes") : t("people.no")}</dd>
        </dl>
      </section>

      <PersonAttendanceCard farmId={farmId} workerId={workerId} />

      <section className={cardClass}>
        <div className="mb-3 flex items-start justify-between">
          <div>
            <h2 className="text-[15px] font-bold">
              {t("people.qualifications")}
            </h2>
            <p className="text-[12px] text-mut">
              {t("people.qualificationsSub")}
            </p>
          </div>
          <button
            type="button"
            className={primaryBtn}
            onClick={() => {
              setEditing(null);
              setDrawerOpen(true);
            }}
          >
            {t("people.addQualification")}
          </button>
        </div>
        {person.qualifications.length === 0 ? (
          <p className="py-6 text-center text-[13px] text-mut">
            {t("people.noQualifications")}
          </p>
        ) : (
          <table className="w-full text-[13px]">
            <thead className="text-[12px] uppercase tracking-wide text-mut">
              <tr className="border-b border-line">
                <th className="py-2 pe-3 text-start">
                  {t("people.qual.kind")}
                </th>
                <th className="py-2 pe-3 text-start">
                  {t("people.qual.title")}
                </th>
                <th className="py-2 pe-3 text-start">
                  {t("people.qual.date")}
                </th>
                <th className="py-2 pe-3 text-start">
                  {t("people.qual.expires")}
                </th>
                <th className="py-2 pe-3 text-start">
                  {t("people.certificate")}
                </th>
                <th className="py-2 text-end" />
              </tr>
            </thead>
            <tbody>
              {person.qualifications.map((item) => (
                <tr
                  key={item.id}
                  className="border-b border-line last:border-b-0"
                >
                  <td className="py-2.5 pe-3 font-semibold">
                    {t(`people.kinds.${item.kind}`)}
                  </td>
                  <td className="py-2.5 pe-3">{item.title ?? "—"}</td>
                  <td className="py-2.5 pe-3">{date(item.obtained_on)}</td>
                  <td className="py-2.5 pe-3">
                    {date(item.expires_on)}
                    {!item.valid_today ? (
                      <span className="ms-2 rounded-full bg-[#FEE2E2] px-2 py-0.5 text-[12px] font-semibold text-red">
                        {t("people.expired")}
                      </span>
                    ) : item.expiring_60d ? (
                      <span className="ms-2 rounded-full bg-[#FEF3C7] px-2 py-0.5 text-[12px] font-semibold text-amb">
                        {t("people.expiringSoon")}
                      </span>
                    ) : null}
                  </td>
                  <td className="py-2.5 pe-3">
                    {item.has_file ? (
                      <span className="flex flex-wrap items-center gap-x-3">
                        <button
                          type="button"
                          className="text-[12px] font-semibold text-pri hover:underline"
                          onClick={() =>
                            void openFile(
                              `/v1/farms/${farmId}/qualifications/${item.id}/file`,
                            )
                          }
                        >
                          {t("people.viewCertificate")}
                        </button>
                        <button
                          type="button"
                          className="text-[12px] text-mut hover:underline"
                          onClick={() => void removeCertificate(item)}
                        >
                          {t("people.removeCertificate")}
                        </button>
                      </span>
                    ) : (
                      <label className="cursor-pointer text-[12px] font-semibold text-pri hover:underline">
                        {t("people.attachCertificate")}
                        <input
                          type="file"
                          accept={FILE_ACCEPT}
                          className="hidden"
                          onChange={(e) => {
                            const file = e.target.files?.[0];
                            if (file) void uploadCertificate(item, file);
                            e.target.value = "";
                          }}
                        />
                      </label>
                    )}
                  </td>
                  <td className="py-2.5 text-end">
                    <button
                      type="button"
                      className="me-3 text-[12px] font-semibold text-pri hover:underline"
                      onClick={() => {
                        setEditing(item);
                        setDrawerOpen(true);
                      }}
                    >
                      {t("people.edit")}
                    </button>
                    <button
                      type="button"
                      className="text-[12px] font-semibold text-red hover:underline"
                      onClick={() => void remove(item)}
                    >
                      {t("people.delete")}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <FieldError message={fileError} />
        <p className="mt-2 text-[12px] text-mut">
          {t("people.certificateHint")}
        </p>
      </section>

      <section className={cardClass}>
        <h2 className="text-[15px] font-bold">{t("people.records")}</h2>
        <p className="mb-3 text-[12px] text-mut">{t("people.recordsSub")}</p>
        {person.records.length === 0 ? (
          <p className="py-6 text-center text-[13px] text-mut">
            {t("people.noRecords")}
          </p>
        ) : (
          <table className="w-full text-[13px]">
            <thead className="text-[12px] uppercase tracking-wide text-mut">
              <tr className="border-b border-line">
                <th className="py-2 pe-3 text-start">{t("records.colDate")}</th>
                <th className="py-2 pe-3 text-start">{t("people.record")}</th>
                <th className="py-2 pe-3 text-start">
                  {t("records.colBlocks")}
                </th>
                <th className="py-2 text-start">{t("people.as")}</th>
              </tr>
            </thead>
            <tbody>
              {person.records.map((row) => (
                <tr
                  key={row.operation_id}
                  className="border-b border-line last:border-b-0"
                >
                  <td className="py-2.5 pe-3">{date(row.date)}</td>
                  <td className="py-2.5 pe-3">
                    {t(operationTypeKey(row.type as OperationType))}
                  </td>
                  <td className="py-2.5 pe-3">
                    <Link
                      to={`/blocks/${row.block_id}/journal`}
                      className="text-pri hover:underline"
                    >
                      {row.block_name}
                    </Link>
                  </td>
                  <td className="py-2.5">{t("people.asApplicator")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <Drawer
        open={drawerOpen}
        onOpenChange={setDrawerOpen}
        crumb={t("people.crumb")}
        title={
          editing === null
            ? t("people.addQualification")
            : t("people.editQualification")
        }
      >
        {drawerOpen ? (
          <QualificationForm
            key={editing?.id ?? "new"}
            farmId={farmId}
            workerId={workerId}
            item={editing}
            onClose={() => setDrawerOpen(false)}
            onSaved={refresh}
          />
        ) : null}
      </Drawer>
    </div>
  );
}
