import type { FeatureCollection, Geometry } from "geojson";

export const ICSAP_CATEGORIES = [
  { key: "prevencao_imunizacao", label: "Prevenção e imunização" },
  { key: "gastroenterites", label: "Gastroenterites" },
  { key: "anemia", label: "Anemia" },
  { key: "deficiencias_nutricionais", label: "Deficiências nutricionais" },
  {
    key: "infeccoes_ouvido_nariz_garganta",
    label: "Infecções de ouvido, nariz e garganta",
  },
  { key: "pneumonias_bacterianas", label: "Pneumonias bacterianas" },
  { key: "asma", label: "Asma" },
  { key: "doencas_pulmonares", label: "Doenças pulmonares" },
  { key: "hipertensao", label: "Hipertensão" },
  { key: "angina", label: "Angina" },
  { key: "insuficiencia_cardiaca", label: "Insuficiência cardíaca" },
  {
    key: "doencas_cerebrovasculares",
    label: "Doenças cerebrovasculares",
  },
  { key: "diabetes", label: "Diabetes" },
  { key: "epilepsias", label: "Epilepsias" },
  {
    key: "infeccao_rim_trato_urinario",
    label: "Infecção renal e do trato urinário",
  },
  {
    key: "infeccao_pele_tecido_subcutaneo",
    label: "Infecção de pele e tecido subcutâneo",
  },
  {
    key: "doenca_inflamatoria_pelvica",
    label: "Doença inflamatória pélvica",
  },
  { key: "ulcera_gastrointestinal", label: "Úlcera gastrointestinal" },
  { key: "pre_natal_parto", label: "Pré-natal e parto" },
] as const;

export type IcsapCategory = (typeof ICSAP_CATEGORIES)[number]["key"];

export type MunicipalityProperties = {
  codigo_ibge: string;
  nome: string;
  regiao_saude: string | null;
  populacao_estimada: number | null;
  ano: number | null;
  qtd_ubs: number | null;
  cobertura_esf_pct: number | null;
  total_internacoes_icsap: number | null;
  internacoes_hipertensao: number | null;
  internacoes_diabetes: number | null;
  internacoes_icsap_por_grupo: Partial<Record<IcsapCategory, number>> | null;
  taxa_icsap_100k: number | null;
  indice_vulnerabilidade: number | null;
};

export type MunicipalityFeatureCollection = FeatureCollection<
  Geometry,
  MunicipalityProperties
>;

export type ChatCitation = {
  documento: string;
  capitulo: string | null;
  pagina: string;
  trecho_literal: string;
};

export type ChatResponse = {
  resposta: string;
  encontrou_embasamento: boolean;
  nivel_confianca: "baixo" | "medio" | "alto";
  citacoes: ChatCitation[];
  aviso_clinico: string;
};
