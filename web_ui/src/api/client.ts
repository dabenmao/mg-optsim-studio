import type {
  InstalledCapacities,
  JobDetail,
  JobDmapResponse,
  JobListItem,
  LibraryCatalogResponse,
  LibraryTariffItem,
  MonteCarloRiskResponse,
  MultiYearExpansionResponse,
  OperationalDmapMetric,
  OstSurfaceResponse,
  ProfilePreviewResponse,
  ProjectConfig,
  ScenarioTemplate,
  SensitivityMatrix,
  TariffSearchResponse,
  TimeseriesSlice,
  WeatherFetchResponse,
} from "../types/mg";

async function reqJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => reqJson<{ status: string; version: string; solver: string }>("/api/health"),
  templates: () => reqJson<ScenarioTemplate[]>("/api/templates"),
  validateConfig: (config: ProjectConfig) =>
    reqJson<{ valid: boolean; config: ProjectConfig }>("/api/config/validate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(config),
    }),
  uploadProfile: async (kind: string, file: File) => {
    const fd = new FormData();
    fd.append("kind", kind);
    fd.append("file", file);
    return reqJson<{
      kind: string;
      filename: string;
      path: string;
      n_rows: number;
      min: number;
      mean: number;
      max: number;
    }>("/api/uploads/profile", { method: "POST", body: fd });
  },
  listJobs: () => reqJson<JobListItem[]>("/api/jobs"),
  getJob: (jobId: string) => reqJson<JobDetail>(`/api/jobs/${encodeURIComponent(jobId)}`),
  deleteJob: (jobId: string) =>
    reqJson<{ deleted: boolean }>(`/api/jobs/${encodeURIComponent(jobId)}`, { method: "DELETE" }),
  runJob: (payload: {
    config: ProjectConfig;
    scheme_label: string;
    run_mode: "optimize_milp" | "fixed_backtest";
    fixed_capacities?: InstalledCapacities;
    milp_mode?: "aggregated_fast" | "full_year_exact";
    mip_rel_gap?: number;
    run_sensitivity?: boolean;
    export_excel?: boolean;
  }) =>
    reqJson<{ job_id: string; status: string; scheme_label: string }>("/api/jobs/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getTimeseries: (
    jobId: string,
    slice: "outage" | "peak_day" | "month" | "range" | "full",
    month = 1,
    startDay = 1,
    endDay = 7
  ) =>
    reqJson<TimeseriesSlice>(
      `/api/jobs/${encodeURIComponent(jobId)}/timeseries?slice=${slice}&month=${month}&max_points=960&start_day=${startDay}&end_day=${endDay}`
    ),
  exportTimeseriesSliceUrl: (jobId: string, startDay: number, endDay: number) =>
    `/api/jobs/${encodeURIComponent(jobId)}/timeseries/export?start_day=${startDay}&end_day=${endDay}`,
  recomputeSensitivity: (jobId: string, x_param: string, y_param: string) =>
    reqJson<SensitivityMatrix>(`/api/jobs/${encodeURIComponent(jobId)}/sensitivity`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ x_param, y_param }),
    }),
  exportUrl: (jobId: string, artifact: string) =>
    `/api/jobs/${encodeURIComponent(jobId)}/export/${encodeURIComponent(artifact)}`,
  fetchWeather: (payload: {
    lat: number;
    lon: number;
    tilt_deg?: number | null;
    azimuth_deg?: number | null;
    tracking_mode: "fixed" | "single_axis";
    system_loss_pct?: number;
    force_refresh?: boolean;
  }) =>
    reqJson<WeatherFetchResponse>("/api/resources/fetch-weather", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  previewProfiles: (config: ProjectConfig) =>
    reqJson<ProfilePreviewResponse>("/api/profiles/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(config),
    }),
  getJobDmap: (jobId: string, metric: OperationalDmapMetric) =>
    reqJson<JobDmapResponse>(
      `/api/jobs/${encodeURIComponent(jobId)}/dmap?metric=${encodeURIComponent(metric)}`
    ),
  getLibrary: () => reqJson<LibraryCatalogResponse>("/api/library"),
  searchTariffs: (params?: {
    country_code?: string;
    region?: string;
    customer_class?: string;
    voltage_level?: string;
    q?: string;
  }) => {
    const usp = new URLSearchParams();
    if (params?.country_code) usp.set("country_code", params.country_code);
    if (params?.region) usp.set("region", params.region);
    if (params?.customer_class) usp.set("customer_class", params.customer_class);
    if (params?.voltage_level) usp.set("voltage_level", params.voltage_level);
    if (params?.q) usp.set("q", params.q);
    const qs = usp.toString();
    return reqJson<TariffSearchResponse>(`/api/tariffs${qs ? `?${qs}` : ""}`);
  },
  saveCustomTariff: (item: LibraryTariffItem) =>
    reqJson<LibraryTariffItem>("/api/tariffs/custom", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(item),
    }),
  deleteCustomTariff: (id: string) =>
    reqJson<{ deleted: boolean; id: string }>(`/api/tariffs/custom/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),
  computeOst: (jobId: string, payload: { x_param: string; y_param: string; grid_size: 3 | 4 }) =>
    reqJson<OstSurfaceResponse>(`/api/jobs/${encodeURIComponent(jobId)}/ost`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  computeMultiYear: (
    jobId: string,
    payload: {
      load_growth_pct: number;
      pv_capex_decline_pct: number;
      bess_capex_decline_pct: number;
      wind_capex_decline_pct: number;
      milestones: number[];
    }
  ) =>
    reqJson<MultiYearExpansionResponse>(`/api/jobs/${encodeURIComponent(jobId)}/multi-year`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  computeMonteCarlo: (
    jobId: string,
    payload: {
      n_trials: number;
      pv_sigma_pct: number;
      load_sigma_pct: number;
      tariff_sigma_pct: number;
      fuel_sigma_pct: number;
      capex_sigma_pct: number;
      outage_sigma_pct: number;
      seed?: number;
    }
  ) =>
    reqJson<MonteCarloRiskResponse>(`/api/jobs/${encodeURIComponent(jobId)}/monte-carlo`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  proposalUrl: (jobId: string, format: "docx" | "pdf", lang: "zh" | "en") =>
    `/api/jobs/${encodeURIComponent(jobId)}/proposal?format=${encodeURIComponent(format)}&lang=${encodeURIComponent(lang)}`,
};
