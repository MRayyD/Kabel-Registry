import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { useEffect, useMemo } from "react";
import { CircleMarker, MapContainer, Marker, Popup, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import { Link } from "react-router-dom";
import { KLASS_COLOR, KLASS_LABEL, KLASS_ORDER, SEVERITY_LABEL } from "../labels";
import type { Hazard, Klass } from "../types";

export const PILOT_CENTER: [number, number] = [-6.8895, 107.6134]; // Jl. Ir. H. Juanda, Bandung

export interface MapPoint {
  id: number | string;
  lat: number;
  lon: number;
  klass: Klass;
  label: string;
  verified?: boolean;
  detail?: React.ReactNode;
  href?: string;
  /** Teks tooltip khusus. Bawaan: kode tiang dan kelasnya. */
  tooltip?: string;
}

const hazardIcon = (severity: string) =>
  L.divIcon({
    className: "",
    html: `<div class="hz-marker hz-${severity}" aria-label="Aduan keselamatan">!</div>`,
    iconSize: [22, 22],
    iconAnchor: [11, 11],
  });

function FitBounds({ points, hazards }: { points: MapPoint[]; hazards: Hazard[] }) {
  const map = useMap();
  const key = points.map((p) => p.id).join(",") + "|" + hazards.map((h) => h.id).join(",");
  useEffect(() => {
    const latlngs: [number, number][] = [
      ...points.map((p) => [p.lat, p.lon] as [number, number]),
      ...hazards.filter((h) => h.latitude !== null && h.longitude !== null).map((h) => [h.latitude!, h.longitude!] as [number, number]),
    ];
    if (latlngs.length === 1) map.setView(latlngs[0], 18);
    else if (latlngs.length > 1) map.fitBounds(L.latLngBounds(latlngs), { padding: [28, 28], maxZoom: 18 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return null;
}

function ClickPicker({ onPick }: { onPick: (lat: number, lon: number) => void }) {
  useMapEvents({ click: (e) => onPick(e.latlng.lat, e.latlng.lng) });
  return null;
}

export function PoleMap({
  points,
  hazards = [],
  height = 420,
  onPick,
  picked,
  legend = true,
}: {
  points: MapPoint[];
  hazards?: Hazard[];
  height?: number | string;
  onPick?: (lat: number, lon: number) => void;
  picked?: [number, number] | null;
  legend?: boolean;
}) {
  const present = useMemo(() => KLASS_ORDER.filter((k) => points.some((p) => p.klass === k)), [points]);
  return (
    <div className="map-wrap" style={{ height }}>
      <MapContainer center={PILOT_CENTER} zoom={16} scrollWheelZoom style={{ height: "100%", width: "100%" }}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          maxZoom={19}
        />
        {!onPick && <FitBounds points={points} hazards={hazards} />}
        {onPick && <ClickPicker onPick={onPick} />}
        {points.map((p) => (
          <CircleMarker
            key={p.id}
            center={[p.lat, p.lon]}
            radius={7}
            pathOptions={{
              color: p.verified === false ? "#5c5f66" : "#1f1d1a",
              weight: p.verified === false ? 2 : 1.5,
              dashArray: p.verified === false ? "3 3" : undefined,
              fillColor: KLASS_COLOR[p.klass],
              fillOpacity: 0.9,
            }}
          >
            <Tooltip direction="top" offset={[0, -6]}>
              {p.tooltip ?? `${p.label} · ${KLASS_LABEL[p.klass]}`}
            </Tooltip>
            {(p.detail || p.href) && (
              <Popup>
                <div className="map-popup">
                  <strong>{p.label}</strong>
                  <div>{KLASS_LABEL[p.klass]}</div>
                  {p.detail}
                  {p.href && <Link to={p.href}>Buka detail tiang</Link>}
                </div>
              </Popup>
            )}
          </CircleMarker>
        ))}
        {hazards
          .filter((h) => h.latitude !== null && h.longitude !== null)
          .map((h) => (
            <Marker key={`hz-${h.id}`} position={[h.latitude!, h.longitude!]} icon={hazardIcon(h.severity)}>
              <Popup>
                <div className="map-popup">
                  <strong>Aduan keselamatan · {SEVERITY_LABEL[h.severity]}</strong>
                  <div>{h.description}</div>
                  {h.pole_id && <Link to={`/tiang/${h.pole_id}`}>Buka tiang terkait</Link>}
                </div>
              </Popup>
            </Marker>
          ))}
        {picked && <CircleMarker center={picked} radius={9} pathOptions={{ color: "#1f1d1a", weight: 3, fillColor: "#c9a227", fillOpacity: 1 }} />}
      </MapContainer>
      {legend && (present.length > 0 || hazards.length > 0) && (
        <div className="map-legend">
          {present.map((k) => (
            <span key={k}>
              <span className="legend-swatch round" style={{ background: KLASS_COLOR[k] }} />
              {KLASS_LABEL[k]}
            </span>
          ))}
          {points.some((p) => p.verified === false) && (
            <span>
              <span className="legend-swatch round dashed" />
              Garis putus: belum diverifikasi
            </span>
          )}
          {hazards.length > 0 && (
            <span>
              <span className="hz-marker hz-legend">!</span>
              Aduan keselamatan
            </span>
          )}
        </div>
      )}
    </div>
  );
}
