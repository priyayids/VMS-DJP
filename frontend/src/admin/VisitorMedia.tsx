import { useState } from "react";
import { Eye, IdCard, Lock, UserRound } from "lucide-react";
import * as api from "../api/admin";
import { useAuth } from "./AdminApp";
import { useBlobUrl } from "./blob";
import { useLoad } from "./useLoad";
import { Button, ZoomableImage } from "./ui";

/**
 * Face photo and ID card side by side, in the same frames with or without an image. Prefers the images taken for
 * `visitId`; otherwise the visitor's latest. The ID card loads only on request: loading it is the audited view.
 */
export function VisitorMedia({ visitorId, visitId, name }: { visitorId: number; visitId?: number; name: string }) {
  const { can } = useAuth();
  const { data: docs, error } = useLoad(() => api.documents(visitorId), [visitorId]);
  const pick = (kind: string) => docs?.find((d) => d.kind === kind && d.visit_request_id === visitId) ?? docs?.find((d) => d.kind === kind);
  const face = pick("FACE_PHOTO");
  const card = pick("ID_CARD");
  const [showCard, setShowCard] = useState(false);
  const faceUrl = useBlobUrl(face ? api.documentPath(face.id) : null);
  const cardUrl = useBlobUrl(card && showCard ? api.documentPath(card.id) : null);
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
          : !card ? <div className="a-visit-ph"><IdCard size={36} strokeWidth={1.3} /><span>{loading ? "Memuat…" : "Tidak ada gambar kartu"}</span></div>
          : !can("visitor.view_id") ? <div className="a-visit-ph"><Lock size={32} strokeWidth={1.3} /><span>Tidak ada permission melihat kartu identitas</span></div>
          : (
            <div className="a-visit-ph">
              <IdCard size={36} strokeWidth={1.3} />
              <Button small icon={<Eye size={16} />} onClick={() => setShowCard(true)}>Lihat kartu identitas</Button>
              <span className="small">Setiap akses tercatat di log aktivitas.</span>
            </div>
          )}
      </figure>
    </section>
  );
}
