import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import Icon from "./Icon.jsx";

/** Full-screen image viewer. images: [{src, label}] */
export default function Lightbox({ images, index = 0, onClose }) {
  const [i, setI] = useState(index);
  const [zoom, setZoom] = useState(false);
  const img = images[i];
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") closeRef.current();
      if (e.key === "ArrowRight") setI((x) => Math.min(images.length - 1, x + 1));
      if (e.key === "ArrowLeft") setI((x) => Math.max(0, x - 1));
    };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [images.length]);

  useEffect(() => setZoom(false), [i]);
  if (!img) return null;

  return createPortal(
    <div className="lightbox" role="dialog" aria-modal="true" aria-label="Image viewer">
      <div className="lightbox-bar">
        <span className="small">{img.label || `Page ${i + 1}`} · {i + 1} / {images.length}</span>
        <div className="row" style={{ gap: 4 }}>
          <button className="icon-btn" onClick={() => setZoom((z) => !z)} aria-label="Toggle zoom"><Icon name="zoom" /></button>
          <a className="icon-btn" href={img.src} target="_blank" rel="noreferrer" aria-label="Open original"><Icon name="external" /></a>
          <button className="icon-btn" onClick={onClose} aria-label="Close"><Icon name="x" /></button>
        </div>
      </div>
      <div className="lightbox-stage" onClick={(e) => e.target === e.currentTarget && onClose()}>
        <img key={img.src} src={img.src} alt={img.label || ""} className={zoom ? "zoomed" : ""} onClick={() => setZoom((z) => !z)} />
      </div>
      {i > 0 && (
        <button className="lightbox-nav prev" onClick={() => setI(i - 1)} aria-label="Previous"><Icon name="chev-left" /></button>
      )}
      {i < images.length - 1 && (
        <button className="lightbox-nav next" onClick={() => setI(i + 1)} aria-label="Next"><Icon name="chev-right" /></button>
      )}
    </div>,
    document.body
  );
}
