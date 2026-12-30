import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import { Link, useParams, useSearchParams } from "react-router"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { useAuth } from "../../app/auth"
import { canAdd } from "../../lib/access"
import { apiGet, apiSend } from "../../lib/api"
import { showDecimal, varietyName } from "../blocks/display"
import {
  activeLang,
  cropLabel,
  type BlockDetail,
  type BlockListItem,
  type CatalogVariety,
} from "../blocks/types"
import { CaptureMedia } from "../captures/CaptureMedia"
import { CapturePlace } from "../captures/CapturePlace"
import { captureErrorState } from "../captures/errors"
import { pointOf } from "../captures/location"
import { QuickCaptureDrawer } from "../captures/QuickCaptureDrawer"
import {
  captureCategoryKey,
  isWaitingForReview,
  type CaptureItem,
  type CaptureListOut,
} from "../captures/types"
import { shownMoney } from "../inventories/money"
import { RegisterHarvestDrawer } from "../harvest/RegisterHarvestDrawer"
import type { HarvestEntry, HarvestList } from "../harvest/types"
import { ConfirmDialog } from "../station/dialog"
import { LogIrrigationDrawer } from "../soilwater/LogIrrigationDrawer"
import type { FarmClock, IrrigationEvent, IrrigationEvents } from "../soilwater/types"
import { lastWeeksRange, weekRange } from "../../lib/weeks"
import { farmToday, formatMediumDate } from "../weather/format"
import {
  LoadError,
  PageHeader,
  PageSkeleton,
  cardClass,
  outlineBtn,
  primaryBtn,
} from "../weather/ui"
import {
  isoWeekText,
  itemTypeKey,
  journalDetailsText,
  journalTitleText,
  journalTypesQuery,
  labourDetailsText,
  machinesDetailsText,
  sourceBadgeClass,
  sourceKey,
  warningKey,
  warningText,
} from "./display"
import { ExportJournalDrawer } from "./ExportJournalDrawer"
import { NewEntryDrawer } from "./NewEntryDrawer"
import type {
  JournalItem,
  JournalList,
  JournalTypeFilter,
  Operation,
  OperationList,
  OperationType,
} from "./types"
import { DateInput } from "../../components/DateInput"

/** Operation filter (urgent fix 5): starts on All; one operation shows only its entries. */
const OPERATION_FILTERS: JournalTypeFilter[] = [
  "all",
  "irrigation",
  "fertigation",
  "scouting",
  "treatment",
  "foliar",
  "weed",
  "pruning",
  "thinning",
  "harvest",
  "stages",
  "waiting_review",
  "more",
]

type JournalPeriod = "" | "this_week" | "last_2_weeks" | "last_4_weeks" | "exact"

function operationFilterKey(filter: JournalTypeFilter): string {
  switch (filter) {
    case "all":
      return "journal.operationAll"
    case "treatment":
      return "journal.types.treatment"
    case "weed":
      return "journal.types.weed"
    case "thinning":
      return "journal.types.thinning"
    case "foliar":
      return "journal.types.foliar"
    case "stages":
      return "journal.kind.stage"
    case "waiting_review":
      return "captures.waitingForReview"
    case "more":
      return "journal.moreTypes"
    default:
      return `journal.types.${filter}`
  }
}

const filterSelectClass =
  "h-10 w-full min-w-0 rounded-[10px] border border-[#C7D2C9] bg-white px-3 text-[13px] max-lg:h-9 max-lg:rounded-full max-lg:font-semibold"

function JournalSourceTag({ kind }: { kind: JournalItem["source"] }) {
  const { t } = useTranslation()
  if (kind === null) return null
  return (
    <span
      className={`shrink-0 rounded-full px-2 py-0.5 text-[12px] font-semibold ${sourceBadgeClass(kind)}`}
    >
      {t(sourceKey(kind))}
    </span>
  )
}

function journalPath(blockId: string, from: string | null, to: string | null, types: string | null) {
  const params = new URLSearchParams()
  if (from !== null) params.set("from", from)
  if (to !== null) params.set("to", to)
  if (types !== null) params.set("types", types)
  const query = params.toString()
  return query === "" ? `/v1/blocks/${blockId}/journal` : `/v1/blocks/${blockId}/journal?${query}`
}

/** Urgent fix 3: entries from other devices show up without a reload. */
const LIVE = {
  refetchOnMount: "always",
  refetchOnWindowFocus: "always",
  refetchInterval: 30_000,
} as const

