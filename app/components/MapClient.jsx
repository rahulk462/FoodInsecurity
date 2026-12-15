"use client";
import dynamic from "next/dynamic";
// deck.gl needs the browser (WebGL), so the map is rendered on the client only.
const CountyMap = dynamic(() => import("@/components/CountyMap"), {
  ssr: false, loading: () => <div className="mapwrap"><div className="overlay"><div className="legend">Loading map…</div></div></div>,
});
export default CountyMap;
