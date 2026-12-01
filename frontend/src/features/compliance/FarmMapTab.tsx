import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { GeoPolygon } from "../../components/map/geometry";
import {
  SatelliteMap,
  type MapBlock,
  type MapPoint,
  type MarkerPosition,
} from "../../components/map/SatelliteMap";
import { ApiError, apiGet, apiSend, apiUpload } from "../../lib/api";
import { formatNumber } from "../../lib/format";
import type { BlockListItem } from "../blocks/types";
import { asNumber } from "../weather/format";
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

const KINDS = [
  "water_source",
  "chemical_store",
  "fertiliser_store",
  "fuel_tank",
  "building",
  "worker_facilities",
  "buffer_zone",
  "non_crop_area",
] as const;
type Kind = (typeof KINDS)[number];
const COLORS: Record<Kind, string> = {
  water_source: "#2563EB",
  chemical_store: "#DC2626",
  fertiliser_store: "#D97706",
  fuel_tank: "#7C2D12",
  building: "#6B7280",
  worker_facilities: "#7C3AED",
  buffer_zone: "#16A34A",
  non_crop_area: "#A3A3A3",
};
type Feature = {
  id: string;
  kind: Kind;
  name: string | null;
  geometry: { type: "Point"; coordinates: [number, number] } | GeoPolygon;
  area_ha: string | null;
  notes: string | null;
  has_file: boolean;
  version: number;
};
type FeatureList = { counts: Record<Kind, number>; features: Feature[] };

