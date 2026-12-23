"use client";

import { useEffect, useRef } from "react";
import { geoJSON, map as createMap, tileLayer } from "leaflet";
import type { Feature, Geometry } from "geojson";
import type {
  GeoJSON as LeafletGeoJSON,
  Layer,
  Map as LeafletMap,
  PathOptions,
} from "leaflet";

import type {
  MunicipalityFeatureCollection,
  MunicipalityProperties,
} from "@/lib/types";

type MunicipalityMapProps = {
  data: MunicipalityFeatureCollection;
  selectedCode?: string;
  onSelect: (municipality: MunicipalityProperties) => void;
};

function pressureColor(value: number | null): string {
  if (value === null || !Number.isFinite(value)) return "#CED3CE";
  if (value >= 0.8) return "#A74435";
  if (value >= 0.65) return "#C77C58";
  if (value >= 0.5) return "#C2A76F";
  if (value >= 0.35) return "#8CA587";
  return "#5F8E80";
}

function municipalityStyle(
  properties?: MunicipalityProperties,
  selectedCode?: string,
): PathOptions {
  const selected = properties?.codigo_ibge === selectedCode;
  return {
    fillColor: pressureColor(properties?.indice_vulnerabilidade ?? null),
    fillOpacity: selected ? 0.98 : 0.88,
    color: selected ? "#17201E" : "#FFFFFF",
    weight: selected ? 2 : 0.8,
  };
}

export function MunicipalityMap({
  data,
  selectedCode,
  onSelect,
}: MunicipalityMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<LeafletMap | null>(null);
  const municipalitiesLayerRef =
    useRef<LeafletGeoJSON<MunicipalityProperties, Geometry> | null>(null);
  const selectedCodeRef = useRef(selectedCode);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const map = createMap(container, {
      center: [-22.4, -48.4],
      zoom: 6,
      minZoom: 5,
      maxZoom: 11,
      scrollWheelZoom: true,
    });
    tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
      className: "municipality-basemap",
    }).addTo(map);

    const municipalitiesLayer = geoJSON(data, {
      style: (feature) =>
        municipalityStyle(feature?.properties, selectedCodeRef.current),
      onEachFeature: (
        feature: Feature<Geometry, MunicipalityProperties>,
        layer: Layer,
      ) => {
        const municipality = feature.properties;
        layer.bindTooltip(
          `${municipality.nome} · pressão assistencial ${
            municipality.indice_vulnerabilidade === null
              ? "indisponível"
              : `${Math.round(municipality.indice_vulnerabilidade * 100)} pontos`
          }`,
        );
        layer.on({
          click: () => onSelect(municipality),
          mouseover: () => {
            if ("setStyle" in layer && typeof layer.setStyle === "function") {
              layer.setStyle({
                color: "#17201E",
                weight: 2,
                fillOpacity: 0.98,
              });
            }
          },
          mouseout: () => {
            if ("setStyle" in layer && typeof layer.setStyle === "function") {
              layer.setStyle(
                municipalityStyle(municipality, selectedCodeRef.current),
              );
            }
          },
        });
      },
    }).addTo(map);

    mapRef.current = map;
    municipalitiesLayerRef.current = municipalitiesLayer;
    const resizeFrame = window.requestAnimationFrame(() =>
      map.invalidateSize({ pan: false }),
    );

    return () => {
      window.cancelAnimationFrame(resizeFrame);
      municipalitiesLayerRef.current = null;
      mapRef.current = null;
      map.remove();
    };
  }, [data, onSelect]);

  useEffect(() => {
    selectedCodeRef.current = selectedCode;
    municipalitiesLayerRef.current?.setStyle((feature) =>
      municipalityStyle(feature?.properties, selectedCode),
    );

    if (!selectedCode || !mapRef.current) return;
    const feature = data.features.find(
      ({ properties }) => properties.codigo_ibge === selectedCode,
    );
    if (!feature) return;

    const bounds = geoJSON(feature).getBounds();
    if (!bounds.isValid()) return;

    const map = mapRef.current;
    const frame = window.requestAnimationFrame(() => {
      if (
        !map.getContainer().isConnected ||
        !map.getPane("mapPane")?.isConnected
      ) {
        return;
      }

      map.fitBounds(bounds, {
        padding: [32, 32],
        maxZoom: 10,
        animate: false,
      });
    });

    return () => window.cancelAnimationFrame(frame);
  }, [data, selectedCode]);

  return (
    <div
      ref={containerRef}
      className="leaflet-container h-full min-h-[360px] w-full rounded-sm sm:min-h-[420px]"
    />
  );
}
