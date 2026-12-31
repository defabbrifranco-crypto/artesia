import { useEffect, useLayoutEffect, useRef } from "react";
import { Route, Routes, useLocation, useNavigate, useNavigationType } from "react-router-dom";
import { read, write } from "./prefs";
import { addPhoto, failures, getState, useStore } from "./store";
import { closeTopOverlay, Guard, Layers, Tabs, toast, working } from "./ui";
import { Works, SearchPage } from "./pages/Browse";
import { CardPage } from "./pages/Card";
import { CatalogPage } from "./pages/Catalog";
import { Home, NewVisit } from "./pages/Home";
import { Missing } from "./pages/Missing";
import { More } from "./pages/More";
import { AddWork, VisitPage } from "./pages/Visit";

const TABS = ["/", "/opere", "/cerca", "/altro"];
const positions = new Map<string, number>();

/** Tornando indietro si ritrova il punto in cui si era. */
function useScrollMemory() {
  const { pathname } = useLocation();
  const type = useNavigationType();
  useLayoutEffect(() => {
    window.scrollTo(0, type === "POP" ? (positions.get(pathname) ?? 0) : 0);
    const remember = () => positions.set(pathname, window.scrollY);
    window.addEventListener("scroll", remember, { passive: true });
    return () => window.removeEventListener("scroll", remember);
  }, [pathname]);
}

/**
 * Se Android ha chiuso l'app mentre la fotocamera era aperta, la foto scattata
 * viene consegnata al riavvio: finisce nella pagina da cui si era partiti.
 */
async function recoverPhoto() {
  const path = window.ArtesiaAndroid?.recovered();
  if (!path) return;
  await working("Recupero la foto appena scattata…", async () => {
    const blob = await (await fetch(path)).blob();
    const route = read<{ path: string }>("route", { path: "/" }).path;
    const [, section, uid] = route.split(/[/?]/);
    const state = getState();
    if (section === "scheda" && state.cards.has(uid)) {
      await addPhoto(blob, { entity_uid: uid });
    } else {
      const visit =
        (section === "visita" ? state.visits.get(uid) : undefined) ??
        [...state.visits.values()].sort((a, b) => (b.touched_at ?? "").localeCompare(a.touched_at ?? ""))[0];
      if (!visit) return;
      const photo = await addPhoto(blob, { visit_uid: visit.uid });
      // se si stava compilando un'opera, la foto va insieme alle altre
      const draft = read<{ from: string; photos: string[] } | null>("draft", null);
      if (draft && route.includes("/opera") && draft.from.startsWith(`${visit.uid}:`)) {
        write("draft", { ...draft, photos: [...draft.photos, photo] });
      }
    }
    toast("La foto appena scattata è salva.");
  });
}

export function App() {
  const state = useStore();
  const location = useLocation();
  const navigate = useNavigate();
  const started = useRef(false);
  const path = useRef(location.pathname);
  path.current = location.pathname;
  useScrollMemory();

  useEffect(() => {
    const full = () => toast("Non riesco a salvare: la memoria del telefono potrebbe essere piena.");
    failures.addEventListener("failure", full);
    return () => failures.removeEventListener("failure", full);
  }, []);

  // il tasto «indietro» del telefono chiude le finestre, poi torna alle visite
  useEffect(() => {
    window.artesiaBack = () => {
      if (closeTopOverlay()) return true;
      if (path.current !== "/" && TABS.includes(path.current)) {
        navigate("/", { replace: true });
        return true;
      }
      return false;
    };
  }, [navigate]);

  useEffect(() => {
    if (!state.ready || started.current) return;
    started.current = true;
    const last = read<{ path: string; at: number }>("route", { path: "/", at: 0 });
    // si riparte da dove si era solo se l'app è stata chiusa da poco
    if (location.pathname === "/" && last.path !== "/" && Date.now() - last.at < 10 * 60_000) navigate(last.path);
    window.artesiaRecovered = () => void recoverPhoto();
    void recoverPhoto();
  }, [state.ready, location.pathname, navigate]);

  useEffect(() => {
    const remember = () => write("route", { path: location.pathname + location.search, at: Date.now() });
    // al primo avvio non si cancella il percorso che si sta per riaprire
    if (!started.current) return;
    remember();
    document.addEventListener("visibilitychange", remember);
    return () => document.removeEventListener("visibilitychange", remember);
  }, [location.pathname, location.search]);

  if (!state.ready) return <p className="loading">Un momento…</p>;
  const tabbed = TABS.includes(location.pathname);

  return (
    <>
      <div className={tabbed ? "page tabbed" : "page"} key={location.pathname}>
        <Guard>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/nuova-visita" element={<NewVisit />} />
            <Route path="/visita/:uid" element={<VisitPage />} />
            <Route path="/visita/:uid/opera" element={<AddWork />} />
            <Route path="/visita/:uid/catalogo" element={<CatalogPage />} />
            <Route path="/scheda/:uid" element={<CardPage />} />
            <Route path="/opere" element={<Works />} />
            <Route path="/cerca" element={<SearchPage />} />
            <Route path="/altro" element={<More />} />
            <Route path="*" element={<Missing what="Questa pagina non esiste." />} />
          </Routes>
        </Guard>
      </div>
      {tabbed ? <Tabs /> : null}
      <Layers />
    </>
  );
}
