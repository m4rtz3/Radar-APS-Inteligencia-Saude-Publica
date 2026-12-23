"use client";

import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowUpRight,
  Info,
  MapPin,
  RefreshCw,
  Users,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
  ICSAP_CATEGORIES,
  type MunicipalityFeatureCollection,
  type MunicipalityProperties,
} from "@/lib/types";

const MunicipalityMap = dynamic(
  () =>
    import("@/components/municipality-map").then((module) => module.MunicipalityMap),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-full min-h-[420px] items-center justify-center rounded-sm bg-slate-50 text-sm text-slate-500">
        Carregando mapa municipal...
      </div>
    ),
  },
);

const API_MAP_URL = "/api/v1/analytics/mapa";
const HIGH_PRESSURE_THRESHOLD = 0.8;
const numberFormat = new Intl.NumberFormat("pt-BR");
const decimalFormat = new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

function formatNumber(value: number | null | undefined): string {
  return value === null || value === undefined || !Number.isFinite(value)
    ? "—"
    : numberFormat.format(value);
}

function formatIndex(value: number | null | undefined): string {
  return value === null || value === undefined || !Number.isFinite(value)
    ? "Sem dados"
    : `${Math.round(value * 100)} pontos`;
}

function categoryColor(value: number | null, maximum: number): string {
  if (value === null) return "#A7B0AC";

  const intensity = maximum > 0 ? value / maximum : 0;
  const green = [31, 90, 79] as const;
  const amber = [197, 138, 58] as const;
  const terracotta = [180, 83, 42] as const;
  const [start, end, progress] =
    intensity < 0.5
      ? [green, amber, intensity * 2]
      : [amber, terracotta, (intensity - 0.5) * 2];
  const channels = start.map((channel, index) =>
    Math.round(channel + (end[index] - channel) * progress),
  );

  return `rgb(${channels.join(", ")})`;
}

function isFeatureCollection(value: unknown): value is MunicipalityFeatureCollection {
  if (!value || typeof value !== "object") return false;
  const collection = value as Partial<MunicipalityFeatureCollection>;
  return (
    collection.type === "FeatureCollection" &&
    Array.isArray(collection.features) &&
    collection.features.every(
      (feature) =>
        feature.type === "Feature" &&
        feature.properties &&
        typeof feature.properties.codigo_ibge === "string",
    )
  );
}

function KpiCard({
  label,
  value,
  source,
  tone,
}: {
  label: string;
  value: string;
  source: string;
  tone: "teal" | "amber" | "rose";
}) {
  const tones = {
    teal: "border-l-teal-800",
    amber: "border-l-amber-700",
    rose: "border-l-amber-700",
  };

  return (
    <article className={`rounded-md border border-slate-200 border-l-4 bg-white px-4 py-3 ${tones[tone]}`}>
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-1.5 text-3xl font-bold tracking-tight text-slate-950 tabular-nums">
        {value}
      </p>
      <p className="mt-2 text-[10px] font-medium uppercase tracking-[0.08em] text-slate-500">
        {source}
      </p>
    </article>
  );
}

function MapLegend() {
  const bands = [
    { color: "#5F8E80", label: "Menor" },
    { color: "#8CA587", label: "Baixa" },
    { color: "#C2A76F", label: "Moderada" },
    { color: "#C77C58", label: "Alta" },
    { color: "#A74435", label: "Crítica" },
  ];

  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
      {bands.map((band) => (
        <span key={band.label} className="inline-flex items-center gap-1.5 text-[11px] text-slate-600">
          <span className="h-2 w-4 rounded-[2px]" style={{ backgroundColor: band.color }} />
          {band.label}
        </span>
      ))}
    </div>
  );
}

