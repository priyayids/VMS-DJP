import { IdCard, UserRound } from "lucide-react";
import * as api from "../api/admin";
import { useBlobUrl } from "./blob";
import { useLoad } from "./useLoad";
import { ZoomableImage } from "./ui";

/**
 * Face photo and ID card side by side, in the same frames with or without an image. Prefers the images taken for
 * `visitId`; otherwise the visitor's latest. Both load at once (owner's ruling); each ID card load is still logged.
 */
export function VisitorMedia({ visitorId, visitId, name }: { visitorId: number; visitId?: number; name: string }) {
  const { data: docs, error } = useLoad(() => api.documents(visitorId), [visitorId]);
  const pick = (kind: string) => docs?.find((d) => d.kind === kind && d.visit_request_id === visitId) ?? docs?.find((d) => d.kind === kind);
  const face = pick("FACE_PHOTO");
  const card = pick("ID_CARD");
  const faceUrl = useBlobUrl(face ? api.documentPath(face.id) : null);
  const cardUrl = useBlobUrl(card ? api.documentPath(card.id) : null);
  const loading = !docs && !error;

  return (
    <section className="a-visit-media" aria-label="Foto pengunjung dan kartu identitas">
      <figure>
        <figcaption><UserRound size={16} /> Foto wajah</figcaption>
        {faceUrl ? <ZoomableImage src={faceUrl} alt={`Foto wajah ${name}`} caption={name} />
          : <div className="a-visit-ph"><UserRound size={36} strokeWidth={1.3} /><span>{loading ? "Memuat…" : "Tidak ada foto wajah"}</span></div>}
      </figure>
      <figure>
        <figcaption><IdCard size={16} /> Kartu identitas</figcaption>
        {cardUrl ? <ZoomableImage src={cardUrl} alt={`Kartu identitas ${name}`} caption={`Kartu identitas · ${name}`} />
          : <div className="a-visit-ph"><IdCard size={36} strokeWidth={1.3} /><span>{loading || card ? "Memuat…" : "Tidak ada gambar kartu"}</span></div>}
      </figure>
    </section>
  );
}
