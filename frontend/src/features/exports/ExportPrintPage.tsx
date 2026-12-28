import { useQuery } from "@tanstack/react-query"
import { useEffect } from "react"
import { useTranslation } from "react-i18next"
import { useNavigate, useSearchParams } from "react-router"
import { useAuth } from "../../app/auth"
import { apiGet, apiSend } from "../../lib/api"
import { useAuthImage } from "../../lib/useAuthImage"
import { LoadError, PageSkeleton } from "../weather/ui"
import { outlineButton, primaryButton } from "../pivots/ui"
import type { ExportLanguage, PrintData } from "./types"

const LANGUAGES = ["fr", "ar", "en"]

/** A report ready to print or to save as a PDF; the server writes it in its language. */
export function ExportPrintPage() {
  const { i18n } = useTranslation()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const { currentFarmId: farmId } = useAuth()
  const asked = params.get("language") ?? ""
  const language = (LANGUAGES.includes(asked) ? asked : "fr") as ExportLanguage
  const t = i18n.getFixedT(language)
  const query = useQuery({
    queryKey: ["export-print", farmId, params.toString()],
    queryFn: () =>
      apiSend<PrintData>("POST", `/v1/farms/${farmId}/exports`, {
        template: params.get("template"),
        format: "pdf",
        language,
        from: params.get("from"),
        to: params.get("to"),
        block_ids: params.getAll("block"),
        worker_ids: params.getAll("person"),
        file_name: params.get("name"),
      }),
    enabled: farmId !== null,
    gcTime: 0,
  })
  const farmQuery = useQuery({
    queryKey: ["farm", farmId],
    queryFn: () => apiGet<{ has_logo?: boolean }>(`/v1/farms/${farmId}`),
    enabled: farmId !== null,
  })
  const hasLogo = farmQuery.data?.has_logo === true
  const logo = useAuthImage(hasLogo ? `/v1/farms/${farmId}/logo` : null)
  const data = query.data
  const ready = data !== undefined && !farmQuery.isPending && (!hasLogo || logo !== null)

  // Browsers propose the page title as the name of the PDF.
  useEffect(() => {
    if (data === undefined) return
    const before = document.title
    document.title = data.file_name.replace(/\.pdf$/, "")
    return () => {
      document.title = before
    }
  }, [data])
  useEffect(() => {
    if (!ready) return
    const timer = window.setTimeout(() => window.print(), 600)
    return () => window.clearTimeout(timer)
  }, [ready])

  if (query.isError) {
    return <LoadError onRetry={() => void query.refetch()} pending={query.isFetching} />
  }
  if (data === undefined) return <PageSkeleton />
  return (
    <div
      dir={language === "ar" ? "rtl" : "ltr"}
      lang={language}
      className="min-h-screen bg-bg px-4 py-6 pt-[max(1.5rem,env(safe-area-inset-top))] text-text print:bg-white print:p-0"
    >
      <style>{"@page { size: A4 landscape; margin: 12mm }"}</style>
      <div className="mx-auto mb-4 flex max-w-[297mm] justify-between gap-2 print:hidden">
        <button type="button" className={outlineButton} onClick={() => void navigate(-1)}>
          {t("exports.back")}
        </button>
        <button type="button" className={primaryButton} onClick={() => window.print()}>
          {t("exports.savePdf")}
        </button>
      </div>
      <article className="mx-auto max-w-[297mm] rounded-xl border border-line bg-white p-5 text-black sm:p-8 print:max-w-none print:rounded-none print:border-0 print:p-0">
        <header className="flex items-center gap-4 border-b-2 border-black pb-4">
          {logo !== null ? <img src={logo} alt="" className="size-14 object-contain" /> : null}
          <div className="min-w-0">
            <p className="text-[20px] font-bold leading-tight">
              <bdi>{data.farm_name}</bdi>
            </p>
            <h1 className="text-[16px] font-bold">{data.title}</h1>
            <p className="text-[12px]">
              {data.period} · <bdi>{data.scope}</bdi>
            </p>
          </div>
        </header>
        {data.tables.map((table) => (
          <section key={table.title} className="mt-5">
            <h2 className="mb-2 break-after-avoid text-[14px] font-bold">{table.title}</h2>
            {table.rows.length === 0 ? (
              <p className="text-[12px]">{table.empty}</p>
            ) : (
              <div className="overflow-x-auto print:overflow-visible">
                <table className="w-full border-collapse text-[12px]">
                  <thead>
                    <tr>
                      {table.columns.map((column) => (
                        <th
                          key={column.label}
                          className="border border-[#999] bg-[#F1F3F1] px-1.5 py-1 text-start font-semibold"
                        >
                          {column.label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {[...table.rows, ...(table.total === null ? [] : [table.total])].map((cells, index) => (
                      <tr
                        key={index}
                        className={`break-inside-avoid ${index === table.rows.length ? "font-bold" : ""}`}
                      >
                        {cells.map((text, column) => (
                          <td
                            key={column}
                            className={`border border-[#999] px-1.5 py-1 align-top ${
                              table.columns[column].numeric ? "text-end whitespace-nowrap" : ""
                            }`}
                          >
                            <bdi>{text}</bdi>
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        ))}
        <footer className="mt-5 text-[12px]">
          {data.notes.map((note) => (
            <p key={note}>{note}</p>
          ))}
        </footer>
      </article>
    </div>
  )
}