export function JournalPage() {
  const { t, i18n } = useTranslation()
  const { blockId } = useParams()
  const { currentFarmId, access } = useAuth()
  const mayAdd = canAdd(access, "pests_spraying", "add_logs")
  const queryClient = useQueryClient()
  // Opening the Journal also refreshes the Alerts count, so both agree.
  useEffect(() => {
    if (currentFarmId !== null) void queryClient.invalidateQueries({ queryKey: ["alerts", currentFarmId, "count"] })
  }, [queryClient, currentFarmId])
  const lang = activeLang(i18n.resolvedLanguage ?? i18n.language)
  const farmId = currentFarmId
  const [period, setPeriod] = useState<JournalPeriod>("")
  const [filter, setFilter] = useState<JournalTypeFilter>("all")
  const [weekFrom, setWeekFrom] = useState<string>("")
  const [weekTo, setWeekTo] = useState<string>("")
  const [searchParams] = useSearchParams()
  const requestedType = searchParams.get("new")
  const [entryOpen, setEntryOpen] = useState(requestedType !== null && requestedType !== "")
  const [exportOpen, setExportOpen] = useState(false)
  const [entryType, setEntryType] = useState<OperationType | null>(
    requestedType !== null && requestedType !== "" ? (requestedType as OperationType) : null,
  )
  const [editingOperation, setEditingOperation] = useState<Operation | null>(null)
  const [irrigationOpen, setIrrigationOpen] = useState(false)
  const [harvestOpen, setHarvestOpen] = useState(false)
  const [irrigationEvent, setIrrigationEvent] = useState<IrrigationEvent | null>(null)
  const [harvestEntry, setHarvestEntry] = useState<HarvestEntry | null>(null)
  const [pendingDelete, setPendingDelete] = useState<Operation | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [editingCapture, setEditingCapture] = useState<CaptureItem | null>(null)
  const [captureDrawerOpen, setCaptureDrawerOpen] = useState(false)
  const [pendingCaptureDelete, setPendingCaptureDelete] = useState<CaptureItem | null>(null)
  const [captureDeleteError, setCaptureDeleteError] = useState<string | null>(null)
  const [deletingCapture, setDeletingCapture] = useState(false)
  const [reviewingCaptureId, setReviewingCaptureId] = useState<string | null>(null)
  const [captureBannerError, setCaptureBannerError] = useState<string | null>(null)

  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<FarmClock>(`/v1/farms/${farmId}`),
    enabled: farmId !== null,
  })
  const blocksQuery = useQuery({
    queryKey: ["blocks", farmId],
    queryFn: () => apiGet<BlockListItem[]>(`/v1/farms/${farmId}/blocks`),
    enabled: farmId !== null,
  })
  const blockQuery = useQuery({
    queryKey: ["block", blockId],
    queryFn: () => apiGet<BlockDetail>(`/v1/blocks/${blockId}`),
    enabled: blockId !== undefined,
  })
  // The variety shows once, in the block details at the top (urgent fix 5).
  const detailCropId = blockQuery.data?.crop?.id ?? null
  const varietiesQuery = useQuery({
    queryKey: ["catalog", "varieties", detailCropId],
    queryFn: () => apiGet<CatalogVariety[]>(`/v1/catalog/crops/${detailCropId}/varieties`),
    enabled: detailCropId !== null,
  })
  const today = farmQuery.data === undefined ? null : farmToday(farmQuery.data.timezone)
  const typesParam = journalTypesQuery(filter)
  // Weeks run Sunday to Saturday (urgent fix 5).
  const presetRange =
    today === null
      ? null
      : period === "this_week"
        ? weekRange(today)
        : period === "last_2_weeks"
          ? lastWeeksRange(today, 2)
          : period === "last_4_weeks"
            ? lastWeeksRange(today, 4)
            : null
  const fromParam =
    presetRange !== null ? presetRange.from : period === "exact" && weekFrom.trim() !== "" ? weekFrom : null
  const toParam =
    presetRange !== null ? presetRange.to : period === "exact" && weekTo.trim() !== "" ? weekTo : null
  const journalQuery = useQuery({
    ...LIVE,
    queryKey: ["journal", blockId, fromParam, toParam, typesParam],
    queryFn: () =>
      apiGet<JournalList>(journalPath(blockId ?? "", fromParam, toParam, typesParam)),
    enabled: blockId !== undefined,
  })
  const operationsQuery = useQuery({
    ...LIVE,
    queryKey: ["operations", farmId, blockId, fromParam, toParam],
    queryFn: () => {
      const params = new URLSearchParams()
      if (blockId !== undefined) params.set("block_id", blockId)
      if (fromParam !== null) params.set("from", fromParam)
      if (toParam !== null) params.set("to", toParam)
      return apiGet<OperationList>(`/v1/farms/${farmId}/operations?${params.toString()}`)
    },
    enabled: farmId !== null && blockId !== undefined,
  })
  const operationById = useMemo(
    () => new Map((operationsQuery.data?.operations ?? []).map((row) => [row.id, row])),
    [operationsQuery.data],
  )
  const eventsQuery = useQuery({
    ...LIVE,
    queryKey: ["irrigation-events", blockId, "all"],
    queryFn: () => apiGet<IrrigationEvents>(`/v1/blocks/${blockId}/irrigation-events`),
    enabled: blockId !== undefined,
  })
  const harvestQuery = useQuery({
    ...LIVE,
    queryKey: ["harvest", blockId],
    queryFn: () => apiGet<HarvestList>(`/v1/blocks/${blockId}/harvest`),
    enabled: blockId !== undefined,
  })
  const capturesQuery = useQuery({
    ...LIVE,
    queryKey: ["captures", farmId, blockId],
    queryFn: () =>
      apiGet<CaptureListOut>(
        `/v1/farms/${farmId}/captures?block_id=${encodeURIComponent(blockId ?? "")}`,
      ),
    enabled: farmId !== null && blockId !== undefined,
  })
  const captureById = useMemo(
    () => new Map((capturesQuery.data?.captures ?? []).map((row) => [row.id, row])),
    [capturesQuery.data],
  )
  const blockNameById = useMemo(
    () => new Map((blocksQuery.data ?? []).map((row) => [row.id, row.name])),
    [blocksQuery.data],
  )
  const rawItems = useMemo(() => {
    const list = journalQuery.data?.items ?? []
    const seen = new Set<string>()
    const unique: JournalItem[] = []
    for (const item of list) {
      const key = `${item.kind}:${item.link_id}`
      if (seen.has(key)) continue
      seen.add(key)
      unique.push(item)
    }
    return unique
  }, [journalQuery.data])
  const items = useMemo(() => {
    if (filter !== "waiting_review") return rawItems
    return rawItems.filter((item) => {
      if (item.kind !== "capture") return false
      const cap = captureById.get(item.link_id)
      return isWaitingForReview(cap?.review_status ?? item.review_status)
    })
  }, [rawItems, filter, captureById])

  if (blockId === undefined || farmId === null) return null
  if (
    farmQuery.isPending ||
    blockQuery.isPending ||
    journalQuery.isLoading ||
    farmQuery.data === undefined ||
    blockQuery.data === undefined
  ) {
    return <PageSkeleton />
  }
  if (farmQuery.isError || blockQuery.isError || journalQuery.isError || journalQuery.data === undefined) {
    return (
      <LoadError
        onRetry={() => {
          void queryClient.invalidateQueries({ queryKey: ["farm", farmId] })
          void queryClient.invalidateQueries({ queryKey: ["block", blockId] })
          void queryClient.invalidateQueries({ queryKey: ["journal", blockId] })
        }}
      />
    )
  }

  const block = blockQuery.data
  const zone = farmQuery.data.timezone
  const empty = items.length === 0

  function openCreate() {
    setEditingOperation(null)
    setEntryType(null)
    setEntryOpen(true)
  }

  function openOperationEdit(id: string) {
    void apiGet<Operation>(`/v1/operations/${id}`).then((body) => {
      setEditingOperation(body)
      setEntryType(body.type)
      setEntryOpen(true)
    })
  }

  function openIrrigation(item: JournalItem) {
    const event = eventsQuery.data?.events.find((row) => row.id === item.link_id) ?? null
    setIrrigationEvent(event)
    setIrrigationOpen(true)
  }

  function openHarvest(item: JournalItem) {
    const entry = harvestQuery.data?.entries.find((row) => row.id === item.link_id) ?? null
    setHarvestEntry(entry)
    setHarvestOpen(true)
  }

  function captureFromItem(item: JournalItem): CaptureItem | null {
    const existing = captureById.get(item.link_id)
    if (existing !== undefined) return existing
    if (
      typeof item.version !== "number" ||
      item.capture_kind === null ||
      item.capture_kind === undefined ||
      item.category === null ||
      item.category === undefined
    ) {
      return null
    }
    return {
      id: item.link_id,
      block_id: item.block_id ?? blockId ?? null,
      kind: item.capture_kind,
      category: item.category,
      row: item.row ?? null,
      position: item.position ?? null,
      caption: item.caption ?? null,
      review_status: item.review_status ?? "pending",
      has_file: item.has_file ?? false,
      version: item.version,
    }
  }

  async function markCaptureReviewed(capture: CaptureItem) {
    if (farmId === null) return
    setReviewingCaptureId(capture.id)
    setCaptureBannerError(null)
    try {
      await apiSend<CaptureItem>(
        "PATCH",
        `/v1/farms/${farmId}/captures/${capture.id}`,
        { review_status: "reviewed" },
        { "If-Match": String(capture.version) },
      )
      await queryClient.invalidateQueries({ queryKey: ["journal", blockId] })
      await queryClient.invalidateQueries({ queryKey: ["captures", farmId] })
    } catch (error: unknown) {
      const state = captureErrorState(error)
      setCaptureBannerError(state.form ?? "captures.errors.save")
      if (state.conflict) {
        await queryClient.invalidateQueries({ queryKey: ["journal", blockId] })
        await queryClient.invalidateQueries({ queryKey: ["captures", farmId] })
      }
    } finally {
      setReviewingCaptureId(null)
    }
  }

  async function confirmDeleteCapture() {
    if (pendingCaptureDelete === null || farmId === null) return
    setDeletingCapture(true)
    setCaptureDeleteError(null)
    try {
      await apiSend(
        "DELETE",
        `/v1/farms/${farmId}/captures/${pendingCaptureDelete.id}`,
        undefined,
        { "If-Match": String(pendingCaptureDelete.version) },
      )
      await queryClient.invalidateQueries({ queryKey: ["journal", blockId] })
      await queryClient.invalidateQueries({ queryKey: ["captures", farmId] })
      setPendingCaptureDelete(null)
    } catch (error: unknown) {
      const state = captureErrorState(error)
      setCaptureDeleteError(state.form ?? "captures.errors.delete")
      if (state.conflict) {
        await queryClient.invalidateQueries({ queryKey: ["journal", blockId] })
        await queryClient.invalidateQueries({ queryKey: ["captures", farmId] })
      }
    } finally {
      setDeletingCapture(false)
    }
  }

  async function confirmDelete() {
    if (pendingDelete === null) return
    setDeleting(true)
    setDeleteError(null)
    try {
      await apiSend("DELETE", `/v1/operations/${pendingDelete.id}`, undefined, {
        "If-Match": String(pendingDelete.version),
      })
    } catch {
      setDeleting(false)
      setDeleteError("journal.errors.save")
      return
    }
    await queryClient.invalidateQueries({ queryKey: ["journal", blockId] })
    await queryClient.invalidateQueries({ queryKey: ["operations", farmId, blockId] })
    await queryClient.invalidateQueries({ queryKey: ["labour-norms", farmId] })
    await queryClient.invalidateQueries({ queryKey: ["machines", farmId] })
    await queryClient.invalidateQueries({ queryKey: ["machine"] })
    await queryClient.invalidateQueries({ queryKey: ["maintenance-due", farmId] })
    setDeleting(false)
    setPendingDelete(null)
  }

  function RowList({ rows }: { rows: JournalItem[] }) {
    return (
      <ul className="divide-y divide-line">
        {rows.map((item) => {
          const isCapture = item.kind === "capture"
          const capture = isCapture ? captureFromItem(item) : null
          const captureKind = capture?.kind ?? item.capture_kind ?? null
          const captureCategory = capture?.category ?? item.category ?? null
          const captureHasFile = capture?.has_file ?? item.has_file ?? false
          const capturePoint = pointOf(capture)
          const captureWaiting =
            isCapture && isWaitingForReview(capture?.review_status ?? item.review_status)
          const captureBlockName =
            capture?.block_id !== null && capture?.block_id !== undefined
              ? (blockNameById.get(capture.block_id) ?? block.name)
              : block.name
          const capturePlaceParts = isCapture
            ? [
                captureBlockName,
                capture?.row ? t("captures.rowValue", { row: capture.row }) : null,
                capture?.position
                  ? t("captures.positionValue", { position: capture.position })
                  : null,
              ].filter((part): part is string => part !== null && part !== "")
            : []

          return (
            <li key={`${item.kind}-${item.link_id}`} className="flex flex-wrap items-start gap-3 py-3">
              <div className="min-w-[120px]">
                <p className="text-[13px] font-semibold">{formatMediumDate(item.date, lang)}</p>
                <p className="text-[12px] text-mut" dir="ltr">
                  {t("journal.isoWeek", { week: isoWeekText(item.date, lang) })}
                </p>
              </div>
              <span className="inline-flex rounded-full border border-line px-2 py-0.5 text-[12px] font-semibold">
                {t(itemTypeKey(item))}
              </span>
              <div className="min-w-0 flex-1">
                {isCapture &&
                captureHasFile &&
                (captureKind === "photo" || captureKind === "voice") &&
                farmId !== null ? (
                  <div className="mb-2">
                    <CaptureMedia
                      farmId={farmId}
                      captureId={item.link_id}
                      kind={captureKind}
                      alt={capture?.caption ?? journalTitleText(item, lang, t)}
                    />
                  </div>
                ) : null}
                <p className="text-[13px] font-semibold">
                  {journalTitleText(item, lang, t)}
                </p>
                {isCapture ? (
                  capturePlaceParts.length > 0 ? (
                    <p className="text-[12px] text-mut">{capturePlaceParts.join(" · ")}</p>
                  ) : null
                ) : (
                  (() => {
                    const op = item.kind === "operation" ? operationById.get(item.link_id) : undefined
                    const labour =
                      item.kind === "operation" ? (item.labour ?? op?.labour ?? null) : null
                    const machines =
                      item.kind === "operation" ? (item.machines ?? op?.machines ?? []) : []
                    const labourLine = labourDetailsText(labour, lang, t)
                    const machinesLine = machinesDetailsText(machines, lang, t)
                    const detailParts = [
                      journalDetailsText(item, lang, t),
                      labourLine,
                      machinesLine,
                    ].filter((part): part is string => part !== null && part !== "")
                    return detailParts.length > 0 ? (
                      <p className="text-[12px] text-mut">{detailParts.join(" · ")}</p>
                    ) : null
                  })()
                )}
                {item.cost_dzd !== null ? (
                  <p className="text-[12px] text-mut" dir="ltr">
                    {shownMoney(item, item.cost_dzd, lang, t)} {t("common.dzd")}
                  </p>
                ) : null}
                {item.warnings.map((warning, index) => (
                  <p key={warningKey(warning, index)} className="text-[12px] text-amb">
                    {warningText(warning, t)}
                  </p>
                ))}
                <div className="mt-1 flex flex-wrap items-center gap-2">
                  {isCapture && captureCategory !== null ? (
                    <span className="shrink-0 rounded-full border border-line bg-[#F9FAFB] px-2 py-0.5 text-[12px] font-semibold text-text">
                      {t(captureCategoryKey(captureCategory))}
                    </span>
                  ) : null}
                  {captureWaiting ? (
                    <span className="shrink-0 rounded-full bg-[#FEF3C7] px-2 py-0.5 text-[12px] font-semibold text-amb">
                      {t("captures.waitingForReview")}
                    </span>
                  ) : null}
                  <JournalSourceTag kind={item.source} />
                </div>
              </div>
              <div className="ms-auto flex flex-wrap items-center gap-2">
                {isCapture ? (
                  <>
                    {captureWaiting ? (
                      <button
                        type="button"
                        className={`${outlineBtn} disabled:cursor-not-allowed disabled:opacity-50`}
                        disabled={capture === null || reviewingCaptureId === item.link_id}
                        onClick={() => {
                          if (capture !== null) void markCaptureReviewed(capture)
                        }}
                      >
                        {reviewingCaptureId === item.link_id
                          ? t("captures.markingReviewed")
                          : t("captures.markReviewed")}
                      </button>
                    ) : null}
                    <DropdownMenu>
                      <DropdownMenuTrigger
                        className="inline-flex size-8 items-center justify-center rounded-full text-[16px] text-mut disabled:cursor-not-allowed disabled:opacity-40"
                        aria-label={t("journal.rowMenu")}
                        disabled={capture === null}
                      >
                        ⋯
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem
                          disabled={capture === null}
                          onClick={() => {
                            if (capture === null) return
                            setEditingCapture(capture)
                            setCaptureDrawerOpen(true)
                          }}
                        >
                          {t("journal.edit")}
                        </DropdownMenuItem>
                        <DropdownMenuItem
                          disabled={capture === null}
                          onClick={() => {
                            if (capture === null) return
                            setCaptureDeleteError(null)
                            setPendingCaptureDelete(capture)
                          }}
                        >
                          {t("journal.delete")}
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </>
                ) : null}
                {item.kind === "operation" ? (
                  <DropdownMenu>
                    <DropdownMenuTrigger
                      className="inline-flex size-8 items-center justify-center rounded-full text-[16px] text-mut"
                      aria-label={t("journal.rowMenu")}
                    >
                      ⋯
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuItem onClick={() => openOperationEdit(item.link_id)}>
                        {t("journal.edit")}
                      </DropdownMenuItem>
                      <DropdownMenuItem
                        onClick={() => {
                          void apiGet<Operation>(`/v1/operations/${item.link_id}`).then(setPendingDelete)
                        }}
                      >
                        {t("journal.delete")}
                      </DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                ) : null}
                {item.kind === "irrigation" ? (
                  <button type="button" className={outlineBtn} onClick={() => openIrrigation(item)}>
                    {t("journal.open")}
                  </button>
                ) : null}
                {item.kind === "harvest" ? (
                  <button type="button" className={outlineBtn} onClick={() => openHarvest(item)}>
                    {t("journal.open")}
                  </button>
                ) : null}
                {item.kind === "stage" ? (
                  <Link
                    to={`/blocks/${blockId}/stages/${item.link_id}`}
                    className={`inline-flex items-center ${outlineBtn}`}
                  >
                    {t("journal.openStage")}
                  </Link>
                ) : null}
              </div>
              {capturePoint !== null ? (
                <div className="w-full">
                  <CapturePlace point={capturePoint} blocks={blocksQuery.data ?? []} />
                </div>
              ) : null}
            </li>
          )
        })}
      </ul>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        crumb={t("nav.block")}
        title={t("journal.title")}
        sub={t("journal.sub")}
        details={t("blocks.setupSub", {
          crop: cropLabel(block.crop, lang) ?? t("common.missing"),
          variety: varietyName(block.plantings[0], varietiesQuery.data ?? []) ?? t("common.missing"),
          area: showDecimal(block.net_area_ha, 2, lang, t("common.missing")),
        })}
        actions={
          <>
            <button type="button" className={outlineBtn} onClick={() => setExportOpen(true)}>
              {t("journal.exportPdf")}
            </button>
            {mayAdd ? (
              <button type="button" className={primaryBtn} onClick={openCreate}>
                {t("journal.newEntry")}
              </button>
            ) : null}
          </>
        }
      />

      <div className="grid grid-cols-2 items-end gap-2 lg:flex lg:flex-wrap lg:gap-3">
        <label className="block min-w-0 lg:w-[214px]">
          <span className="mb-1.5 hidden text-[13px] font-semibold lg:block">
            {t("journal.periodLabel")}
          </span>
          <select
            className={filterSelectClass}
            aria-label={t("journal.periodLabel")}
            value={period}
            onChange={(change) => setPeriod(change.target.value as JournalPeriod)}
          >
            <option value="">{t("journal.periodAny")}</option>
            <option value="this_week">{t("journal.thisWeek")}</option>
            <option value="last_2_weeks">{t("journal.last2Weeks")}</option>
            <option value="last_4_weeks">{t("journal.last4Weeks")}</option>
            <option value="exact">{t("journal.exactDates")}</option>
          </select>
        </label>
        <label className="block min-w-0 lg:w-[214px]">
          <span className="mb-1.5 hidden text-[13px] font-semibold lg:block">
            {t("journal.operationLabel")}
          </span>
          <select
            className={filterSelectClass}
            aria-label={t("journal.operationLabel")}
            value={filter}
            onChange={(change) => setFilter(change.target.value as JournalTypeFilter)}
          >
            {OPERATION_FILTERS.map((option) => (
              <option key={option} value={option}>
                {t(operationFilterKey(option))}
              </option>
            ))}
          </select>
        </label>
        {period === "exact" ? (
          <div className="col-span-2 grid grid-cols-2 gap-2 lg:flex lg:gap-3">
            <label className="block min-w-0 lg:w-[180px]">
              <span className="mb-1.5 block text-[13px] font-semibold">{t("journal.dateFrom")}</span>
              <DateInput
                className={filterSelectClass}
                value={weekFrom}
                max={weekTo || undefined}
                onChange={(change) => setWeekFrom(change.target.value)}
              />
            </label>
            <label className="block min-w-0 lg:w-[180px]">
              <span className="mb-1.5 block text-[13px] font-semibold">{t("journal.dateTo")}</span>
              <DateInput
                className={filterSelectClass}
                value={weekTo}
                min={weekFrom || undefined}
                onChange={(change) => setWeekTo(change.target.value)}
              />
            </label>
          </div>
        ) : null}
      </div>

      {captureBannerError !== null ? (
        <div
          role="alert"
          className="rounded-xl bg-[#FEF2F2] px-3.5 py-2.5 text-[12px] font-medium text-red"
        >
          {t(captureBannerError)}
        </div>
      ) : null}

      <section className={cardClass}>
        <h2 className="text-[15px] font-bold">{t("journal.allEntries")}</h2>
        <p className="text-[12px] text-mut">{t("journal.allEntriesHint")}</p>
        {empty ? (
          <div className="flex flex-col items-center gap-3 px-6 py-16 text-center">
            <p className="text-[16px] font-bold">{t("journal.emptyTitle")}</p>
            <p className="max-w-[480px] text-[13px] text-mut">{t("journal.emptyText")}</p>
            {mayAdd ? (
              <button type="button" className={primaryBtn} onClick={openCreate}>
                {t("journal.newEntry")}
              </button>
            ) : null}
          </div>
        ) : (
          RowList({ rows: items })
        )}
      </section>

      <ExportJournalDrawer
        open={exportOpen}
        onOpenChange={setExportOpen}
        blockId={blockId}
        blockName={block.name}
        today={today ?? ""}
      />
      <NewEntryDrawer
        open={entryOpen}
        onOpenChange={setEntryOpen}
        farmId={farmId}
        block={block}
        blockId={blockId}
        timeZone={zone}
        operation={editingOperation}
        initialType={entryType}
        onOpenIrrigation={() => {
          setIrrigationEvent(null)
          setIrrigationOpen(true)
        }}
        onOpenHarvest={() => {
          setHarvestEntry(null)
          setHarvestOpen(true)
        }}
        onSaved={() => void journalQuery.refetch()}
      />
      <LogIrrigationDrawer
        open={irrigationOpen}
        onOpenChange={setIrrigationOpen}
        blockId={blockId}
        blockName={block.name}
        valves={block.valves}
        timeZone={zone}
        today={today ?? ""}
        event={irrigationEvent}
      />
      <RegisterHarvestDrawer
        open={harvestOpen}
        onOpenChange={setHarvestOpen}
        farmId={farmId}
        blocks={[block]}
        timeZone={zone}
        entry={harvestEntry}
        entryBlock={block}
      />
      <QuickCaptureDrawer
        open={captureDrawerOpen}
        onOpenChange={(nextOpen) => {
          setCaptureDrawerOpen(nextOpen)
          if (!nextOpen) setEditingCapture(null)
        }}
        farmId={farmId}
        blocks={blocksQuery.data ?? []}
        defaultBlockId={blockId}
        capture={editingCapture}
        onSaved={() => {
          setCaptureBannerError(null)
          void journalQuery.refetch()
          void capturesQuery.refetch()
        }}
      />
      {pendingDelete !== null ? (
        <ConfirmDialog
          title={t("journal.deleteTitle")}
          text={t("journal.deleteText")}
          cancelLabel={t("journal.cancel")}
          confirmLabel={t("journal.delete")}
          pending={deleting}
          error={deleteError === null ? null : t(deleteError)}
          onCancel={() => {
            setPendingDelete(null)
            setDeleteError(null)
          }}
          onConfirm={() => void confirmDelete()}
        />
      ) : null}
      {pendingCaptureDelete !== null ? (
        <ConfirmDialog
          title={t("captures.deleteTitle")}
          text={t("captures.deleteText")}
          cancelLabel={t("captures.cancel")}
          confirmLabel={t("journal.delete")}
          pending={deletingCapture}
          error={captureDeleteError === null ? null : t(captureDeleteError)}
          onCancel={() => {
            setPendingCaptureDelete(null)
            setCaptureDeleteError(null)
          }}
          onConfirm={() => void confirmDeleteCapture()}
        />
      ) : null}
    </div>
  )
}