import { useEffect, useRef, useState } from "react";

/** Pixel width of an element, so SVG charts can draw at 1:1 and keep their labels readable on phones. */
export function useWidth(initial = 900) {
  const ref = useRef(null);
  const [w, setW] = useState(initial);
  useEffect(() => {
    if (!ref.current) return undefined;
    const ro = new ResizeObserver(([e]) => e.contentRect.width > 0 && setW(Math.round(e.contentRect.width)));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}
