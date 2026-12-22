ALTER TABLE indicadores_aps
    ADD COLUMN IF NOT EXISTS internacoes_icsap_por_grupo
    JSONB NOT NULL DEFAULT '{}'::JSONB;

UPDATE indicadores_aps
SET internacoes_icsap_por_grupo = jsonb_build_object(
    'hipertensao', coalesce(internacoes_hipertensao, 0),
    'diabetes', coalesce(internacoes_diabetes, 0)
)
WHERE internacoes_icsap_por_grupo = '{}'::JSONB;