function ProjectGuide() {
  return (
    <details className="project-guide relative z-20 self-start md:self-auto">
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-sm border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-teal-800 hover:border-teal-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-800">
        <Info size={15} aria-hidden="true" />
        Como funciona?
      </summary>
      <div className="project-guide-panel absolute left-0 top-full mt-2 w-[min(22rem,calc(100vw-2rem))] rounded-md border border-slate-200 bg-white p-4 text-left shadow-sm md:left-auto md:right-0">
        <h2 className="text-sm font-semibold text-slate-950">
          Sobre o Radar APS
        </h2>
        <p className="mt-1 text-xs leading-5 text-slate-600">
          Reúne indicadores de atenção primária e protocolos clínicos para apoiar
          a investigação de necessidades de saúde nos municípios.
        </p>
        <ol className="mt-3 space-y-2 text-xs leading-5 text-slate-600">
          <li>
            <strong className="text-slate-800">1.</strong> Selecione uma cidade
            no mapa e confira sua ficha técnica.
          </li>
          <li>
            <strong className="text-slate-800">2.</strong> Na ficha, consulte
            UBS, população, taxa de ICSAP e o gráfico por condição. A
            comparação do índice entre municípios é feita pelas cores do mapa.
          </li>
          <li>
            <strong className="text-slate-800">3.</strong> Abra o assistente
            clínico para consultar protocolos e conferir as citações.
          </li>
        </ol>
        <p className="mt-3 border-t border-slate-200 pt-2 text-[11px] leading-4 text-slate-500">
          O índice municipal é exploratório; não representa percentual nem
          causalidade.
        </p>
      </div>
    </details>
  );
}