export function FarmMapTab({ farmId, lang }: { farmId: string; lang: string }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<Feature | null>(null);
  const [kind, setKind] = useState<Kind>("water_source");
  const [shape, setShape] = useState<"point" | "area">("point");
  const [point, setPoint] = useState<MarkerPosition | null>(null);
  const [polygon, setPolygon] = useState<GeoPolygon | null>(null);
  const [drawKey, setDrawKey] = useState(0);
  const [name, setName] = useState("");
  const [notes, setNotes] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const key = ["farm-features", farmId];
  const query = useQuery({
    queryKey: key,
    queryFn: () =>
      apiGet<FeatureList>(`/v1/farms/${farmId}/compliance/features`),
  });
  const blocksQuery = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
  });

  function start(item: Feature | null) {
    setEditing(item);
    setKind(item?.kind ?? "water_source");
    setShape(item?.geometry.type === "Polygon" ? "area" : "point");
    setPoint(null);
    setPolygon(null);
    setName(item?.name ?? "");
    setNotes(item?.notes ?? "");
    setFile(null);
    setErrors({});
    setDrawKey((n) => n + 1);
    setOpen(true);
  }

  async function save() {
    setSaving(true);
    setErrors({});
    try {
      let saved: Feature;
      if (editing === null) {
        const geometry =
          shape === "point"
            ? point === null
              ? null
              : { type: "Point", coordinates: [point.lon, point.lat] }
            : polygon;
        if (geometry === null) {
          setErrors({ geometry: "compliance.map.drawFirst" });
          return;
        }
        saved = await apiSend<Feature>(
          "POST",
          `/v1/farms/${farmId}/compliance/features`,
          {
            kind,
            name: name.trim() === "" ? null : name.trim(),
            notes: notes.trim() === "" ? null : notes.trim(),
            geometry,
          },
        );
      } else {
        saved = await apiSend<Feature>(
          "PATCH",
          `/v1/farms/${farmId}/compliance/features/${editing.id}`,
          {
            kind,
            name: name.trim() === "" ? null : name.trim(),
            notes: notes.trim() === "" ? null : notes.trim(),
          },
          { "If-Match": String(editing.version) },
        );
      }
      if (file !== null) {
        const form = new FormData();
        form.append("file", file);
        await apiUpload(
          `/v1/farms/${farmId}/compliance/features/${saved.id}/file`,
          form,
          undefined,
          {
            method: "PUT",
            headers: { "If-Match": String(saved.version) },
          },
        );
      }
      setOpen(false);
      await queryClient.invalidateQueries({ queryKey: key });
    } catch (err: unknown) {
      if (err instanceof ApiError && err.fields)
        setErrors(err.fields as Record<string, string>);
      else setErrors({ form: "compliance.map.saveError" });
      await queryClient.invalidateQueries({ queryKey: key });
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    if (editing === null) return;
    try {
      await apiSend(
        "DELETE",
        `/v1/farms/${farmId}/compliance/features/${editing.id}`,
        undefined,
        {
          "If-Match": String(editing.version),
        },
      );
      setOpen(false);
      await queryClient.invalidateQueries({ queryKey: key });
    } catch {
      setErrors({ form: "compliance.map.saveError" });
    }
  }

  if (query.isPending) return <PageSkeleton />;
  if (query.isError) return <LoadError onRetry={() => void query.refetch()} />;
  const { counts, features } = query.data;
  const blocks: MapBlock[] = (blocksQuery.data ?? [])
    .filter((b) => b.status !== "archived" && b.outline !== null)
    .map((b) => ({ id: `block-${b.id}`, name: b.name, outline: b.outline }));
  const areas: MapBlock[] = features
    .filter((f) => f.geometry.type === "Polygon")
    .map((f) => ({
      id: f.id,
      name: f.name ?? t(`compliance.map.kinds.${f.kind}`),
      outline: f.geometry as GeoPolygon,
      color: COLORS[f.kind],
    }));
  const points: MapPoint[] = features
    .filter((f) => f.geometry.type === "Point")
    .map((f) => {
      const [lon, lat] = (f.geometry as { coordinates: [number, number] })
        .coordinates;
      return {
        id: f.id,
        lat,
        lon,
        color: COLORS[f.kind],
        label: f.name ?? t(`compliance.map.kinds.${f.kind}`),
      };
    });
  const drawingArea = open && editing === null && shape === "area";
  const placing = open && editing === null && shape === "point";
  if (placing && point !== null) {
    points.push({
      id: "new",
      lat: point.lat,
      lon: point.lon,
      color: COLORS[kind],
      label: name || "—",
    });
  }
  const byId = (id: string) => features.find((f) => f.id === id);

  return (
    <div className="grid grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)] gap-4">
      <section className={cardClass}>
        <div className="mb-3 flex items-center justify-between">
          <p className="text-[13px] text-mut">{t("compliance.map.hint")}</p>
          <button
            type="button"
            className={primaryBtn}
            onClick={() => start(null)}
          >
            {t("compliance.map.add")}
          </button>
        </div>
        <SatelliteMap
          key={`${drawKey}-${drawingArea}`}
          height={520}
          blocks={[...blocks, ...areas]}
          points={points}
          drawing={drawingArea}
          initial={drawingArea ? { outline: null, row_line: null } : undefined}
          onChange={(value) => setPolygon(value.outline)}
          onMapClick={placing ? setPoint : undefined}
          onBlockClick={(id) => {
            const f = byId(id);
            if (f) start(f);
          }}
          onPointClick={(id) => {
            const f = byId(id);
            if (f) start(f);
          }}
        />
      </section>
      {open ? (
        <section className={cardClass}>
          <p className="text-[11px] font-semibold uppercase tracking-wide text-pri">
            {t("compliance.map.crumb")}
          </p>
          <h2 className="mb-3 text-[18px] font-bold">
            {editing === null
              ? t("compliance.map.add")
              : (editing.name ?? t(`compliance.map.kinds.${editing.kind}`))}
          </h2>
          <div className="flex flex-col gap-4">
            <div>
              <FieldLabel label={t("compliance.map.kind")} tag="required" />
              <div className="flex flex-wrap gap-2">
                {KINDS.map((k) => (
                  <ChoiceChip
                    key={k}
                    selected={kind === k}
                    onClick={() => setKind(k)}
                  >
                    {t(`compliance.map.kinds.${k}`)}
                  </ChoiceChip>
                ))}
              </div>
              <FieldError message={errors.kind} />
            </div>
            {editing === null ? (
              <div>
                <FieldLabel label={t("compliance.map.shape")} tag="required" />
                <div className="flex gap-2">
                  {(["point", "area"] as const).map((s) => (
                    <ChoiceChip
                      key={s}
                      selected={shape === s}
                      onClick={() => {
                        setShape(s);
                        setPoint(null);
                        setPolygon(null);
                        setDrawKey((n) => n + 1);
                      }}
                    >
                      {t(`compliance.map.shapes.${s}`)}
                    </ChoiceChip>
                  ))}
                </div>
                <p className="mt-1 text-[12px] text-mut">
                  {shape === "point"
                    ? t("compliance.map.pointHint")
                    : t("compliance.map.areaHint")}
                </p>
                <p className="mt-1 text-[12px] font-semibold text-pri">
                  {shape === "point"
                    ? point !== null
                      ? t("compliance.map.placed")
                      : ""
                    : polygon !== null
                      ? t("compliance.map.drawn")
                      : ""}
                </p>
                <FieldError message={errors.geometry} />
              </div>
            ) : editing.area_ha !== null ? (
              <div>
                <FieldLabel label={t("compliance.map.area")} />
                <p className="font-semibold" dir="ltr">
                  {formatNumber(asNumber(editing.area_ha), 2, lang)} ha
                </p>
              </div>
            ) : null}
            <div>
              <FieldLabel label={t("compliance.map.name")} tag="optional" />
              <input
                className={fieldClass}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <div>
              <FieldLabel label={t("compliance.map.notes")} tag="optional" />
              <textarea
                className={`${fieldClass} h-16 py-2`}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>
            <div>
              <FieldLabel label={t("compliance.map.file")} tag="optional" />
              <input
                type="file"
                accept={FILE_ACCEPT}
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
              {editing?.has_file ? (
                <button
                  type="button"
                  className="mt-1 block text-[12px] font-semibold text-pri"
                  onClick={() =>
                    void openFile(
                      `/v1/farms/${farmId}/compliance/features/${editing.id}/file`,
                    )
                  }
                >
                  {t("compliance.map.viewFile")}
                </button>
              ) : null}
              <FieldError message={errors.file} />
            </div>
            <FieldError message={errors.form} />
            <div className="flex items-center justify-between">
              {editing !== null ? (
                <button
                  type="button"
                  className="text-[13px] font-semibold text-red"
                  onClick={() => void remove()}
                >
                  {t("compliance.map.delete")}
                </button>
              ) : (
                <span />
              )}
              <div className="flex gap-2">
                <button
                  type="button"
                  className={outlineBtn}
                  onClick={() => setOpen(false)}
                >
                  {t("compliance.cancel")}
                </button>
                <button
                  type="button"
                  className={primaryBtn}
                  disabled={saving}
                  onClick={() => void save()}
                >
                  {t("compliance.map.save")}
                </button>
              </div>
            </div>
          </div>
        </section>
      ) : (
        <section className={cardClass}>
          <h2 className="mb-2 text-[15px] font-bold">
            {t("compliance.map.kindsTitle")}
          </h2>
          <ul className="text-[13px]">
            {KINDS.map((k) => (
              <li
                key={k}
                className="border-b border-line py-2.5 last:border-b-0"
              >
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 font-semibold">
                    <span
                      className="size-2.5 rounded-full"
                      style={{ backgroundColor: COLORS[k] }}
                    />
                    {t(`compliance.map.kinds.${k}`)}
                  </span>
                  <span className="font-semibold" dir="ltr">
                    {counts[k] === 0 ? "—" : counts[k]}
                  </span>
                </div>
                {features
                  .filter((f) => f.kind === k)
                  .map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      className="mt-1 block text-start text-[12px] text-pri hover:underline"
                      onClick={() => start(f)}
                    >
                      {f.name ?? t(`compliance.map.kinds.${f.kind}`)}
                      {f.area_ha !== null
                        ? ` · ${formatNumber(asNumber(f.area_ha), 2, lang)} ha`
                        : ""}
                      {f.has_file ? " · 📎" : ""}
                    </button>
                  ))}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
