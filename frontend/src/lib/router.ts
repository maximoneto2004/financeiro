import { useEffect, useState } from "react";

/** Tiny hash router: "#/sincronizacao" -> "sincronizacao". */
export function useHashRoute(defaultRoute: string): [string, (route: string) => void] {
  const read = () => window.location.hash.replace(/^#\/?/, "").split("?")[0] || defaultRoute;
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onChange = () => setRoute(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return [route, (next: string) => (window.location.hash = `/${next}`)];
}