function MunicipalityPanel({
  municipality,
  onClose,
}: {
  municipality: MunicipalityProperties;
  onClose: () => void;
}) {
  const router = useRouter();
  const comparison = ICSAP_CATEGORIES.map(({ key, label }) => ({
    key,
    name: label,
    total: municipality.internacoes_icsap_por_grupo?.[key] ?? null,
  }));
  const maximumCategoryCount = Math.max(
    0,
    ...comparison.map((category) => category.total ?? 0),
  );
  const chartData = comparison.map((category) => ({
    ...category,
    color: categoryColor(category.total, maximumCategoryCount),
  }));
  const missingCategoryCount = comparison.filter(
    (category) => category.total === null,
  ).length;

  function consultProtocols() {
    const categoryContext = comparison
      .map((category) =>
        category.total === null
          ? null
          : `${category.name}: ${formatNumber(category.total)}`,
      )
      .filter((category): category is string => category !== null)
      .join("; ");

    const topConditions = comparison
      .filter((category): category is typeof category & { total: number } =>
        category.total !== null && category.total > 0,
      )
      .sort((a, b) => b.total - a.total)
      .slice(0, 3);

    const rateText =
      municipality.taxa_icsap_100k === null
        ? "taxa indisponível"
        : `${decimalFormat.format(municipality.taxa_icsap_100k)} ICSAP/100 mil hab.`;

    const context = [
      `Município: ${municipality.nome} (${municipality.codigo_ibge}).`,
      `População estimada: ${formatNumber(municipality.populacao_estimada)}.`,
      `UBS: ${formatNumber(municipality.qtd_ubs)}.`,
      `Internações ICSAP por condição: ${categoryContext || "decomposição indisponível"}.`,
      `Taxa ICSAP por 100 mil habitantes: ${
        municipality.taxa_icsap_100k === null
          ? "indisponível"
          : decimalFormat.format(municipality.taxa_icsap_100k)
      }.`,
    ].join(" ");

    const topSummary = topConditions
      .map((c) => `${c.name.toLocaleLowerCase("pt-BR")} (${formatNumber(c.total)})`)
      .join(", ");

    const question =
      topConditions.length > 0
        ? `Considerando ${municipality.nome} (${rateText}, ${formatNumber(municipality.qtd_ubs)} UBS), quais orientações dos protocolos nacionais disponíveis são relevantes para reduzir internações por ${topSummary}?`
        : `Quais orientações dos protocolos nacionais disponíveis são relevantes para reduzir as internações sensíveis à atenção primária em ${municipality.nome}?`;

    const params = new URLSearchParams({
      question,
      context,
    });
    if (topConditions.length > 0) {
      params.set(
        "terms",
        topConditions.map((c) => c.name.toLocaleLowerCase("pt-BR")).join(","),
      );
    }

    router.push(`/assistente?${params.toString()}`);
  }

  return (
    <aside className="flex min-h-[560px] flex-col overflow-y-auto rounded-md border border-slate-200 bg-white xl:sticky xl:top-24 xl:max-h-[calc(100vh-7rem)]">
      <div className="border-b border-slate-200 px-4 py-3">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-teal-800">
              Ficha técnica municipal
            </p>
            <h2 className="mt-1 text-lg font-bold tracking-tight text-slate-950">
              {municipality.nome}
            </h2>
            <p className="mt-1 text-xs text-slate-500 tabular-nums">
              IBGE {municipality.codigo_ibge}
              {municipality.regiao_saude ? ` · ${municipality.regiao_saude}` : ""}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-sm border border-slate-200 px-2 py-1 text-xs font-semibold text-slate-600 transition hover:bg-slate-50 hover:text-slate-900"
          >
            Fechar
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2 p-3">
        <div className="rounded-sm border border-slate-200 bg-slate-50 p-2.5">
          <p className="text-[11px] font-medium text-slate-500">UBS ativas</p>
          <p className="mt-1 text-lg font-bold text-slate-950 tabular-nums">
            {formatNumber(municipality.qtd_ubs)}
          </p>
        </div>
        <div className="rounded-sm border border-slate-200 bg-slate-50 p-2.5">
          <p className="text-[11px] font-medium text-slate-500">Índice de pressão</p>
          <p className="mt-1 text-lg font-bold text-amber-700 tabular-nums">
            {formatIndex(municipality.indice_vulnerabilidade)}
          </p>
        </div>
        <div className="rounded-sm border border-slate-200 bg-slate-50 p-2.5">
          <p className="text-[11px] font-medium text-slate-500">População</p>
          <p className="mt-1 text-lg font-bold text-slate-950 tabular-nums">
            {formatNumber(municipality.populacao_estimada)}
          </p>
        </div>
        <div className="rounded-sm border border-slate-200 bg-slate-50 p-2.5">
          <p className="text-[11px] font-medium text-slate-500">ICSAP / 100 mil</p>
          <p className="mt-1 text-lg font-bold text-slate-950 tabular-nums">
            {municipality.taxa_icsap_100k === null
              ? "—"
              : decimalFormat.format(municipality.taxa_icsap_100k)}
          </p>
        </div>
      </div>

      <div className="px-4 pb-1 pt-1">
        <h3 className="text-sm font-semibold text-slate-900">ICSAP por condição</h3>
        <p className="mt-0.5 text-[11px] text-slate-500">
          {missingCategoryCount === 0
            ? `${ICSAP_CATEGORIES.length} grupos · internações`
            : `${ICSAP_CATEGORIES.length - missingCategoryCount} de ${ICSAP_CATEGORIES.length} grupos com decomposição disponível`}
        </p>
        <div className="mt-1.5 flex items-center gap-1.5 text-[10px] text-slate-500">
          <span>Menor</span>
          <span
            className="h-2 w-14 rounded-[2px]"
            style={{
              backgroundImage:
                "linear-gradient(90deg, #1F5A4F, #C58A3A, #B4532A)",
            }}
          />
          <span>Maior contagem</span>
          <span className="ml-auto">relativa a este município</span>
        </div>
      </div>
      <div className="h-[500px] shrink-0 px-1 pt-1">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={chartData}
            layout="vertical"
            margin={{ top: 4, right: 18, left: 0, bottom: 4 }}
          >
            <CartesianGrid stroke="#D5DAD5" horizontal={false} />
            <XAxis
              type="number"
              allowDecimals={false}
              axisLine={false}
              tickLine={false}
              tick={{ fill: "#4F5D59", fontSize: 10 }}
            />
            <YAxis
              dataKey="name"
              type="category"
              interval={0}
              width={150}
              axisLine={false}
              tickLine={false}
              tick={{ fill: "#4F5D59", fontSize: 10 }}
            />
            <Tooltip
              cursor={{ fill: "#EAECE8" }}
              contentStyle={{ border: "1px solid #D5DAD5", borderRadius: 4, fontSize: 12 }}
            />
            <Bar dataKey="total" name="Internações" radius={[0, 2, 2, 0]} barSize={14}>
              {chartData.map((category) => (
                <Cell key={category.key} fill={category.color} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="mt-auto border-t border-slate-200 p-3">
        <button
          type="button"
          onClick={consultProtocols}
          className="flex w-full items-center justify-center gap-2 rounded-sm bg-teal-800 px-3 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
        >
          Consultar protocolos deste município
          <ArrowUpRight size={16} aria-hidden="true" />
        </button>
        <p className="mt-2 text-center text-[10px] leading-4 text-slate-500">
          Município e indicadores seguem como contexto da consulta.
        </p>
      </div>
    </aside>
  );
}

export default function DashboardPage() {
  const [data, setData] = useState<MunicipalityFeatureCollection | null>(null);
  const [selected, setSelected] = useState<MunicipalityProperties | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    async function loadMap() {
      try {
        const response = await fetch(API_MAP_URL, { signal: controller.signal });
        if (!response.ok) {
          const message =
            response.status === 404
              ? "A rota do mapa não foi encontrada. Confirme se BACKEND_API_URL aponta para o backend Radar APS."
              : response.status >= 500
                ? "A API de indicadores não está disponível. Verifique se o backend e o PostgreSQL estão ativos."
                : `O serviço de indicadores respondeu HTTP ${response.status}.`;
          throw new Error(message);
        }
        const payload: unknown = await response.json();
        if (!isFeatureCollection(payload)) {
          throw new Error("O serviço retornou um GeoJSON em formato inválido.");
        }
        setData(payload);
        setError(null);
      } catch (requestError) {
        if (requestError instanceof DOMException && requestError.name === "AbortError") {
          return;
        }
        setError(
          requestError instanceof TypeError
            ? "Não foi possível conectar à API de indicadores. Inicie o backend e confirme se BACKEND_API_URL aponta para a instância correta."
            : requestError instanceof Error
              ? requestError.message
              : "Não foi possível carregar os dados municipais.",
        );
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    void loadMap();
    return () => controller.abort();
  }, []);

  const kpis = useMemo(() => {
    const municipalities = data?.features.map((feature) => feature.properties) ?? [];
    const totalAdmissions = municipalities.reduce(
      (total, municipality) => total + (municipality.total_internacoes_icsap ?? 0),
      0,
    );
    const totalPopulation = municipalities.reduce(
      (total, municipality) => total + (municipality.populacao_estimada ?? 0),
      0,
    );
    const stateRate =
      totalPopulation > 0 ? (totalAdmissions / totalPopulation) * 100_000 : null;
    const highPressureMunicipalityCount = municipalities.filter(
      (municipality) =>
        municipality.indice_vulnerabilidade !== null &&
        municipality.indice_vulnerabilidade >= HIGH_PRESSURE_THRESHOLD,
    ).length;

    return {
      totalAdmissions,
      stateRate,
      highPressureMunicipalityCount,
      municipalityCount: municipalities.length,
    };
  }, [data]);

  return (
    <main className="mx-auto w-full max-w-[1600px] px-4 pb-10 pt-5 sm:px-6 sm:pt-6 lg:px-8 lg:pt-8">
      <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
        <div>
          <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.1em] text-teal-800">
            <MapPin size={13} aria-hidden="true" />
            São Paulo · 2024
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl">
            Desertos assistenciais
          </h1>
          <p className="mt-1.5 max-w-2xl text-sm leading-5 text-slate-500">
            Oferta de UBS e internações evitáveis ajudam a identificar pressão sobre a APS.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 md:justify-end">
          <ProjectGuide />
          <div className="flex items-center gap-2 rounded-sm border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-600 tabular-nums">
            <Users size={16} className="text-teal-700" aria-hidden="true" />
            {loading
              ? "Carregando municípios"
              : data
                ? `${formatNumber(kpis.municipalityCount)} municípios`
                : "Dados indisponíveis"}
            <span className="mx-1 h-4 w-px bg-slate-200" />
            <span className="text-slate-500">2024</span>
          </div>
        </div>
      </div>

      {error && (
        <div role="alert" className="mt-5 flex items-start gap-3 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <AlertTriangle size={18} className="mt-0.5 shrink-0" />
          <div className="flex-1">
            <p className="font-semibold">Não foi possível carregar o mapa</p>
            <p className="mt-1">{error}</p>
          </div>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="inline-flex items-center gap-1.5 rounded-sm px-2 py-1 font-semibold hover:bg-amber-100"
          >
            <RefreshCw size={14} /> Tentar novamente
          </button>
        </div>
      )}

      <section className="mt-5 grid grid-cols-1 gap-3 min-[420px]:grid-cols-2 xl:grid-cols-3" aria-label="Indicadores estaduais">
        <KpiCard
          label="Internações ICSAP"
          value={loading ? "…" : data ? formatNumber(kpis.totalAdmissions) : "—"}
          source="DATASUS · IBGE · SP"
          tone="teal"
        />
        <KpiCard
          label="ICSAP / 100 mil hab."
          value={
            loading
              ? "…"
              : !data || kpis.stateRate === null
                ? "—"
                : decimalFormat.format(kpis.stateRate)
          }
          source="DATASUS · IBGE · SP"
          tone="amber"
        />
        <KpiCard
          label="Pressão alta (municípios)"
          value={
            loading
              ? "…"
              : data
                ? formatNumber(kpis.highPressureMunicipalityCount)
                : "—"
          }
          source={`Índice ≥ ${Math.round(HIGH_PRESSURE_THRESHOLD * 100)} pontos`}
          tone="rose"
        />
      </section>

      <section className="mt-5 grid gap-4 xl:min-h-[620px] xl:grid-cols-[minmax(0,1fr)_360px]" aria-label="Mapa e perfil municipal">
        <div className="flex min-h-[440px] flex-col overflow-hidden rounded-md border border-slate-200 bg-white xl:min-h-[620px]">
          <div className="flex flex-col gap-2 border-b border-slate-200 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5">
            <div>
                <h2 className="text-sm font-semibold text-slate-950">Pressão assistencial municipal</h2>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  Selecione um município para abrir a ficha técnica
              </p>
            </div>
            <MapLegend />
          </div>
          <div className="relative min-h-[360px] flex-1 bg-slate-50 sm:min-h-[420px] xl:min-h-[520px]">
            {data && (
              <MunicipalityMap
                data={data}
                selectedCode={selected?.codigo_ibge}
                onSelect={setSelected}
              />
            )}
            {loading && (
              <div className="absolute inset-2 z-[500] flex items-center justify-center rounded-sm border border-slate-200 bg-white/90">
                <div className="flex items-center gap-2 text-sm font-medium text-slate-600">
                  <RefreshCw size={16} className="animate-spin text-teal-700" />
                  Buscando dados municipais…
                </div>
              </div>
            )}
            {!loading && !data && (
              <div className="absolute inset-2 z-[500] flex flex-col items-center justify-center rounded-sm border border-slate-200 bg-slate-50 px-6 text-center">
                <MapPin size={24} className="text-slate-400" />
                <p className="mt-3 text-sm font-semibold text-slate-700">
                  Mapa municipal indisponível
                </p>
              </div>
            )}
            {!loading && !error && data?.features.length === 0 && (
              <div className="absolute inset-2 z-[500] flex items-center justify-center rounded-sm border border-slate-200 bg-white/90 text-sm text-slate-500">
                Ainda não há municípios disponíveis para exibir.
              </div>
            )}
          </div>
          <div className="border-t border-slate-200 px-4 py-2 text-[11px] leading-4 text-slate-500 sm:px-5">
            Escala exploratória de 0 a 100 pontos: média da taxa ICSAP por 100 mil e da oferta inversa de UBS por 10 mil, normalizadas em SP. Não representa percentual nem medida causal.
          </div>
        </div>

        {selected ? (
          <MunicipalityPanel
            municipality={selected}
            onClose={() => setSelected(null)}
          />
        ) : (
          <aside className="flex min-h-[320px] flex-col items-center justify-center rounded-md border border-dashed border-slate-300 bg-slate-50 px-6 text-center sm:min-h-[360px] xl:sticky xl:top-24 xl:min-h-[420px] xl:self-start">
            <MapPin size={22} className="text-teal-800" aria-hidden="true" />
            <h2 className="mt-3 text-sm font-semibold text-slate-900">
              Ficha técnica municipal
            </h2>
            <p className="mt-1.5 max-w-[240px] text-xs leading-5 text-slate-500">
              Selecione uma área no mapa para consultar indicadores e internações.
            </p>
          </aside>
        )}
      </section>
    </main>
  );
}
